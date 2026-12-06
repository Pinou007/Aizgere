"""
AiVoice — Noise-Filtered Live Speech-to-Text (Google Speech / Whisper / Windows SAPI)

Improvements for low-quality / noisy microphones:
- Automatic fallback to device native sample rate + NumPy linear resampling to 16kHz
  (fixes mics/headsets that reject 16kHz PortAudio streams on Windows)
- DC offset removal + high-pass hum filter + peak normalization before transcription
- 3 STT Engines:
  1. Google Speech Recognition (auto-correcting, recommended default)
  2. Whisper (faster-whisper local AI model)
  3. Windows Native Speech Recognition (offline)
"""

from __future__ import annotations

import asyncio
import collections
import io
import os
import subprocess
import sys
import tempfile
import threading
from typing import Callable, Optional

from app.core.audio_devices import (
    pick_compatible_input_params,
    pick_compatible_output_params,
    resolve_input_device,
    resolve_output_device,
)
from app.core.config import MODELS_DIR, config
from app.core.logger import conversation_logger

_whisper_model = None
_whisper_model_name: str = ""
_whisper_lock = threading.Lock()


def preprocess_audio(audio, src_rate: int = 16000, target_rate: int = 16000):
    """Clean bad/noisy mic audio: resample if needed, remove DC/hum, normalize gain."""
    import numpy as np

    if len(audio) == 0:
        return audio.astype(np.float32)

    arr = audio.astype(np.float32)
    if src_rate != target_rate and src_rate > 0:
        new_len = max(1, int(round(len(arr) * target_rate / src_rate)))
        arr = np.interp(
            np.linspace(0.0, len(arr) - 1, new_len),
            np.arange(len(arr)),
            arr,
        ).astype(np.float32)

    # Remove DC offset
    arr = arr - float(np.mean(arr))

    # Vectorized high-pass filter (~80Hz cutoff) to strip mic hum / wind rumble
    if config.get("stt", "noise_reduction", default=True) and len(arr) > 4:
        win = max(5, int(target_rate / 80))
        if len(arr) > win:
            pad_left = win // 2
            pad_right = win - 1 - pad_left
            padded = np.pad(arr, (pad_left, pad_right), mode="edge")
            csum = np.empty(len(padded) + 1, dtype=np.float64)
            csum[0] = 0.0
            np.cumsum(padded, out=csum[1:])
            low_freq = ((csum[win:] - csum[:-win]) / win).astype(np.float32)
            arr = arr - low_freq
        else:
            arr = arr - float(np.mean(arr))

    # RMS-targeted normalization (avoids amplifying tiny background noise spikes)
    if len(arr):
        rms = float(np.sqrt(np.mean(arr * arr)))
        peak = float(np.max(np.abs(arr)))
        if rms > 0.002 and peak > 0.005:
            target_rms = 0.12
            gain = min(5.0, target_rms / rms)
            if peak * gain > 0.90:
                gain = 0.90 / peak
            if gain > 1.0:
                arr = np.clip(arr * gain, -1.0, 1.0)

    return arr


def get_whisper_model():
    global _whisper_model, _whisper_model_name
    model_size = config.get("stt", "model", default="small")
    if _whisper_model is None or _whisper_model_name != model_size:
        with _whisper_lock:
            if _whisper_model is None or _whisper_model_name != model_size:
                from faster_whisper import WhisperModel
                MODELS_DIR.mkdir(parents=True, exist_ok=True)
                device = config.get("stt", "device", default="auto")
                if device == "auto":
                    try:
                        import torch
                        device = "cuda" if torch.cuda.is_available() else "cpu"
                    except ImportError:
                        device = "cpu"
                conversation_logger.log_event("STT", f"Loading Whisper {model_size}", f"device={device}")
                _whisper_model = WhisperModel(
                    model_size,
                    device=device,
                    compute_type="int8" if device == "cpu" else "float16",
                    download_root=str(MODELS_DIR / "whisper"),
                )
                _whisper_model_name = model_size
    return _whisper_model


