"""
AiVoice — Text-to-Speech Module (3 Reliable Engines)

1. Microsoft Edge Neural (`edge`) — Smooth neural AI voices
2. Windows SAPI5 (`sapi`) — Built-in offline Windows voices
3. Google TTS (`google`) — Multilingual Google voices

Thread-safe cancellation & locking (`threading.Event` + `threading.Lock`) so repeated tests
across separate temporary event loops never hit "bound to a different event loop" errors.
"""

from __future__ import annotations

import asyncio
import io
import re
import sys
import tempfile
import threading
from pathlib import Path
from typing import Optional

from app.core.audio_devices import (
    pick_compatible_output_params,
    resample_and_adapt_audio,
    resolve_output_device,
)
from app.core.config import config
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
    """Strip non-spoken [[nospeak]] blocks, URLs, code blocks, and Markdown punctuation for natural TTS."""
    speak_blocks = re.findall(r"\[\[speak\]\]([\s\S]*?)\[\[/speak\]\]", text, flags=re.IGNORECASE)
    if speak_blocks:
        cleaned = " ".join(speak_blocks)
    else:
        cleaned = re.sub(r"\[\[nospeak\]\][\s\S]*?\[\[/nospeak\]\]", " ", text, flags=re.IGNORECASE)
        cleaned = re.sub(r"\[\[/?speak\]\]", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"```[\s\S]*?```", " ", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"[A-Za-z]:\\(?:[^\s\\/:*?\"<>|]+\\)*([^\s\\/:*?\"<>|]+)", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"[*_~|>]+", " ", cleaned)
    cleaned = re.sub(r"^\s*[-+•]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def list_voices_for_engine(engine: str) -> list[tuple[str, str]]:
    if engine == "edge":
        return list(CURATED_EDGE_VOICES)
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
    return voices or [("default", "Voix Windows SAPI5 par défaut")]


class TTSPlayer:
    """Thread-safe & multi-loop-safe TTS player for Edge Neural, Windows SAPI5, and Google TTS."""

    def __init__(self) -> None:
        self._cancel_event = threading.Event()
        self._play_lock = threading.Lock()
        self._is_speaking = False
        self._muted: bool = bool(config.get("tts", "muted", default=False))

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

        loop = asyncio.get_running_loop()
        engine = str(config.get("tts", "engine", default="edge")).lower()
        if engine not in ("edge", "sapi", "google"):
            engine = "edge"

        def _sync_speak() -> None:
            with self._play_lock:
                if self._muted and not bypass_mute:
                    return
                self._cancel_event.clear()
                self._is_speaking = True
                try:
                    if engine == "edge":
                        asyncio.run(self._speak_edge_async(spoken_text))
                    elif engine == "google":
                        self._speak_google_sync(spoken_text)
                    else:
                        self._speak_sapi_sync(spoken_text)
                except Exception as e:
                    conversation_logger.log_event("TTS", f"Primary TTS ({engine}) error, trying fallback", str(e), level="WARN")
                    try:
                        if engine != "sapi":
                            self._speak_sapi_sync(spoken_text)
                        else:
                            asyncio.run(self._speak_edge_async(spoken_text))
                    except Exception as e2:
                        conversation_logger.log_event("TTS", "Fallback TTS failed", str(e2), level="ERROR")
                        raise
                finally:
                    self._is_speaking = False

        await loop.run_in_executor(None, _sync_speak)

    async def speak_test(self, text: str) -> None:
        await self.speak(text, bypass_mute=True, interrupt_current=True)

    async def cancel(self) -> None:
        self._cancel_event.set()
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        if self._is_speaking:
            await asyncio.sleep(0.06)
        self._is_speaking = False

    async def _speak_edge_async(self, text: str) -> None:
        import edge_tts

        voice = str(config.get("tts", "voice", default="fr-FR-DeniseNeural"))
        if not voice or "-" not in voice or "_" in voice:
            lang_cfg = str(config.get("general", "language", default="fr")).lower()
            default_map = {
                "fr": "fr-FR-DeniseNeural",
                "en": "en-US-AriaNeural",
                "es": "es-ES-ElviraNeural",
                "de": "de-DE-KatjaNeural",
                "it": "it-IT-ElsaNeural",
                "pt": "pt-BR-FranciscaNeural",
                "ja": "ja-JP-NanamiNeural",
                "ko": "ko-KR-SunHiNeural",
                "zh": "zh-CN-XiaoxiaoNeural",
                "ar": "ar-SA-ZariyahNeural",
            }
            voice = default_map.get(lang_cfg, "en-US-AriaNeural")
        rate = str(config.get("tts", "rate", default="+25%")).strip() or "+0%"
        if not rate.startswith(("+", "-")):
            rate = f"+{rate}"
        if not rate.endswith("%"):
            rate = f"{rate}%"
        pitch = str(config.get("tts", "pitch", default="+0Hz")).strip() or "+0Hz"
        if not pitch.startswith(("+", "-")):
            pitch = f"+{pitch}"
        if not pitch.endswith("Hz"):
            pitch = f"{pitch}Hz"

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
        self._play_buffer_sync(audio_buf)

    def _speak_google_sync(self, text: str) -> None:
        from gtts import gTTS

        lang = str(config.get("tts", "voice", default="fr"))
        if len(lang) > 5 or ("-" in lang and lang != "zh-CN"):
            lang = lang.split("-")[0]

        buf = io.BytesIO()
        tts = gTTS(text=text, lang=lang, slow=False)
        tts.write_to_fp(buf)
        buf.seek(0)
        if not self._cancel_event.is_set():
            self._play_buffer_sync(buf)

    def _speak_sapi_sync(self, text: str) -> None:
        if self._cancel_event.is_set():
            return
        vol_pct = _parse_volume_pct(config.get("tts", "volume", default=100))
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
            if len(raw) > 44 and not self._cancel_event.is_set():
                buf = io.BytesIO(raw)
                buf.seek(0)
                self._play_buffer_sync(buf)
            elif not self._cancel_event.is_set():
                eng.say(text)
                eng.runAndWait()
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

    def _play_buffer_sync(self, audio_buf: io.BytesIO) -> None:
        try:
            import sounddevice as sd
            import soundfile as sf
        except ImportError:
            return

        out_dev = resolve_output_device()
        vol_gain = max(0.0, min(1.5, _parse_volume_pct(config.get("tts", "volume", default=100)) / 100.0))

        try:
            import numpy as np
            audio_buf.seek(0)
            data, samplerate = sf.read(audio_buf, dtype="float32")
            if vol_gain != 1.0:
                data = np.clip(data * vol_gain, -0.98, 0.98)
            src_ch = 1 if data.ndim == 1 else data.shape[1]
            target_dev, target_sr, target_ch = pick_compatible_output_params(
                out_dev, preferred_rate=int(samplerate), preferred_channels=src_ch
            )
            adapted = resample_and_adapt_audio(data, int(samplerate), target_sr, target_ch)
            # Soft 8ms fade-in/out to eliminate speaker pop/click
            fade_n = min(int(target_sr * 0.008), len(adapted) // 4)
            if fade_n > 1:
                ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
                if adapted.ndim == 2:
                    ramp = ramp[:, None]
                adapted[:fade_n] *= ramp
                adapted[-fade_n:] *= ramp[::-1]
            idx = 0
            block = max(256, int(target_sr * 0.05))
            with sd.OutputStream(
                samplerate=target_sr,
                channels=target_ch,
                dtype="float32",
                device=target_dev,
            ) as stream:
                while idx < len(adapted):
                    if self._cancel_event.is_set():
                        break
                    end = min(idx + block, len(adapted))
                    stream.write(adapted[idx:end])
                    idx = end
        except Exception as e:
            conversation_logger.log_event("TTS", "Playback error", str(e), level="WARN")
            raise


tts_player = TTSPlayer()
