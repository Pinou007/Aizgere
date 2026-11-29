"""
AiVoice — Text-to-Speech Module (Synthèse vocale)

5 Engines:
1. Microsoft Edge Neural (edge-tts) — 20+ neural AI voices, rate/pitch/volume
2. Piper Neural AI (piper-tts) — 100% local offline neural AI TTS
3. Microsoft Windows Offline SAPI5 (pyttsx3) — built-in Microsoft voices
4. Windows System.Speech (native PowerShell fallback)
5. Google TTS (gTTS) — Google voices

Supports `[[nospeak]]...[[/nospeak]]` & `[[speak]]...[[/speak]]` tags + skips code blocks.
"""

from __future__ import annotations

import asyncio
import io
import re
import subprocess
import sys
import wave
from pathlib import Path
from typing import Optional

from app.core.audio_devices import (
    pick_compatible_output_params,
    resample_and_adapt_audio,
    resolve_output_device,
)
from app.core.config import MODELS_DIR, config
from app.core.logger import conversation_logger


CURATED_EDGE_VOICES = [
    ("fr-FR-DeniseNeural", "Français (FR) — Denise"),
    ("fr-FR-HenriNeural", "Français (FR) — Henri"),
    ("fr-FR-EloiseNeural", "Français (FR) — Eloise"),
    ("fr-FR-AlainNeural", "Français (FR) — Alain"),
    ("fr-FR-BrigitteNeural", "Français (FR) — Brigitte"),
    ("fr-FR-ClaudeNeural", "Français (FR) — Claude"),
    ("fr-FR-VivienneMultilingualNeural", "Français (FR) — Vivienne AI"),
    ("fr-FR-RemyMultilingualNeural", "Français (FR) — Remy AI"),
    ("en-US-AriaNeural", "English (US) — Aria"),
    ("en-US-GuyNeural", "English (US) — Guy"),
    ("en-US-JennyNeural", "English (US) — Jenny"),
    ("en-US-AvaMultilingualNeural", "English (US) — Ava AI"),
    ("en-GB-SoniaNeural", "English (UK) — Sonia"),
    ("es-ES-ElviraNeural", "Español (ES) — Elvira"),
    ("de-DE-KatjaNeural", "Deutsch (DE) — Katja"),
    ("it-IT-ElsaNeural", "Italiano (IT) — Elsa"),
    ("pt-BR-FranciscaNeural", "Português (BR) — Francisca"),
    ("zh-CN-XiaoxiaoNeural", "中文 — Xiaoxiao"),
    ("ja-JP-NanamiNeural", "日本語 — Nanami"),
    ("ko-KR-SunHiNeural", "한국어 — SunHi"),
    ("ar-SA-ZariyahNeural", "العربية — Zariyah"),
]

CURATED_KOKORO_VOICES = [
    ("ff_siwis", "Kokoro IA Humaine — Français (Siwis)"),
    ("af_heart", "Kokoro IA Humaine — English US (Heart)"),
    ("af_bella", "Kokoro IA Humaine — English US (Bella)"),
    ("af_sarah", "Kokoro IA Humaine — English US (Sarah)"),
    ("am_michael", "Kokoro IA Humaine — English US (Michael)"),
    ("am_adam", "Kokoro IA Humaine — English US (Adam)"),
    ("bf_emma", "Kokoro IA Humaine — English UK (Emma)"),
    ("bm_george", "Kokoro IA Humaine — English UK (George)"),
]

CURATED_PIPER_VOICES = [
    ("fr_FR-siwis-medium", "Piper IA Local — Français (Siwis Medium)"),
    ("fr_FR-upmc-medium", "Piper IA Local — Français (UPMC Medium)"),
    ("en_US-lessac-medium", "Piper IA Local — English (Lessac Medium)"),
    ("es_ES-davefx-medium", "Piper IA Local — Español (Davefx)"),
    ("de_DE-thorsten-medium", "Piper IA Local — Deutsch (Thorsten)"),
]

