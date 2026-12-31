from __future__ import annotations

import asyncio
import datetime as dt
import gc
import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

try:
    import websockets  # type: ignore
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False

from paths import get_data_dir


CDP_PORT = 9222
CDP_HTTP = f"http://127.0.0.1:{CDP_PORT}"
RAM_THRESHOLD_MB = 400.0


def find_chromium_binary() -> Optional[str]:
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


class IsolatedCDPBrowser:
    """Navegador interno aislado basado en Edge/Chrome del sistema + CDP WebSocket (1 pestaña reciclada, cero intrusión)."""

    def __init__(self) -> None:
        self.state: str = "IDLE"  # IDLE | RUNNING | PAUSADO_ANTIBOT | ERROR
        self.pause_reason: Optional[str] = None
        self.last_url: Optional[str] = None
        self.processed_count: int = 0
        self.last_ram_mb: float = 0.0
        self.last_log: str = "En reposo (arranque en frío sin navegador activo)."
        self._proc: Optional[subprocess.Popen] = None
        self._cmd_id: int = 0
        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._lock = asyncio.Lock()

    @property
    def profile_dir(self) -> Path:
        d = get_data_dir() / "chromium_profile"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def status(self) -> Dict[str, Any]:
        binary = find_chromium_binary()
        return {
            "state": self.state,
            "pause_reason": self.pause_reason,
            "last_url": self.last_url,
            "processed_count": self.processed_count,
            "last_ram_mb": round(self.last_ram_mb, 1),
            "chromium_found": bool(binary),
            "playwright_installed": bool(binary and WEBSOCKETS_AVAILABLE),
            "engine": "CDP Aislado (Edge/Chrome)" if binary else "No encontrado",
            "user_data_dir": str(self.profile_dir),
            "last_log": self.last_log,
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        }

    def trigger_antibot_pause(self, reason: str, url: Optional[str] = None) -> None:
        self.state = "PAUSADO_ANTIBOT"
        self.pause_reason = reason
        if url:
            self.last_url = url
        self.last_log = f"PAUSADO_ANTIBOT: {reason}. Resuelve el reto manualmente en la ventana aislada."
        self._resume_event.clear()

    def resume(self) -> Dict[str, Any]:
        self.state = "IDLE"
        self.pause_reason = None
        self.last_log = "Reanudado manualmente por el usuario."
        self._resume_event.set()
        return self.status()

    def _measure_ram_mb(self) -> float:
        if psutil is None or not self._proc:
            return 0.0
        try:
            proc = psutil.Process(self._proc.pid)
            rss = proc.memory_info().rss
            for child in proc.children(recursive=True):
                try:
                    rss += child.memory_info().rss
                except Exception:
                    pass
            return rss / (1024 * 1024)
        except Exception:
            return 0.0

    async def _is_cdp_alive(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                r = await client.get(f"{CDP_HTTP}/json/version")
                return r.status_code == 200
        except Exception:
            return False

    async def ensure_running(self, visible: bool = False) -> Tuple[bool, str]:
        if await self._is_cdp_alive():
            return True, "Instancia aislada ya activa."
        binary = find_chromium_binary()
        if not binary:
            msg = "No se encontró Microsoft Edge ni Google Chrome en Windows."
            self.last_log = msg
            return False, msg

        args = [
            binary,
            f"--user-data-dir={self.profile_dir}",
            f"--remote-debugging-port={CDP_PORT}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-blink-features=AutomationControlled",
        ]
        if not visible:
            args.append("--window-position=-32000,-32000")
            args.append("--window-size=1280,820")
        else:
            args.append("--window-size=1280,860")

        args.append("about:blank")
        self._proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            await asyncio.sleep(0.3)
            if await self._is_cdp_alive():
                self.last_log = f"Chromium aislado listo (perfil: {self.profile_dir.name})."
                return True, self.last_log
        msg = "No se pudo conectar al puerto CDP de la ventana aislada."
        self.last_log = msg
        return False, msg

    async def _get_single_tab_ws(self) -> Optional[str]:
        """Obtiene (o reutiliza) la única pestaña activa de trabajo."""
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{CDP_HTTP}/json/list")
            tabs = [t for t in r.json() if t.get("type") == "page"]
            if tabs:
                return tabs[0].get("webSocketDebuggerUrl")
            new_tab = await client.put(f"{CDP_HTTP}/json/new?about:blank")
            return new_tab.json().get("webSocketDebuggerUrl")

    async def _cdp_call(self, ws, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self._cmd_id += 1
        cid = self._cmd_id
        payload = {"id": cid, "method": method, "params": params or {}}
        await ws.send(json.dumps(payload))
        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=20.0)
            msg = json.loads(raw)
            if msg.get("id") == cid:
                return msg.get("result") or {}

    async def navigate_and_eval(self, url: str, js_expr: str, wait_s: float = 2.0) -> Dict[str, Any]:
        """Navega en la única pestaña reciclada, verifica anti-bot y evalúa JS en el DOM."""
        if not WEBSOCKETS_AVAILABLE:
            return {"ok": False, "error": "Módulo websockets no disponible."}
        async with self._lock:
            await self._resume_event.wait()
            ok, msg = await self.ensure_running(visible=False)
            if not ok:
                return {"ok": False, "error": msg}

            self.state = "RUNNING"
            self.last_url = url
            try:
                ws_url = await self._get_single_tab_ws()
                if not ws_url:
                    return {"ok": False, "error": "No se pudo obtener la pestaña única CDP."}
                async with websockets.connect(ws_url, max_size=16 * 1024 * 1024) as ws:
                    await self._cdp_call(ws, "Page.enable")
                    await self._cdp_call(ws, "Page.navigate", {"url": url})
                    await asyncio.sleep(wait_s)

                    # Detectar CAPTCHA / Cloudflare
                    check = await self._cdp_call(
                        ws,
                        "Runtime.evaluate",
                        {
                            "expression": "document.body ? document.body.innerText.slice(0, 1500) : ''",
                            "returnByValue": True,
                        },
                    )
                    snippet = str(((check.get("result") or {}).get("value") or "")).lower()
                    if any(sig in snippet for sig in ("verify you are human", "just a moment", "cf-turnstile", "captcha")):
                        self.trigger_antibot_pause("Desafío Cloudflare/CAPTCHA detectado", url=url)
                        return {"ok": False, "antibot": True, "error": self.pause_reason}

                    res = await self._cdp_call(
                        ws,
                        "Runtime.evaluate",
                        {"expression": js_expr, "awaitPromise": True, "returnByValue": True},
                    )
                    val = (res.get("result") or {}).get("value")
                    self.processed_count += 1
                    self.last_ram_mb = self._measure_ram_mb()

                    # Purga de memoria cada 5 partidos
                    if self.processed_count % 5 == 0:
                        gc.collect()
                        if self.last_ram_mb > RAM_THRESHOLD_MB:
                            await self._cdp_call(ws, "Page.navigate", {"url": "about:blank"})
                            self.last_log = f"Purga de RAM ejecutada ({self.last_ram_mb:.0f} MB)."

                    self.state = "IDLE"
                    return {"ok": True, "value": val}
            except Exception as exc:
                self.state = "ERROR"
                self.last_log = f"Error CDP: {exc}"
                return {"ok": False, "error": str(exc)}

    async def apply_jitter(self, min_s: float = 2.8, max_s: float = 6.2, total_events: int = 1) -> None:
        delay = random.uniform(min_s, max_s)
        self.last_log = f"Esperando jitter de seguridad ({delay:.1f}s)…"
        await asyncio.sleep(delay)
        if total_events > 20 and self.processed_count > 0 and self.processed_count % 8 == 0:
            rest = random.uniform(45.0, 75.0)
            self.last_log = f"Descanso de lote de seguridad ({rest:.0f}s)…"
            await asyncio.sleep(rest)

    async def open_visible_session(self, urls: Optional[List[str]] = None) -> Dict[str, Any]:
        """Abre la ventana aislada de Edge/Chrome visible para login manual en SofaScore Pro y TriunfoBet."""
        binary = find_chromium_binary()
        if not binary:
            return {"ok": False, "message": "No se encontró Microsoft Edge ni Google Chrome en Windows."}
        target_urls = urls or ["https://www.sofascore.com/", "https://www.triunfobet.com/"]

        if await self._is_cdp_alive():
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    for u in target_urls:
                        await client.put(f"{CDP_HTTP}/json/new?{u}")
                self.last_log = "Ventana aislada enfocada con SofaScore y TriunfoBet."
                return {"ok": True, "message": self.last_log}
            except Exception:
                pass

        args = [
            binary,
            f"--user-data-dir={self.profile_dir}",
            f"--remote-debugging-port={CDP_PORT}",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1320,880",
            *target_urls,
        ]
        self._proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.last_log = "Ventana de navegador aislada abierta. Inicia sesión en SofaScore Pro y TriunfoBet; tu sesión quedará guardada."
        return {"ok": True, "message": self.last_log}


cdp_browser = IsolatedCDPBrowser()
