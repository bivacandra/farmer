"""
Auto-Updater module for Tantra Online Farmer Macro.
Checks GitHub Releases for new versions, downloads TantraFarmer.exe,
and seamlessly applies updates on Windows.
"""

import os
import sys
import json
import re
import urllib.request
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, Callable, Tuple

GITHUB_REPO = "bivacandra/farmer"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"


def parse_version(ver_str: str) -> Tuple[int, ...]:
    """Extracts integer tuple from version string like 'v1.0.5' -> (1, 0, 5)."""
    parts = re.findall(r"\d+", ver_str)
    return tuple(int(p) for p in parts) if parts else (0,)


def check_for_updates(current_version: str, timeout: float = 5.0) -> Optional[Dict[str, Any]]:
    """
    Checks GitHub Releases API for a newer version.
    Returns update info dict if a newer version is available, else None.
    """
    try:
        req = urllib.request.Request(
            LATEST_RELEASE_API,
            headers={"User-Agent": "TantraFarmer-AutoUpdater", "Accept": "application/vnd.github.v3+json"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))

        latest_tag = data.get("tag_name", "").strip()
        if not latest_tag:
            return None

        current_tuple = parse_version(current_version)
        latest_tuple = parse_version(latest_tag)

        if latest_tuple <= current_tuple:
            return None

        # Prioritize TantraFarmer-Setup.exe (installer) if available,
        # because the app is packaged as onedir collection (contains _internal/, dlls, etc.)
        # Running the installer seamlessly updates all files and dependencies.
        download_url = None
        asset_size = 0
        asset_name = ""
        
        # 1st priority: TantraFarmer-Setup.exe (Installer that cleanly updates entire onedir suite)
        for asset in data.get("assets", []):
            name = asset.get("name", "")
            if "setup" in name.lower() and name.lower().endswith(".exe"):
                download_url = asset.get("browser_download_url")
                asset_size = asset.get("size", 0)
                asset_name = name
                break

        # 2nd priority: TantraFarmer.exe directly
        if not download_url:
            for asset in data.get("assets", []):
                name = asset.get("name", "")
                if name.lower() == "tantrafarmer.exe":
                    download_url = asset.get("browser_download_url")
                    asset_size = asset.get("size", 0)
                    asset_name = name
                    break

        # 3rd priority: Any other .exe asset
        if not download_url:
            for asset in data.get("assets", []):
                name = asset.get("name", "")
                if name.lower().endswith(".exe"):
                    download_url = asset.get("browser_download_url")
                    asset_size = asset.get("size", 0)
                    asset_name = name
                    break

        if not download_url:
            return None

        return {
            "current_version": current_version,
            "latest_version": latest_tag,
            "release_name": data.get("name", latest_tag),
            "release_notes": data.get("body", ""),
            "download_url": download_url,
            "asset_name": asset_name,
            "asset_size": asset_size,
            "html_url": data.get("html_url", "")
        }
    except Exception as e:
        print(f"[Updater] Error checking for updates: {e}")
        return None


def download_update(
    download_url: str,
    target_dir: Path,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_flag: Optional[Callable[[], bool]] = None
) -> Path:
    """
    Downloads the new update file into target_dir.
    Detects if downloading an installer (Setup.exe) or standalone exe.
    Calls progress_callback(downloaded_bytes, total_bytes) periodically.
    """
    is_setup = "setup" in download_url.lower()
    target_filename = "TantraFarmer-Setup_update.exe" if is_setup else "TantraFarmer_update.exe"
    target_file = target_dir / target_filename

    if target_file.exists():
        try:
            target_file.unlink()
        except Exception:
            pass

    req = urllib.request.Request(
        download_url,
        headers={"User-Agent": "TantraFarmer-AutoUpdater"}
    )

    with urllib.request.urlopen(req, timeout=30.0) as resp:
        total_size = int(resp.headers.get("content-length", 0))
        downloaded = 0
        chunk_size = 64 * 1024  # 64 KB

        with open(target_file, "wb") as f:
            while True:
                if cancel_flag and cancel_flag():
                    f.close()
                    try:
                        target_file.unlink()
                    except Exception:
                        pass
                    raise InterruptedError("Unduhan dibatalkan oleh pengguna.")

                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_callback:
                    progress_callback(downloaded, total_size)

    return target_file


