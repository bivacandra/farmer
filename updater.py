"""
Auto-Updater module for Tantra Online Farmer Macro.
Checks GitHub Releases for new versions, downloads TantraFarmer.exe,
and seamlessly applies updates on Windows.
"""

import os
import sys
import json
import re
import ssl
import tempfile
import urllib.request
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, Callable, Tuple, List

GITHUB_REPO = "bivacandra/farmer"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
LATEST_RELEASE_WEB = f"https://github.com/{GITHUB_REPO}/releases/latest"


def _build_ssl_context() -> ssl.SSLContext:
    """Builds a verified SSL context combining certifi CA bundle and Windows cert stores."""
    ca_file = None
    try:
        import certifi
        ca_path = certifi.where()
        if ca_path and os.path.exists(ca_path):
            ca_file = ca_path
    except Exception:
        pass

    if not ca_file and getattr(sys, "frozen", False):
        base_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        for candidate in (
            base_dir / "certifi" / "cacert.pem",
            base_dir / "_internal" / "certifi" / "cacert.pem",
        ):
            if candidate.exists():
                ca_file = str(candidate)
                break

    ctx = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()

    # Also load Windows system ROOT & CA certificates (fixes antivirus/ISP proxy/local issuer errors)
    if sys.platform == "win32" and hasattr(ssl, "enum_certificates"):
        pem_chunks = []
        for store_name in ("ROOT", "CA"):
            try:
                for cert_bytes, encoding, trust in ssl.enum_certificates(store_name):
                    if encoding == "x509_asn" and (trust is True or bool(trust)):
                        pem_chunks.append(ssl.DER_cert_to_PEM_cert(cert_bytes))
            except Exception:
                pass
        if pem_chunks:
            try:
                ctx.load_verify_locations(cadata="\n".join(pem_chunks))
            except Exception:
                for pem in pem_chunks:
                    try:
                        ctx.load_verify_locations(cadata=pem)
                    except Exception:
                        pass

    return ctx


def parse_version(ver_str: str) -> Tuple[int, ...]:
    """Extracts integer tuple from version string like 'v1.0.5' -> (1, 0, 5)."""
    parts = re.findall(r"\d+", ver_str)
    return tuple(int(p) for p in parts) if parts else (0,)


def _pick_asset_from_list(assets: List[Dict[str, Any]]) -> Tuple[Optional[str], int, str]:
    """Picks preferred executable asset: Setup.exe -> TantraFarmer.exe -> any .exe."""
    checks = [
        lambda n: "setup" in n and n.endswith(".exe"),
        lambda n: n == "tantrafarmer.exe",
        lambda n: n.endswith(".exe"),
    ]
    for predicate in checks:
        for asset in assets:
            name = str(asset.get("name", ""))
            if predicate(name.lower()):
                url = asset.get("browser_download_url")
                if url:
                    return url, int(asset.get("size", 0) or 0), name
    return None, 0, ""


