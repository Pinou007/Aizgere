"""
AiVoice — Audio Device Discovery, Compatible Stream Probing & Sound Cue Playback

- Keeps Windows OS default ("Par défaut (Windows)") cleanly selectable via empty config string `""`
- Lists ALL real hardware & virtual microphones / speakers (skipping generic Windows Sound Mapper wrappers
  and MME 31-char truncated duplicates when DirectSound/WASAPI full names exist)
- Probes hardware-supported sample rates & channels (48000 / 44100 / 24000 / 16000) and resamples cleanly
  so Windows WASAPI / USB / Bluetooth devices never fail with PaErrorCode -9997 (Invalid sample rate)
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Optional

from app.core.config import config

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
SOUNDS_DIR = _BASE_DIR / "assets" / "sounds"

_SKIP_GENERIC_PREFIXES = (
    "mappeur de sons microsoft",
    "microsoft sound mapper",
    "pilote de capture audio principal",
    "primary sound",
    "périphérique audio principal",
)


def _rank_hostapi(api_name: str) -> int:
    low = api_name.lower()
    if "wasapi" in low:
        return 0
    if "directsound" in low:
        return 1
    if "wdm-ks" in low:
        return 3
    return 2  # MME (often truncates device names at 31 chars)


def get_default_device_names() -> tuple[str, str]:
    """Return (default_input_name, default_output_name) as detected from PortAudio."""
    in_name, out_name = "", ""
    try:
        import sounddevice as sd

        try:
            in_name = str(sd.query_devices(kind="input").get("name", "")).strip()
        except Exception:
            pass
        try:
            out_name = str(sd.query_devices(kind="output").get("name", "")).strip()
        except Exception:
            pass
    except Exception:
        pass
    return in_name, out_name


def _list_devices(kind: str) -> list[dict]:
    devices: list[dict] = []
    try:
        import sounddevice as sd

        hostapis = sd.query_hostapis()
        def_pair = sd.default.device
        try:
            default_idx = int(def_pair[0 if kind == "input" else 1])
        except Exception:
            default_idx = -1
        default_name = ""
        try:
            default_name = str(sd.query_devices(kind=kind).get("name", "")).strip()
        except Exception:
            pass

        candidates: list[dict] = []
        chan_key = "max_input_channels" if kind == "input" else "max_output_channels"
        for idx, dev in enumerate(sd.query_devices()):
            if dev.get(chan_key, 0) <= 0:
                continue
            name = str(dev.get("name", f"Device {idx}")).strip()
            low = name.lower()
            if any(low.startswith(pref) for pref in _SKIP_GENERIC_PREFIXES):
                continue
            api_idx = dev.get("hostapi", 0)
            api_name = hostapis[api_idx]["name"] if api_idx < len(hostapis) else ""
            candidates.append({
                "index": idx,
                "name": name,
                "hostapi": api_name,
                "rank": _rank_hostapi(api_name),
                "is_default": idx == default_idx or (bool(default_name) and name.startswith(default_name[:22])),
            })

        candidates.sort(key=lambda d: (0 if d["is_default"] else 1, d["rank"], -len(d["name"])))
        seen_prefixes: list[str] = []
        for c in candidates:
            low = c["name"].lower()
            is_dup = any(
                low == existing or (len(low) >= 26 and existing.startswith(low[:28]))
                for existing in seen_prefixes
            )
            if is_dup:
                continue
            seen_prefixes.append(low)
            devices.append({
                "index": c["index"],
                "name": c["name"],
                "hostapi": c["hostapi"],
                "is_default": c["is_default"],
            })
    except Exception as e:
        print(f"[Audio] Failed to list {kind} devices: {e}")
    return devices


def list_input_devices() -> list[dict]:
    """Return all detected microphones with default device ordered first."""
    return _list_devices("input")


def list_output_devices() -> list[dict]:
    """Return all detected speakers/headsets with default device ordered first."""
    return _list_devices("output")


def resolve_input_device(name: Optional[str] = None) -> Optional[int]:
    target = (name if name is not None else config.get("stt", "mic_device", default="")).strip()
    if not target:
        return None
    for dev in list_input_devices():
        if dev["name"] == target:
            return dev["index"]
    return None


def resolve_output_device(name: Optional[str] = None) -> Optional[int]:
    target = (name if name is not None else config.get("tts", "output_device", default="")).strip()
    if not target:
        return None
    for dev in list_output_devices():
        if dev["name"] == target:
            return dev["index"]
    return None


def _unique_rates(*candidates: Optional[int]) -> list[int]:
    seen: set[int] = set()
    out: list[int] = []
    for r in candidates:
        if r and r > 0 and r not in seen:
            seen.add(r)
            out.append(int(r))
    return out


def pick_compatible_input_params(
    dev_idx: Optional[int],
    preferred_rate: int = 16000,
) -> tuple[Optional[int], int, int]:
    """Probe a supported (device_index, sample_rate, channels) tuple for input."""
    import sounddevice as sd

    targets = [dev_idx] if dev_idx is not None else [None]
    if dev_idx is not None:
        targets.append(None)

    for cand_dev in targets:
        try:
            info = sd.query_devices(cand_dev, "input") if cand_dev is not None else sd.query_devices(kind="input")
            def_sr = int(info.get("default_samplerate", 44100) or 44100)
            max_ch = int(info.get("max_input_channels", 1) or 1)
        except Exception:
            def_sr, max_ch = 44100, 1

        rates = _unique_rates(preferred_rate, def_sr, 48000, 44100, 32000, 22050, 16000)
        chans = [c for c in (1, 2) if c <= max_ch] or [1]
        for sr in rates:
            for ch in chans:
                try:
                    sd.check_input_settings(device=cand_dev, samplerate=sr, channels=ch, dtype="float32")
                    return (cand_dev, sr, ch)
                except Exception:
                    continue
    return (None, 44100, 1)


def pick_compatible_output_params(
    dev_idx: Optional[int],
    preferred_rate: int = 24000,
    preferred_channels: int = 1,
) -> tuple[Optional[int], int, int]:
    """Probe a supported (device_index, sample_rate, channels) tuple for output."""
    import sounddevice as sd

    targets = [dev_idx] if dev_idx is not None else [None]
    if dev_idx is not None:
        targets.append(None)

    for cand_dev in targets:
        try:
            info = sd.query_devices(cand_dev, "output") if cand_dev is not None else sd.query_devices(kind="output")
            def_sr = int(info.get("default_samplerate", 48000) or 48000)
            max_ch = int(info.get("max_output_channels", 2) or 2)
        except Exception:
            def_sr, max_ch = 48000, 2

        rates = _unique_rates(preferred_rate, def_sr, 48000, 44100, 32000, 24000, 22050, 16000)
        chans = []
        for c in (preferred_channels, 2, 1):
            if c <= max_ch and c not in chans:
                chans.append(c)
        if not chans:
            chans = [1]

        for sr in rates:
            for ch in chans:
                try:
                    sd.check_output_settings(device=cand_dev, samplerate=sr, channels=ch, dtype="float32")
                    return (cand_dev, sr, ch)
                except Exception:
                    continue
    return (None, 48000, 1)


def resample_and_adapt_audio(data, src_rate: int, dst_rate: int, dst_channels: int):
    """Adapt channel count and linearly resample float32 PCM audio to target device rate."""
    import numpy as np

    arr = np.asarray(data, dtype=np.float32)
    if arr.size == 0:
        return arr.reshape(0, dst_channels) if dst_channels > 1 else arr

    if arr.ndim == 2 and arr.shape[1] > 1:
        mono = np.mean(arr, axis=1, dtype=np.float32)
    else:
        mono = arr.reshape(-1)

    if src_rate > 0 and dst_rate > 0 and src_rate != dst_rate and len(mono) > 1:
        new_len = max(1, int(round(len(mono) * dst_rate / src_rate)))
        mono = np.interp(
            np.linspace(0.0, len(mono) - 1, new_len),
            np.arange(len(mono)),
            mono,
        ).astype(np.float32)

    if dst_channels <= 1:
        return mono.reshape(-1, 1)
    return np.repeat(mono.reshape(-1, 1), dst_channels, axis=1)


def play_sound_cue(cue_name: str) -> None:
    if not config.get("tts", "sound_effects", default=True):
        return
    wav_path = SOUNDS_DIR / f"{cue_name}.wav"
    if not wav_path.exists():
        return

    def _play() -> None:
        try:
            import sounddevice as sd
            import soundfile as sf

            data, fs = sf.read(str(wav_path), dtype="float32")
            out_dev = resolve_output_device()
            in_ch = 1 if data.ndim == 1 else data.shape[1]
            target_dev, target_sr, target_ch = pick_compatible_output_params(out_dev, int(fs), in_ch)
            adapted = resample_and_adapt_audio(data * 0.45, int(fs), target_sr, target_ch)
            sd.play(adapted, target_sr, device=target_dev)
        except Exception:
            pass

    threading.Thread(target=_play, daemon=True).start()