CURATED_GOOGLE_VOICES = [
    ("fr", "Google Français (fr)"),
    ("en", "Google English (en)"),
    ("es", "Google Español (es)"),
    ("de", "Google Deutsch (de)"),
    ("it", "Google Italiano (it)"),
    ("pt", "Google Português (pt)"),
    ("ru", "Google Русский (ru)"),
    ("ja", "Google 日本語 (ja)"),
    ("ko", "Google 한국어 (ko)"),
    ("zh-CN", "Google 中文 (zh-CN)"),
    ("hi", "Google हिन्दी (hi)"),
    ("ar", "Google العربية (ar)"),
]

_PIPER_HF_MAP = {
    "fr_FR-siwis-medium": "fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx",
    "fr_FR-upmc-medium": "fr/fr_FR/upmc/medium/fr_FR-upmc-medium.onnx",
    "en_US-lessac-medium": "en/en_US/lessac/medium/en_US-lessac-medium.onnx",
    "es_ES-davefx-medium": "es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
    "de_DE-thorsten-medium": "de/de_DE/thorsten/medium/de_DE-thorsten-medium.onnx",
}


def _parse_volume_pct(raw) -> int:
    if isinstance(raw, (int, float)):
        return max(0, min(100, int(raw)))
    s = str(raw or "100").strip()
    if s.endswith("%"):
        try:
            delta = int(s[:-1].replace("+", ""))
            return max(0, min(100, 100 + delta))
        except ValueError:
            return 100
    try:
        return max(0, min(100, int(s)))
    except ValueError:
        return 100