def _check_via_web_redirect(
    current_version: str, timeout: float, ssl_ctx: ssl.SSLContext
) -> Optional[Dict[str, Any]]:
    """
    Rate-limit-free fallback using GitHub web /releases/latest redirect
    and /releases/expanded_assets/<tag>.
    """
    headers = {
        "User-Agent": "TantraFarmer-AutoUpdater",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    req = urllib.request.Request(LATEST_RELEASE_WEB, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
        final_url = resp.geturl()

    m = re.search(r"/releases/tag/([^/?#]+)", final_url)
    if not m:
        raise RuntimeError(f"Tidak dapat membaca tag rilis dari URL: {final_url}")
    latest_tag = m.group(1).strip()

    if parse_version(latest_tag) <= parse_version(current_version):
        return None

    assets: List[Dict[str, Any]] = []
    expanded_url = f"https://github.com/{GITHUB_REPO}/releases/expanded_assets/{latest_tag}"
    try:
        req_exp = urllib.request.Request(expanded_url, headers=headers)
        with urllib.request.urlopen(req_exp, timeout=timeout, context=ssl_ctx) as exp_resp:
            html = exp_resp.read().decode("utf-8", errors="ignore")
        links = re.findall(r'href="([^"]*/releases/download/[^"]+\.exe)"', html, re.IGNORECASE)
        for link in links:
            full_link = link if link.startswith("http") else f"https://github.com{link}"
            assets.append({"name": full_link.rsplit("/", 1)[-1], "browser_download_url": full_link, "size": 0})
    except Exception:
        pass

    download_url, asset_size, asset_name = _pick_asset_from_list(assets)
    if not download_url:
        asset_name = "TantraFarmer-Setup.exe"
        download_url = f"https://github.com/{GITHUB_REPO}/releases/download/{latest_tag}/{asset_name}"

    return {
        "current_version": current_version,
        "latest_version": latest_tag,
        "release_name": latest_tag,
        "release_notes": "",
        "download_url": download_url,
        "asset_name": asset_name,
        "asset_size": asset_size,
        "html_url": final_url,
    }


def check_for_updates(
    current_version: str,
    timeout: float = 12.0,
    raise_on_error: bool = False
) -> Optional[Dict[str, Any]]:
    """
    Checks GitHub Releases for a newer version.
    Tries GitHub REST API first, then falls back to rate-limit-free web redirect.
    Returns update info dict if a newer version is available, else None.
    """
    ssl_ctx = _build_ssl_context()
    headers = {
        "User-Agent": "TantraFarmer-AutoUpdater",
        "Accept": "application/vnd.github.v3+json",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }

    api_error: Optional[Exception] = None
    try:
        req = urllib.request.Request(LATEST_RELEASE_API, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
            if resp.status != 200:
                raise RuntimeError(f"GitHub API HTTP {resp.status}")
            data = json.loads(resp.read().decode("utf-8"))

        latest_tag = data.get("tag_name", "").strip()
        if not latest_tag:
            raise RuntimeError("tag_name kosong pada respons GitHub API.")

        if parse_version(latest_tag) <= parse_version(current_version):
            return None

        download_url, asset_size, asset_name = _pick_asset_from_list(data.get("assets", []))
        if not download_url:
            raise RuntimeError(f"Asset installer belum tersedia pada rilis {latest_tag}.")

        return {
            "current_version": current_version,
            "latest_version": latest_tag,
            "release_name": data.get("name", latest_tag),
            "release_notes": data.get("body", ""),
            "download_url": download_url,
            "asset_name": asset_name,
            "asset_size": asset_size,
            "html_url": data.get("html_url", ""),
        }
    except Exception as e:
        api_error = e

    # Fallback without GitHub API rate limits (handles HTTP 403 rate limit / API timeout)
    try:
        return _check_via_web_redirect(current_version, timeout=timeout, ssl_ctx=ssl_ctx)
    except Exception as web_err:
        err_msg = f"Gagal memeriksa pembaruan (API: {api_error} | Web: {web_err})"
        print(f"[Updater] {err_msg}")
        if raise_on_error:
            raise RuntimeError(err_msg) from web_err
        return None


def download_update(
    download_url: str,
    target_dir: Optional[Path] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_flag: Optional[Callable[[], bool]] = None
) -> Path:
    """
    Downloads the new update file into target_dir (defaults to %TEMP%/TantraFarmer_update).
    Detects if downloading an installer (Setup.exe) or standalone exe.
    Calls progress_callback(downloaded_bytes, total_bytes) periodically.
    """
    if target_dir is None:
        target_dir = Path(tempfile.gettempdir()) / "TantraFarmer_update"
    target_dir.mkdir(parents=True, exist_ok=True)

    is_setup = "setup" in download_url.lower()
    target_filename = "TantraFarmer-Setup_update.exe" if is_setup else "TantraFarmer_update.exe"
    target_file = target_dir / target_filename

    if target_file.exists():
        try:
            target_file.unlink()
        except Exception:
            pass

    ssl_ctx = _build_ssl_context()
    req = urllib.request.Request(
        download_url,
        headers={"User-Agent": "TantraFarmer-AutoUpdater", "Cache-Control": "no-cache"}
    )

    with urllib.request.urlopen(req, timeout=30.0, context=ssl_ctx) as resp:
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
      it executes the installer silently via 'start /wait' targeting the current app folder,
      then launches the updated TantraFarmer.exe on the user's desktop.
    - If update_file is a standalone TantraFarmer.exe, it swaps the executable.
    """
    if getattr(sys, "frozen", False):
        target_exe = Path(sys.executable).resolve()
    else:
        # Running in dev mode (python gui.py)
        target_exe = (update_file.parent / "TantraFarmer.exe").resolve()

    update_abs = update_file.resolve()
    target_abs = target_exe.resolve()
    target_dir = target_abs.parent
    bat_file = update_file.parent / "updater.bat"
    log_file = update_file.parent / "updater.log"
    is_installer = "setup" in update_file.name.lower()

    if is_installer:
        # Inno Setup silent install with explicit wait, updater.log diagnostics, and config.json backup
        bat_content = f"""@echo off
chcp 65001 > nul
setlocal
title Tantra Farmer Auto-Updater
echo [%date% %time%] Memulai pembaruan Tantra Farmer Macro... > "{str(log_file)}"
echo Menyiapkan instalasi pembaruan Tantra Farmer Macro...
echo Target folder: "{str(target_dir)}"

:: Tunggu proses aplikasi lama benar-benar keluar dan melepas lock file
timeout /t 2 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 3 > nul
taskkill /f /im "{target_abs.name}" > nul 2>&1
timeout /t 1 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 2 > nul

:: Cadangkan file config.json milik user sebagai proteksi ekstra
if exist "{str(target_dir)}\\config.json" (
    copy /y "{str(target_dir)}\\config.json" "{str(target_dir)}\\config.json.bak" > nul 2>&1
)

:: Jalankan Inno Setup Installer dan WAJIB tunggu hingga selesai
echo Memasang pembaruan versi terbaru, mohon tunggu...
echo [%date% %time%] Menjalankan installer: "{str(update_abs)}" >> "{str(log_file)}"
start "" /wait "{str(update_abs)}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /DIR="{str(target_dir)}"
set INSTALL_ERR=%errorlevel%
echo [%date% %time%] Installer selesai dengan exit code: %INSTALL_ERR% >> "{str(log_file)}"

:: Pulihkan config.json milik user jika installer sempat meresetnya
if exist "{str(target_dir)}\\config.json.bak" (
    copy /y "{str(target_dir)}\\config.json.bak" "{str(target_dir)}\\config.json" > nul 2>&1
    del /f /q "{str(target_dir)}\\config.json.bak" > nul 2>&1
)

if %INSTALL_ERR% neq 0 (
    echo [PERINGATAN] Installer keluar dengan kode %INSTALL_ERR%. Lihat log di: "{str(log_file)}"
    timeout /t 4 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 5 > nul
) else (
    del /f /q "{str(update_abs)}" > nul 2>&1
)

:: Jalankan kembali aplikasi versi terbaru dengan working directory yang tepat
timeout /t 1 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 2 > nul
if exist "{str(target_abs)}" (
    echo [%date% %time%] Meluncurkan ulang: "{str(target_abs)}" >> "{str(log_file)}"
    echo Membuka kembali Tantra Farmer Macro...
    start "" /D "{str(target_dir)}" "{str(target_abs)}"
) else (
    echo [%date% %time%] File executable tidak ditemukan setelah install: "{str(target_abs)}" >> "{str(log_file)}"
    echo Gagal menemukan "{str(target_abs)}" setelah update!
    timeout /t 5 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 6 > nul
)

(goto) 2>nul & del "%~f0"
exit
"""
    else:
        # Standalone binary swap
        bat_content = f"""@echo off
chcp 65001 > nul
setlocal
title Tantra Farmer Auto-Updater
echo [%date% %time%] Memulai swap binary... > "{str(log_file)}"
echo Menyiapkan pembaruan Tantra Farmer Macro...
timeout /t 2 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 3 > nul

:: Tutup proses makro lama jika masih aktif
taskkill /f /im "{target_abs.name}" > nul 2>&1
timeout /t 1 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 2 > nul

set RETRIES=0
:RETRY
set /a RETRIES+=1
move /y "{str(update_abs)}" "{str(target_abs)}" > nul 2>&1
if exist "{str(update_abs)}" (
    if %RETRIES% geq 10 goto FAILED
    timeout /t 1 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 2 > nul
    goto RETRY
)

:LAUNCH
echo [%date% %time%] Meluncurkan ulang: "{str(target_abs)}" >> "{str(log_file)}"
start "" /D "{str(target_dir)}" "{str(target_abs)}"
(goto) 2>nul & del "%~f0"
exit

:FAILED
echo [%date% %time%] Gagal memindahkan update file >> "{str(log_file)}"
echo Update gagal memindahkan file. Silakan timpa file TantraFarmer.exe secara manual.
timeout /t 5 /nobreak > nul 2>&1 || ping 127.0.0.1 -n 6 > nul
(goto) 2>nul & del "%~f0"
exit
"""

    try:
        with open(bat_file, "w", encoding="utf-8") as f:
            f.write(bat_content)

        if sys.platform == "win32":
            # Use CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP (never combine DETACHED_PROCESS + CREATE_NO_WINDOW)
            # so Inno Setup / UAC and relaunched GUI app run cleanly in the active Windows desktop session.
            flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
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

        # Terminate current app cleanly so files can be overwritten
        os._exit(0)
    except Exception as e:
        print(f"[Updater] Gagal menjalankan skrip pembaruan: {e}")
        raise e
