"""
AiVoice — GitHub Update Checker & Installer

Checks a remote GitHub version.json manifest (not published yet).
Validates version numbers, enforces HTTPS downloads, sanitizes filenames,
and can download + launch the installer if a newer version is available.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import aiohttp

from app.core.config import APP_VERSION, config


@dataclass
class UpdateInfo:
    available: bool
    current_version: str
    latest_version: str
    download_url: str = ""
    release_notes: str = ""
    error: str = ""


def parse_version(ver: str) -> tuple[int, ...]:
    """Parse semantic version string like '1.2.0' into a comparable tuple."""
    nums = re.findall(r"\d+", ver or "0")
    return tuple(int(n) for n in nums) if nums else (0,)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def _is_safe_https_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and bool(parsed.netloc)
    except Exception:
        return False


async def check_for_updates(manifest_url: Optional[str] = None) -> UpdateInfo:
    """Fetch version.json from GitHub and compare against APP_VERSION."""
    url = (manifest_url or config.get("general", "update_check_url", default="")).strip()
    if not url or not _is_safe_https_url(url):
        return UpdateInfo(
            available=False,
            current_version=APP_VERSION,
            latest_version=APP_VERSION,
            error="Update URL not configured or invalid.",
        )

    timeout = aiohttp.ClientTimeout(total=8)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return UpdateInfo(
                        available=False,
                        current_version=APP_VERSION,
                        latest_version=APP_VERSION,
                        error=f"HTTP {resp.status}",
                    )
                data = await resp.json(content_type=None)
                latest = str(data.get("version", APP_VERSION)).strip()
                dl_url = str(data.get("download_url", "")).strip()
                notes = str(data.get("notes", "")).strip()
                return UpdateInfo(
                    available=is_newer_version(latest, APP_VERSION) and _is_safe_https_url(dl_url),
                    current_version=APP_VERSION,
                    latest_version=latest,
                    download_url=dl_url,
                    release_notes=notes,
                )
    except Exception as e:
        return UpdateInfo(
            available=False,
            current_version=APP_VERSION,
            latest_version=APP_VERSION,
            error=str(e),
        )


async def download_and_launch_installer(download_url: str) -> Optional[Path]:
    """Download the installer from a verified HTTPS URL to temp and launch it."""
    if not _is_safe_https_url(download_url):
        raise ValueError("Unsafe download URL: only HTTPS is allowed.")

    parsed = urlparse(download_url)
    raw_name = Path(parsed.path).name or "AiVoice-Setup.exe"
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name)
    if not safe_name.endswith((".exe", ".msi", ".AppImage", ".deb", ".sh")):
        safe_name += ".exe" if sys.platform == "win32" else ".AppImage"

    dest = Path(tempfile.gettempdir()) / safe_name
    timeout = aiohttp.ClientTimeout(total=120)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(download_url) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Download failed with HTTP {resp.status}")
            with open(dest, "wb") as f:
                async for chunk in resp.content.iter_chunked(65536):
                    f.write(chunk)

    if sys.platform == "win32":
        os.startfile(str(dest))  # type: ignore[attr-defined]
    else:
        os.chmod(dest, 0o755)
        subprocess.Popen([str(dest)], start_new_session=True)
    return dest