def clean_markdown_for_speech(text: str) -> str:
    """
    Strip non-spoken blocks:
    - [[nospeak]]...[[/nospeak]] tags are completely removed
    - Code blocks ```...``` are removed
    - [[speak]]...[[/speak]] tags unwrap cleanly
    - Markdown syntax is stripped for smooth vocal reading
    """
    cleaned = re.sub(r"\[\[nospeak\]\][\s\S]*?\[\[/nospeak\]\]", " ", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\[\[/?speak\]\]", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"```[\s\S]*?```", " ", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"[*_~]{1,3}", "", cleaned)
    cleaned = re.sub(r"^\s*[-+•>]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def list_voices_for_engine(engine: str) -> list[tuple[str, str]]:
    if engine == "kokoro":
        return list(CURATED_KOKORO_VOICES)
    if engine == "edge":
        return list(CURATED_EDGE_VOICES)
    if engine == "piper":
        return list(CURATED_PIPER_VOICES)
    if engine == "google":
        return list(CURATED_GOOGLE_VOICES)
    voices: list[tuple[str, str]] = []
    co_inited = False
    try:
        if sys.platform == "win32":
            try:
                import pythoncom
                pythoncom.CoInitialize()
                co_inited = True
            except Exception:
                pass
        import pyttsx3
        eng = pyttsx3.init()
        for v in eng.getProperty("voices") or []:
            voices.append((v.id, v.name))
    except Exception:
        pass
    finally:
        if co_inited:
            try:
                import pythoncom
                pythoncom.CoUninitialize()
            except Exception:
                pass
    return voices or [("default", "Voix Microsoft système par défaut")]


class TTSPlayer:
    """Manages TTS synthesis, pitch/volume/speed controls, and streaming dictation."""

    def __init__(self) -> None:
        self._cancel_event = asyncio.Event()
        self._is_speaking = False
        self._muted: bool = bool(config.get("tts", "muted", default=False))
        self._queue_lock = asyncio.Lock()

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    @property
    def is_muted(self) -> bool:
        return self._muted

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        config.set("tts", "muted", value=self._muted)
        conversation_logger.log_event("TTS", "Mute toggled", f"muted={self._muted}")
        if self._muted:
            self._cancel_event.set()
            try:
                import sounddevice as sd
                sd.stop()
            except Exception:
                pass

    async def speak(self, text: str, bypass_mute: bool = False, interrupt_current: bool = True) -> None:
        if (self._muted and not bypass_mute) or not text.strip():
            return
        spoken_text = clean_markdown_for_speech(text)
        if not spoken_text:
            return

        if interrupt_current:
            await self.cancel()

        async with self._queue_lock:
            if self._muted and not bypass_mute:
                return
            self._cancel_event.clear()
            self._is_speaking = True
            try:
                engine = config.get("tts", "engine", default="edge")
                if engine == "kokoro":
                    await self._speak_kokoro(spoken_text)
                elif engine == "edge":
                    await self._speak_edge(spoken_text)
                elif engine == "piper":
                    await self._speak_piper(spoken_text)
                elif engine == "google":
                    await self._speak_google(spoken_text)
                elif engine == "windows_onecore":
                    await self._speak_windows_onecore(spoken_text)
                else:
                    await self._speak_sapi(spoken_text)
            except Exception as e:
                conversation_logger.log_event("TTS", f"Primary TTS ({engine}) error, trying Edge fallback", str(e), level="WARN")
                try:
                    if engine != "edge":
                        await self._speak_edge(spoken_text)
                    else:
                        await self._speak_sapi(spoken_text)
                except Exception as e2:
                    conversation_logger.log_event("TTS", "Edge fallback failed, using SAPI", str(e2), level="ERROR")
                    try:
                        await self._speak_sapi(spoken_text)
                    except Exception:
                        pass
            finally:
                self._is_speaking = False

    async def speak_test(self, text: str) -> None:
        await self.speak(text, bypass_mute=True)

    async def cancel(self) -> None:
        self._cancel_event.set()
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        if self._is_speaking:
            await asyncio.sleep(0.05)
        self._is_speaking = False

    _kokoro_instance = None

    async def _speak_kokoro(self, text: str) -> None:
        """Synthesize natural human-like speech locally via kokoro-onnx (82M neural model)."""
        import urllib.request
        import soundfile as sf
        from kokoro_onnx import Kokoro

        voice_id = str(config.get("tts", "voice", default="ff_siwis"))
        valid_ids = {v for v, _ in CURATED_KOKORO_VOICES}
        if voice_id not in valid_ids:
            lang_cfg = str(config.get("general", "language", default="fr")).lower()
            voice_id = "ff_siwis" if lang_cfg == "fr" else "af_heart"

        lang_map = {"f": "fr-fr", "a": "en-us", "b": "en-gb", "e": "es", "i": "it", "p": "pt-br", "j": "ja", "z": "cmn"}
        k_lang = lang_map.get(voice_id[0], "en-us")

        rate_str = str(config.get("tts", "rate", default="+0%")).replace("%", "").replace("+", "")
        try:
            speed = max(0.6, min(1.8, 1.0 + int(rate_str) / 100.0))
        except ValueError:
            speed = 1.0

        k_dir = MODELS_DIR / "kokoro"
        k_dir.mkdir(parents=True, exist_ok=True)
        model_path = k_dir / "kokoro-v1.0.onnx"
        voices_path = k_dir / "voices-v1.0.bin"

        loop = asyncio.get_event_loop()

        def _synth() -> io.BytesIO:
            if not model_path.exists():
                conversation_logger.log_event("TTS", "Downloading Kokoro ONNX model into AiVoiceData/models/kokoro")
                urllib.request.urlretrieve(
                    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
                    model_path,
                )
            if not voices_path.exists():
                urllib.request.urlretrieve(
                    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
                    voices_path,
                )
            if TTSPlayer._kokoro_instance is None:
                TTSPlayer._kokoro_instance = Kokoro(str(model_path), str(voices_path))
            samples, sr = TTSPlayer._kokoro_instance.create(text, voice=voice_id, speed=speed, lang=k_lang)
            buf = io.BytesIO()
            sf.write(buf, samples, sr, format="WAV", subtype="PCM_16")
            buf.seek(0)
            return buf

        audio_buf = await loop.run_in_executor(None, _synth)
        if not self._cancel_event.is_set():
            await self._play_buffer(audio_buf)

    async def _speak_edge(self, text: str) -> None:
        import edge_tts

        voice = str(config.get("tts", "voice", default="fr-FR-DeniseNeural"))
        if not voice or "-" not in voice or "_" in voice:
            voice = "fr-FR-DeniseNeural"
        rate = str(config.get("tts", "rate", default="+25%"))
        pitch = str(config.get("tts", "pitch", default="+0Hz"))

        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        audio_buf = io.BytesIO()
        async for chunk in communicate.stream():
            if self._cancel_event.is_set():
                return
            if chunk["type"] == "audio":
                audio_buf.write(chunk["data"])

        if self._cancel_event.is_set() or audio_buf.tell() == 0:
            return
        audio_buf.seek(0)
        await self._play_buffer(audio_buf)

    async def _speak_piper(self, text: str) -> None:
        """Synthesize using local Piper Neural AI ONNX voice (auto-downloads once into AiVoiceData/models)."""
        import urllib.request
        from piper.voice import PiperVoice

        voice_id = str(config.get("tts", "voice", default="fr_FR-siwis-medium"))
        if voice_id not in _PIPER_HF_MAP:
            voice_id = "fr_FR-siwis-medium"

        piper_dir = MODELS_DIR / "piper"
        piper_dir.mkdir(parents=True, exist_ok=True)
        onnx_path = piper_dir / f"{voice_id}.onnx"
        json_path = piper_dir / f"{voice_id}.onnx.json"

        loop = asyncio.get_event_loop()

        def _synth() -> io.BytesIO:
            if not onnx_path.exists() or not json_path.exists():
                rel = _PIPER_HF_MAP[voice_id]
                base_url = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
                urllib.request.urlretrieve(base_url + rel, onnx_path)
                urllib.request.urlretrieve(base_url + rel + ".json", json_path)

            voice = PiperVoice.load(str(onnx_path), config_path=str(json_path))
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                if hasattr(voice, "synthesize_wav"):
                    voice.synthesize_wav(text, wf)
                else:
                    voice.synthesize(text, wf)
            buf.seek(0)
            return buf

        audio_buf = await loop.run_in_executor(None, _synth)
        if not self._cancel_event.is_set():
            await self._play_buffer(audio_buf)

    async def _speak_google(self, text: str) -> None:
        from gtts import gTTS

        lang = str(config.get("tts", "voice", default="fr"))
        if len(lang) > 5 or ("-" in lang and lang != "zh-CN"):
            lang = lang.split("-")[0]

        loop = asyncio.get_event_loop()

        def _synth() -> io.BytesIO:
            buf = io.BytesIO()
            tts = gTTS(text=text, lang=lang, slow=False)
            tts.write_to_fp(buf)
            buf.seek(0)
            return buf

        audio_buf = await loop.run_in_executor(None, _synth)
        if not self._cancel_event.is_set():
            await self._play_buffer(audio_buf)

    async def _speak_sapi(self, text: str) -> None:
        import tempfile
        loop = asyncio.get_event_loop()
        cancel = self._cancel_event
        vol_pct = _parse_volume_pct(config.get("tts", "volume", default=100))

        def _run() -> Optional[io.BytesIO]:
            if cancel.is_set():
                return None
            co_inited = False
            tmp_path = None
            try:
                if sys.platform == "win32":
                    try:
                        import pythoncom
                        pythoncom.CoInitialize()
                        co_inited = True
                    except Exception:
                        pass
                import pyttsx3
                eng = pyttsx3.init()
                voice_id = str(config.get("tts", "voice", default=""))
                if voice_id and ("HKEY" in voice_id or "\\" in voice_id):
                    try:
                        eng.setProperty("voice", voice_id)
                    except Exception:
                        pass
                eng.setProperty("volume", max(0.0, min(1.0, vol_pct / 100.0)))
                rate_str = str(config.get("tts", "rate", default="+25%"))
                try:
                    offset = int(rate_str.replace("%", "").replace("+", ""))
                    eng.setProperty("rate", max(80, min(380, 200 + int(200 * offset / 100))))
                except ValueError:
                    eng.setProperty("rate", 220)
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                    tmp_path = tf.name
                eng.save_to_file(text, tmp_path)
                eng.runAndWait()
                raw = Path(tmp_path).read_bytes() if Path(tmp_path).exists() else b""
                if len(raw) > 44:
                    buf = io.BytesIO(raw)
                    buf.seek(0)
                    return buf
                eng.say(text)
                eng.runAndWait()
                return None
            finally:
                if tmp_path and Path(tmp_path).exists():
                    try:
                        Path(tmp_path).unlink()
                    except Exception:
                        pass
                if co_inited:
                    try:
                        import pythoncom
                        pythoncom.CoUninitialize()
                    except Exception:
                        pass

        audio_buf = await loop.run_in_executor(None, _run)
        if audio_buf is not None and not self._cancel_event.is_set():
            await self._play_buffer(audio_buf)

    async def _speak_windows_onecore(self, text: str) -> None:
        if sys.platform != "win32":
            await self._speak_sapi(text)
            return
        import tempfile
        loop = asyncio.get_event_loop()
        vol_pct = _parse_volume_pct(config.get("tts", "volume", default=100))
        safe_txt = text.replace("'", "''")
        rate_str = str(config.get("tts", "rate", default="+25%")).replace("%", "").replace("+", "")
        try:
            ps_rate = max(-10, min(10, round(int(rate_str) / 10)))
        except ValueError:
            ps_rate = 2

        def _run() -> Optional[io.BytesIO]:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                tmp_path = tf.name
            try:
                safe_wav = tmp_path.replace("'", "''")
                ps = (
                    "Add-Type -AssemblyName System.Speech; "
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    f"$s.Volume = {vol_pct}; $s.Rate = {ps_rate}; "
                    f"$s.SetOutputToWaveFile('{safe_wav}'); "
                    f"$s.Speak('{safe_txt}'); $s.SetOutputToNull(); $s.Dispose()"
                )
                flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], creationflags=flags, timeout=25)
                raw = Path(tmp_path).read_bytes() if Path(tmp_path).exists() else b""
                if len(raw) > 44:
                    buf = io.BytesIO(raw)
                    buf.seek(0)
                    return buf
            finally:
                if Path(tmp_path).exists():
                    try:
                        Path(tmp_path).unlink()
                    except Exception:
                        pass
            return None

        audio_buf = await loop.run_in_executor(None, _run)
        if audio_buf is not None and not self._cancel_event.is_set():
            await self._play_buffer(audio_buf)

    async def _play_buffer(self, audio_buf: io.BytesIO) -> None:
        try:
            import sounddevice as sd
            import soundfile as sf
        except ImportError:
            return

        loop = asyncio.get_event_loop()
        cancel = self._cancel_event
        out_dev = resolve_output_device()
        vol_gain = max(0.0, min(1.5, _parse_volume_pct(config.get("tts", "volume", default=100)) / 100.0))

        def _run() -> None:
            try:
                audio_buf.seek(0)
                data, samplerate = sf.read(audio_buf, dtype="float32")
                if vol_gain != 1.0:
                    data = data * vol_gain
                src_ch = 1 if data.ndim == 1 else data.shape[1]
                target_dev, target_sr, target_ch = pick_compatible_output_params(
                    out_dev, preferred_rate=int(samplerate), preferred_channels=src_ch
                )
                adapted = resample_and_adapt_audio(data, int(samplerate), target_sr, target_ch)
                idx = 0
                block = max(256, int(target_sr * 0.05))
                with sd.OutputStream(
                    samplerate=target_sr,
                    channels=target_ch,
                    dtype="float32",
                    device=target_dev,
                ) as stream:
                    while idx < len(adapted):
                        if cancel.is_set():
                            break
                        end = min(idx + block, len(adapted))
                        stream.write(adapted[idx:end])
                        idx = end
            except Exception as e:
                conversation_logger.log_event("TTS", "Playback error", str(e), level="WARN")
                raise

        await loop.run_in_executor(None, _run)


tts_player = TTSPlayer()
