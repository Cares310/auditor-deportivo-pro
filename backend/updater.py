from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx


APP_VERSION = "1.8.0"
DEFAULT_REPO_URL = "https://github.com/Cares310/auditor-deportivo-pro"


def parse_version(version_str: str) -> Tuple[int, ...]:
    nums = [int(p) for p in re.findall(r"\d+", str(version_str or "0"))[:4]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def _extract_owner_repo(repo_url: str) -> Tuple[str, str]:
    url = (repo_url or DEFAULT_REPO_URL).strip().rstrip("/")
    m = re.search(r"github\.com/([^/]+)/([^/?#]+?)(?:\.git)?$", url, re.IGNORECASE)
    if not m:
        return "Cares310", "auditor-deportivo-pro"
    return m.group(1), m.group(2)


async def check_for_updates(repo_url: Optional[str] = None) -> Dict[str, Any]:
    """Consulta GitHub Releases latest (estilo Soni3Laws) para verificar actualizaciones."""
    url_base = (repo_url or DEFAULT_REPO_URL).strip() or DEFAULT_REPO_URL
    owner, repo = _extract_owner_repo(url_base)
    api_url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"AuditorDeportivoPro/{APP_VERSION}",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=headers) as client:
            resp = await client.get(api_url)
            if resp.status_code != 200:
                return {
                    "ok": False,
                    "current_version": APP_VERSION,
                    "latest_version": APP_VERSION,
                    "has_update": False,
                    "repo_url": url_base,
                    "release_url": f"{url_base.rstrip('/')}/releases/latest",
                    "download_url": None,
                    "asset_name": None,
                    "release_notes": "",
                    "error": f"No se pudo consultar Releases (HTTP {resp.status_code}).",
                }
            data = resp.json()
            tag = str(data.get("tag_name") or "").strip()
            latest_ver = tag.lstrip("vV") or APP_VERSION
            assets = data.get("assets") or []
            exe_asset = next(
                (a for a in assets if str(a.get("name") or "").lower().endswith(".exe")),
                assets[0] if assets else None,
            )
            has_update = parse_version(latest_ver) > parse_version(APP_VERSION)
            return {
                "ok": True,
                "current_version": APP_VERSION,
                "latest_version": latest_ver,
                "tag_name": tag or f"v{latest_ver}",
                "has_update": has_update,
                "repo_url": url_base,
                "release_url": data.get("html_url") or f"{url_base.rstrip('/')}/releases/latest",
                "download_url": exe_asset.get("browser_download_url") if exe_asset else None,
                "asset_name": exe_asset.get("name") if exe_asset else None,
                "asset_size_mb": round((exe_asset.get("size") or 0) / (1024 * 1024), 2) if exe_asset else None,
                "release_notes": str(data.get("body") or "").strip(),
            }
    except Exception as exc:
        return {
            "ok": False,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "has_update": False,
            "repo_url": url_base,
            "release_url": f"{url_base.rstrip('/')}/releases/latest",
            "download_url": None,
            "asset_name": None,
            "release_notes": "",
            "error": f"Error de conexión al buscar actualizaciones: {exc}",
        }


async def apply_update(download_url: str) -> Dict[str, Any]:
    """Descarga el nuevo .exe desde GitHub Releases y si está empaquetado lo reemplaza y reinicia."""
    if not download_url or not download_url.lower().startswith("http"):
        return {"ok": False, "message": "URL de descarga inválida."}

    is_frozen = bool(getattr(sys, "frozen", False))
    target_dir = (
        Path(sys.executable).resolve().parent
        if is_frozen
        else Path(__file__).resolve().parent.parent
    )
    exe_path = Path(sys.executable).resolve() if is_frozen else (target_dir / "AuditorDeportivoPro.exe")
    tmp_path = target_dir / "AuditorDeportivoPro.exe.new"

    try:
        async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
            async with client.stream("GET", download_url) as resp:
                resp.raise_for_status()
                with open(tmp_path, "wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 64):
                        f.write(chunk)
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return {"ok": False, "message": f"Fallo al descargar actualización: {exc}"}

    if not is_frozen:
        final_path = target_dir / "AuditorDeportivoPro.exe"
        tmp_path.replace(final_path)
        return {
            "ok": True,
            "restarting": False,
            "message": f"Ejecutable actualizado descargado en: {final_path}",
            "path": str(final_path),
        }

    # Modo portable .exe: swap seguro preservando datos_auditor\
    bat_path = target_dir / "_apply_update.bat"
    bat_content = f"""@echo off
timeout /t 2 /nobreak >nul
move /y "{tmp_path}" "{exe_path}" >nul
start "" "{exe_path}"
del "%~f0"
"""
    bat_path.write_text(bat_content, encoding="utf-8")
    subprocess.Popen(
        ["cmd", "/c", str(bat_path)],
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )

    # Terminar proceso actual tras responder al navegador
    def _exit_soon() -> None:
        import time

        time.sleep(0.9)
        os._exit(0)

    import threading

    threading.Thread(target=_exit_soon, daemon=True).start()
    return {
        "ok": True,
        "restarting": True,
        "message": "Actualización descargada. Reiniciando Auditor Deportivo Pro…",
    }
