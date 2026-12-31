from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    ROOT = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS"))
    sys.path.insert(0, str(BUNDLE_DIR))
else:
    ROOT = Path(__file__).resolve().parent
    BACKEND_DIR = ROOT / "backend"
    sys.path.insert(0, str(BACKEND_DIR))

HOST = "127.0.0.1"


def find_free_port(start: int = 8000, end: int = 8020) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
                return port
            except OSError:
                continue
    return start


def find_app_browser() -> str | None:
    """Busca Microsoft Edge o Google Chrome en Windows para abrir en modo ventana de escritorio (--app)."""
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return str(path)
    return None


def wait_for_server(url: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def open_desktop_window(url: str) -> None:
    if os.getenv("AUDITOR_NO_BROWSER") == "1" or "--no-browser" in sys.argv:
        return
    if not wait_for_server(url):
        print(f"[AVISO] No se pudo verificar {url} dentro del tiempo limite.")
        return
    browser = find_app_browser()
    if browser:
        subprocess.Popen([browser, f"--app={url}", "--window-size=1440,920"])
    else:
        webbrowser.open(url)


def main() -> None:
    import uvicorn
    from main import app  # import directo compatible con PyInstaller

    port = int(os.getenv("AUDITOR_PORT", str(find_free_port(8000, 8020))))
    url = f"http://{HOST}:{port}"

    print("=" * 60)
    print("  Auditor Deportivo Pro — SofaScore IA + TriunfoBet")
    print("=" * 60)
    print(f"  URL local : {url}")
    print(f"  Datos     : {ROOT / ('datos_auditor' if FROZEN else 'backend/data')}")
    print("  Cierra esta ventana para detener la aplicacion.")
    print("=" * 60)

    threading.Thread(target=open_desktop_window, args=(url,), daemon=True).start()
    uvicorn.run(app, host=HOST, port=port, reload=False, log_level="warning")


if __name__ == "__main__":
    main()