def apply_update_and_restart(update_file: Path) -> None:
    """
    Replaces the current application with the new version and restarts cleanly.
    - If update_file is an Inno Setup installer (TantraFarmer-Setup_update.exe),
      it executes the installer silently with /SILENT /CLOSEAPPLICATIONS,
      allowing Inno Setup to seamlessly overwrite all files/modules and relaunch.
    - If update_file is a standalone TantraFarmer.exe, it swaps the executable.
    """
    if getattr(sys, "frozen", False):
        target_exe = Path(sys.executable).resolve()
    else:
        # Running in dev mode (python gui.py)
        target_exe = (update_file.parent / "TantraFarmer.exe").resolve()

    update_abs = update_file.resolve()
    target_abs = target_exe.resolve()
    bat_file = update_file.parent / "updater.bat"
    is_installer = "setup" in update_file.name.lower()

    if is_installer:
        # Inno Setup silent install and restart with double backup protection for config.json
        bat_content = f"""@echo off
setlocal
echo Menyiapkan instalasi pembaruan Tantra Farmer Macro...
ping 127.0.0.1 -n 2 > nul

:: Tutup proses makro lama agar file tidak terkunci
taskkill /f /im "{target_abs.name}" > nul 2>&1
ping 127.0.0.1 -n 2 > nul

:: Cadangkan file config.json milik user sebagai proteksi ekstra
if exist "{str(target_abs.parent)}\\config.json" (
    copy /y "{str(target_abs.parent)}\\config.json" "{str(target_abs.parent)}\\config.json.bak" > nul 2>&1
)

:: Jalankan Inno Setup Installer secara silent
echo Memasang pembaruan versi terbaru...
"{str(update_abs)}" /SILENT /SP- /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS /DIR="{str(target_abs.parent)}"

:: Pulihkan config.json milik user jika installer sempat meresetnya
if exist "{str(target_abs.parent)}\\config.json.bak" (
    copy /y "{str(target_abs.parent)}\\config.json.bak" "{str(target_abs.parent)}\\config.json" > nul 2>&1
    del /f /q "{str(target_abs.parent)}\\config.json.bak" > nul 2>&1
)

:: Jika installer selesai, pastikan aplikasi terbuka
ping 127.0.0.1 -n 3 > nul
tasklist /fi "imagename eq {target_abs.name}" 2>nul | find /i "{target_abs.name}" >nul
if %errorlevel% neq 0 (
    if exist "{str(target_abs)}" start "" "{str(target_abs)}"
)

:: Hapus installer sementara dan file batch ini
del /f /q "{str(update_abs)}" > nul 2>&1
del "%~f0"
exit
"""
    else:
        # Standalone binary swap
        bat_content = f"""@echo off
setlocal
echo Menyiapkan pembaruan Tantra Farmer Macro...
ping 127.0.0.1 -n 2 > nul

:: Tutup proses makro lama jika masih aktif
taskkill /f /im "{target_abs.name}" > nul 2>&1
ping 127.0.0.1 -n 2 > nul

set RETRIES=0
:RETRY
set /a RETRIES+=1
move /y "{str(update_abs)}" "{str(target_abs)}" > nul 2>&1
if exist "{str(update_abs)}" (
    if %RETRIES% geq 10 goto FAILED
    ping 127.0.0.1 -n 2 > nul
    goto RETRY
)

:LAUNCH
start "" "{str(target_abs)}"
del "%~f0"
exit

:FAILED
echo Update gagal memindahkan file. Silakan timpa file TantraFarmer.exe secara manual.
ping 127.0.0.1 -n 4 > nul
del "%~f0"
exit
"""

    try:
        with open(bat_file, "w", encoding="ascii") as f:
            f.write(bat_content)

        if sys.platform == "win32":
            # DETACHED_PROCESS = 0x00000008, CREATE_NO_WINDOW = 0x08000000
            flags = 0x00000008 | 0x08000000
            subprocess.Popen(
                ["cmd.exe", "/c", str(bat_file.resolve())],
                cwd=str(update_file.parent.resolve()),
                creationflags=flags,
                close_fds=True
            )
        else:
            # Fallback for testing on Linux
            subprocess.Popen(
                ["sh", "-c", f"sleep 1 && mv '{update_abs}' '{target_abs}'"],
                cwd=str(update_file.parent.resolve())
            )

        # Terminate current app cleanly
        os._exit(0)
    except Exception as e:
        print(f"[Updater] Gagal menjalankan skrip pembaruan: {e}")
        raise e