class AudioRecorder:
    """Microphone recorder with configurable voice gate threshold & native-rate fallback."""

    TARGET_RATE = 16000
    CHANNELS = 1
    CHUNK_DURATION_MS = 30
    MIN_SPEECH_FRAMES = 8
    PRE_ROLL_FRAMES = 14     # ~420ms pre-speech ring buffer so leading syllables are never clipped
    HANGOVER_FRAMES = 6      # ~180ms hangover hysteresis across brief intra-word dips

    def __init__(
        self,
        on_audio_chunk: Optional[Callable] = None,
        device_index: Optional[int] = None,
    ) -> None:
        self._on_audio_chunk = on_audio_chunk
        self._device_index = device_index
        self._is_recording = False
        self._audio_buffer: list = []
        self._pre_roll: collections.deque = collections.deque(maxlen=self.PRE_ROLL_FRAMES)
        self._speech_started = False
        self._hangover = 0
        self._actual_rate = self.TARGET_RATE
        self._stream = None
        self._vad = None
        self._silence_frames = 0
        self._speech_frames = 0
        self._max_silence_frames = 86
        self._rms_threshold = 0.012
        self._stopped_event = threading.Event()
        self._lock = threading.Lock()

    def _init_vad(self) -> None:
        self._vad = None
        self._rms_threshold = float(config.get("stt", "vad_threshold", default=0.012))
        if config.get("stt", "vad_enabled", default=True):
            try:
                import webrtcvad
                self._vad = webrtcvad.Vad(2 if self._rms_threshold >= 0.025 else 1)
            except Exception:
                self._vad = None
        silence_ms = int(config.get("stt", "silence_timeout_ms", default=2600))
        self._max_silence_frames = max(20, int(silence_ms / self.CHUNK_DURATION_MS))

    def start(self) -> None:
        import numpy as np
        import sounddevice as sd

        self._init_vad()
        self._is_recording = True
        self._audio_buffer = []
        self._pre_roll.clear()
        self._speech_started = False
        self._hangover = 0
        self._silence_frames = 0
        self._speech_frames = 0
        self._stopped_event.clear()

        dev_idx = self._device_index if self._device_index is not None else resolve_input_device()
        dev_idx, sr, ch = pick_compatible_input_params(dev_idx, preferred_rate=self.TARGET_RATE)
        self._actual_rate = sr
        chunk_frames = max(256, int(sr * self.CHUNK_DURATION_MS / 1000))

        def audio_callback(indata, frames: int, time_info, status) -> None:
            if not self._is_recording:
                return
            arr = indata.copy()
            audio_chunk = arr.mean(axis=1).astype(np.float32) if (arr.ndim == 2 and arr.shape[1] > 1) else arr.flatten()
            with self._lock:
                self._audio_buffer.append(audio_chunk)

            if self._on_audio_chunk:
                try:
                    self._on_audio_chunk(audio_chunk)
                except Exception:
                    pass

            rms = float(np.sqrt(np.mean(audio_chunk ** 2))) if len(audio_chunk) else 0.0
            is_speech = rms > self._rms_threshold

            if is_speech and self._vad is not None and len(audio_chunk) > 0:
                try:
                    vad_chunk = audio_chunk
                    if sr != 16000:
                        vad_chunk = np.interp(
                            np.linspace(0.0, len(audio_chunk) - 1, 480),
                            np.arange(len(audio_chunk)),
                            audio_chunk,
                        ).astype(np.float32)
                    if len(vad_chunk) == 480:
                        pcm_bytes = (np.clip(vad_chunk, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
                        is_speech = bool(self._vad.is_speech(pcm_bytes, 16000))
                except Exception:
                    pass

            if is_speech:
                if not self._speech_started:
                    self._speech_started = True
                    if self._pre_roll:
                        # Replace buffer with pre-roll so leading syllables are preserved without dead air
                        with self._lock:
                            self._audio_buffer = list(self._pre_roll) + [audio_chunk]
                        self._pre_roll.clear()
                self._hangover = self.HANGOVER_FRAMES
                self._speech_frames += 1
                self._silence_frames = 0
            elif self._hangover > 0:
                self._hangover -= 1
                self._silence_frames = 0
            else:
                if not self._speech_started:
                    self._pre_roll.append(audio_chunk)
                elif self._speech_frames >= self.MIN_SPEECH_FRAMES:
                    self._silence_frames += 1
                    if self._silence_frames >= self._max_silence_frames:
                        self._is_recording = False
                        self._stopped_event.set()

        self._stream = sd.InputStream(
            samplerate=sr,
            channels=ch,
            dtype=np.float32,
            blocksize=chunk_frames,
            device=dev_idx,
            callback=audio_callback,
        )
        self._stream.start()
        conversation_logger.log_event("STT", "Recording started", f"device={dev_idx} sr={sr} ch={ch}")

    def wait_until_stopped(self, timeout: float = 45.0) -> bool:
        stopped = self._stopped_event.wait(timeout=timeout)
        self.stop()
        return stopped

    def stop(self, auto: bool = False) -> None:
        with self._lock:
            self._is_recording = False
            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
            self._stopped_event.set()

    def get_audio_array(self):
        import numpy as np
        with self._lock:
            if not self._audio_buffer:
                return np.zeros(0, dtype=np.float32)
            raw = np.concatenate(self._audio_buffer)
        return preprocess_audio(raw, src_rate=self._actual_rate, target_rate=self.TARGET_RATE)

    def get_audio_bytes(self) -> bytes:
        import soundfile as sf
        audio = self.get_audio_array()
        buf = io.BytesIO()
        sf.write(buf, audio, self.TARGET_RATE, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    @property
    def is_recording(self) -> bool:
        return self._is_recording


class MicTester:
    """Live microphone waveform, echo loopback, AND live STT test transcription."""

    def __init__(
        self,
        on_level: Callable[[float], None],
        on_transcript: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._on_level = on_level
        self._on_transcript = on_transcript
        self._stream = None
        self._running = False
        self._sample_rate = 16000
        self._live_buf: list = []
        self._buf_lock = threading.Lock()
        self._stt_thread: Optional[threading.Thread] = None

    def start(
        self,
        device_index: Optional[int] = None,
        echo: bool = True,
        output_device_index: Optional[int] = None,
    ) -> None:
        import numpy as np
        import sounddevice as sd

        self.stop()
        self._running = True
        self._live_buf = []
        in_dev = device_index if device_index is not None else resolve_input_device()
        out_dev = output_device_index if output_device_index is not None else resolve_output_device()

        in_dev, in_sr, in_ch = pick_compatible_input_params(in_dev, preferred_rate=16000)
        self._sample_rate = in_sr
        block_frames = max(512, int(in_sr * 0.032))

        if self._on_transcript is not None:
            self._stt_thread = threading.Thread(target=self._live_stt_worker, daemon=True)
            self._stt_thread.start()

        def _push_chunk(chunk) -> None:
            rms = float(np.sqrt(np.mean(chunk ** 2))) if len(chunk) else 0.0
            try:
                self._on_level(min(1.0, rms * 10.0))
            except Exception:
                pass
            if self._on_transcript is not None:
                with self._buf_lock:
                    self._live_buf.append(chunk.copy())
                    max_chunks = max(60, int(4.0 * in_sr / block_frames))
                    if len(self._live_buf) > max_chunks:
                        self._live_buf = self._live_buf[-max_chunks:]

        if echo:
            out_dev_ok, out_sr, out_ch = pick_compatible_output_params(out_dev, preferred_rate=in_sr, preferred_channels=in_ch)
            # Only open duplex stream if hardware sample rates match cleanly; otherwise open clean InputStream
            try:
                common_sr = in_sr if in_sr == out_sr else out_sr
                sd.check_input_settings(device=in_dev, samplerate=common_sr, channels=in_ch, dtype="float32")
                sd.check_output_settings(device=out_dev_ok, samplerate=common_sr, channels=out_ch, dtype="float32")
                self._sample_rate = common_sr
                block_frames = max(512, int(common_sr * 0.032))

                def _duplex_cb(indata, outdata, frames: int, time_info, status) -> None:
                    if not self._running:
                        outdata.fill(0)
                        return
                    mono = indata.mean(axis=1).astype(np.float32) if (indata.ndim == 2 and indata.shape[1] > 1) else indata.flatten()
                    _push_chunk(mono)
                    scaled = np.clip(mono * 0.85, -1.0, 1.0).reshape(-1, 1)
                    if outdata.shape[1] > 1:
                        outdata[:] = np.repeat(scaled, outdata.shape[1], axis=1)
                    else:
                        outdata[:] = scaled

                self._stream = sd.Stream(
                    samplerate=common_sr,
                    channels=(in_ch, out_ch),
                    dtype=np.float32,
                    blocksize=block_frames,
                    device=(in_dev, out_dev_ok),
                    callback=_duplex_cb,
                )
                self._stream.start()
                conversation_logger.log_event("AUDIO", "Mic test started (echo ON)", f"sr={common_sr} in={in_dev} out={out_dev_ok}")
                return
            except Exception as e:
                conversation_logger.log_event("AUDIO", "Duplex echo fallback", str(e), level="WARN")

        def _in_cb(indata, frames: int, time_info, status) -> None:
            if not self._running:
                return
            mono = indata.mean(axis=1).astype(np.float32) if (indata.ndim == 2 and indata.shape[1] > 1) else indata.flatten()
            _push_chunk(mono)

        self._stream = sd.InputStream(
            samplerate=in_sr,
            channels=in_ch,
            dtype=np.float32,
            blocksize=block_frames,
            device=in_dev,
            callback=_in_cb,
        )
        self._stream.start()
        conversation_logger.log_event("AUDIO", "Mic test started (input only)", f"sr={in_sr} dev={in_dev} ch={in_ch}")

    def _live_stt_worker(self) -> None:
        import time
        import numpy as np

        while self._running:
            time.sleep(1.5)
            if not self._running:
                break
            sr = self._sample_rate
            with self._buf_lock:
                if not self._live_buf:
                    continue
                arr = np.concatenate(self._live_buf)
            if len(arr) < int(sr * 0.45):
                continue
            thresh = float(config.get("stt", "vad_threshold", default=0.012))
            rms = float(np.sqrt(np.mean(arr ** 2)))
            if rms < thresh * 0.6:
                continue
            try:
                txt = transcribe_sync(preprocess_audio(arr, src_rate=sr, target_rate=16000))
                if txt and self._on_transcript and self._running:
                    self._on_transcript(txt)
            except Exception:
                pass

    def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


def _transcribe_google_sync(audio_array, language: Optional[str]) -> str:
    import numpy as np
    import soundfile as sf
    import speech_recognition as sr

    padded = np.pad(np.clip(audio_array, -1.0, 1.0), (4000, 4000), mode="constant")
    buf = io.BytesIO()
    sf.write(buf, padded, 16000, format="WAV", subtype="PCM_16")
    buf.seek(0)

    recognizer = sr.Recognizer()
    with sr.AudioFile(buf) as source:
        audio_data = recognizer.record(source)

    lang_map = {
        "fr": "fr-FR", "en": "en-US", "es": "es-ES", "de": "de-DE", "it": "it-IT",
        "pt": "pt-BR", "zh": "zh-CN", "ja": "ja-JP", "ko": "ko-KR", "ru": "ru-RU",
        "ar": "ar-SA", "nl": "nl-NL", "pl": "pl-PL", "tr": "tr-TR", "uk": "uk-UA",
        "hi": "hi-IN", "sv": "sv-SE", "da": "da-DK", "fi": "fi-FI", "no": "nb-NO",
        "cs": "cs-CZ", "ro": "ro-RO", "hu": "hu-HU", "el": "el-GR", "he": "he-IL",
        "th": "th-TH", "vi": "vi-VN", "id": "id-ID", "ms": "ms-MY",
    }
    lang_code = lang_map.get((language or "fr").lower(), language or "fr-FR")
    try:
        return recognizer.recognize_google(audio_data, language=lang_code).strip()
    except sr.UnknownValueError:
        return ""


def _transcribe_windows_sapi_sync(audio_array, language: Optional[str]) -> str:
    if sys.platform != "win32":
        raise RuntimeError("Windows Speech Recognition is only available on Windows.")
    import soundfile as sf

    fd, tmp_wav = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        sf.write(tmp_wav, audio_array, 16000, format="WAV", subtype="PCM_16")
        lang_prefix = (language or "fr").split("-")[0].lower()
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            f"$wav = '{tmp_wav}'; "
            "$rec = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() "
            f"| Where-Object {{ $_.Culture.TwoLetterISOLanguageName -eq '{lang_prefix}' }} | Select-Object -First 1; "
            "if ($null -eq $rec) { $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine } "
            "else { $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($rec.Culture) }; "
            "$engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
            "$engine.SetInputToWaveFile($wav); "
            "$res = $engine.Recognize(); "
            "if ($null -ne $res) { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Write-Output $res.Text }; "
            "$engine.Dispose()"
        )
        creation_flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            creationflags=creation_flags,
        )
        return (proc.stdout or "").strip()
    finally:
        try:
            os.remove(tmp_wav)
        except OSError:
            pass


_VOSK_MODELS: dict[str, tuple[str, str]] = {
    "fr": ("vosk-model-small-fr-0.22", "https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip"),
    "en": ("vosk-model-small-en-us-0.15", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"),
    "es": ("vosk-model-small-es-0.42", "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"),
    "de": ("vosk-model-small-de-0.15", "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip"),
    "it": ("vosk-model-small-it-0.22", "https://alphacephei.com/vosk/models/vosk-model-small-it-0.22.zip"),
}
_vosk_loaded: dict[str, object] = {}


def _transcribe_vosk_sync(audio_array, language: Optional[str]) -> str:
    import json
    import urllib.request
    import zipfile
    import numpy as np
    import vosk

    vosk.SetLogLevel(-1)
    lang = (language or "fr").split("-")[0].lower()
    m_name, url = _VOSK_MODELS.get(lang, _VOSK_MODELS["en"])
    vosk_dir = MODELS_DIR / "vosk"
    vosk_dir.mkdir(parents=True, exist_ok=True)
    model_path = vosk_dir / m_name

    if not model_path.exists():
        zip_path = vosk_dir / f"{m_name}.zip"
        conversation_logger.log_event("STT", f"Downloading Vosk model {m_name}")
        urllib.request.urlretrieve(url, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(vosk_dir)
        zip_path.unlink(missing_ok=True)

    if m_name not in _vosk_loaded:
        _vosk_loaded[m_name] = vosk.Model(str(model_path))

    rec = vosk.KaldiRecognizer(_vosk_loaded[m_name], 16000)
    pcm = (np.clip(audio_array, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
    rec.AcceptWaveform(pcm)
    res = json.loads(rec.FinalResult())
    return str(res.get("text", "")).strip()


def _transcribe_whisper_sync(audio_array, language: Optional[str]) -> str:
    model = get_whisper_model()
    segments, _ = model.transcribe(
        audio_array,
        language=language,
        beam_size=5,
        best_of=5,
        temperature=0.0,
        vad_filter=True,
    )
    return "".join(seg.text for seg in segments).strip()


def transcribe_sync(audio_array) -> str:
    if len(audio_array) < 1600:
        return ""
    engine = config.get("stt", "engine", default="google")
    language = config.get("stt", "language", default="fr")
    if language in ("auto", ""):
        language = None

    if engine == "google":
        try:
            return _transcribe_google_sync(audio_array, language)
        except Exception as e:
            conversation_logger.log_event("STT", "Google STT failed, falling back", str(e), level="WARN")
            if sys.platform == "win32":
                return _transcribe_windows_sapi_sync(audio_array, language)
            return _transcribe_whisper_sync(audio_array, language)

    if engine == "vosk":
        try:
            return _transcribe_vosk_sync(audio_array, language)
        except Exception as e:
            conversation_logger.log_event("STT", "Vosk failed, falling back to Whisper", str(e), level="WARN")
            return _transcribe_whisper_sync(audio_array, language)

    if engine == "windows_sapi" and sys.platform == "win32":
        return _transcribe_windows_sapi_sync(audio_array, language)

    try:
        return _transcribe_whisper_sync(audio_array, language)
    except Exception as e:
        conversation_logger.log_event("STT", "Whisper failed, falling back", str(e), level="WARN")
        if sys.platform == "win32":
            return _transcribe_windows_sapi_sync(audio_array, language)
        raise


async def transcribe(audio_array) -> str:
    if len(audio_array) < 1600:
        return ""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, transcribe_sync, audio_array)


async def preload_model() -> None:
    pass
