from __future__ import annotations

import asyncio
import datetime as dt
import gc
import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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

    def profile_has_session(self) -> bool:
        cookie_candidates = [
            self.profile_dir / "Default" / "Network" / "Cookies",
            self.profile_dir / "Default" / "Cookies",
        ]
        return any(p.exists() and p.stat().st_size > 0 for p in cookie_candidates)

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
            "profile_has_session": self.profile_has_session(),
            "cdp_port": CDP_PORT,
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

    def trigger_auth_pause(self, reason: str, url: Optional[str] = None) -> None:
        self.state = "PAUSADO_AUTENTICACION"
        self.pause_reason = reason
        if url:
            self.last_url = url
        self.last_log = f"PAUSADO_AUTENTICACION: {reason}"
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

    async def is_alive(self) -> bool:
        return await self._is_cdp_alive()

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

    async def _cdp_call(
        self,
        ws,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout_s: float = 20.0,
    ) -> Dict[str, Any]:
        self._cmd_id += 1
        cid = self._cmd_id
        payload = {"id": cid, "method": method, "params": params or {}}
        await ws.send(json.dumps(payload))
        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=timeout_s)
            msg = json.loads(raw)
            if msg.get("id") == cid:
                return msg.get("result") or {}

    async def _detect_antibot(self, ws, url: str) -> Optional[str]:
        check = await self._cdp_call(
            ws,
            "Runtime.evaluate",
            {
                "expression": "document.body ? document.body.innerText.slice(0, 2200) : ''",
                "returnByValue": True,
            },
            timeout_s=10.0,
        )
        snippet = str(((check.get("result") or {}).get("value") or "")).lower()
        for sig in (
            "verify you are human",
            "just a moment",
            "cf-turnstile",
            "checking your browser",
            "captcha",
            "too many requests",
            "error 429",
        ):
            if sig in snippet:
                self.trigger_antibot_pause(f"Reto anti-bot / límite detectado ({sig})", url=url)
                return self.pause_reason
        return None

    async def _wait_4phase_once(
        self,
        ws,
        anchor_js: str,
        timeout_s: float,
        quiet_ms: int,
    ) -> Dict[str, Any]:
        """Ejecuta Fases 1 (sin spinners), 2 (ancla real) y 3 (quietud DOM/red continua)."""
        wait_ms = max(4000, int(timeout_s * 1000))
        q_ms = max(1000, min(2000, int(quiet_ms)))
        expr = f"""
        (async () => {{
          const deadline = Date.now() + {wait_ms};
          const quietTarget = {q_ms};

          const hasLoader = () => {{
            const els = document.querySelectorAll(
              '[role="progressbar"], [aria-busy="true"], [class*="spinner" i], [class*="skeleton" i], [class*="shimmer" i], [data-testid*="skeleton" i]'
            );
            for (const el of els) {{
              if (!el || !el.offsetParent) continue;
              const r = el.getBoundingClientRect();
              if (r.width >= 16 && r.height >= 12) return true;
            }}
            return false;
          }};

          const checkAnchor = () => {{
            try {{
              return Boolean((() => {{ {anchor_js} }})());
            }} catch (e) {{
              return false;
            }}
          }};

          // Fases 1 y 2: esperar fin de indicadores de carga + aparición de anclas reales
          let anchored = false;
          while (Date.now() < deadline) {{
            if (document.readyState !== 'loading' && !hasLoader() && checkAnchor()) {{
              anchored = true;
              break;
            }}
            await new Promise(r => setTimeout(r, 250));
          }}
          if (!anchored) {{
            return {{ ok: false, phase: 'ANCHOR_TIMEOUT', hasLoader: hasLoader(), anchorOk: checkAnchor() }};
          }}

          // Fase 3: quietud de red y ausencia de mutaciones DOM continuas (1–2s), tope seguro 4s
          const quietDeadline = Math.min(deadline + 3000, Date.now() + 4000);
          let lastActivity = Date.now();
          let lastResCount = (performance && performance.getEntriesByType)
            ? performance.getEntriesByType('resource').length
            : 0;
          let observer = null;
          try {{
            observer = new MutationObserver((muts) => {{
              const significant = muts.some(m => m.addedNodes.length > 0 || m.removedNodes.length > 0);
              if (significant) lastActivity = Date.now();
            }});
            if (document.body) {{
              observer.observe(document.body, {{ childList: true, subtree: true }});
            }}
          }} catch (e) {{}}

          while (Date.now() < quietDeadline) {{
            const resCount = (performance && performance.getEntriesByType)
              ? performance.getEntriesByType('resource').length
              : lastResCount;
            if (resCount !== lastResCount) {{
              lastResCount = resCount;
              lastActivity = Date.now();
            }}
            if ((Date.now() - lastActivity) >= quietTarget && !hasLoader()) {{
              break;
            }}
            await new Promise(r => setTimeout(r, 150));
          }}
          if (observer) observer.disconnect();
          return {{ ok: true, phase: 'QUIET_OK', waitedMs: Date.now() - (deadline - {wait_ms}) }};
        }})()
        """
        res = await self._cdp_call(
            ws,
            "Runtime.evaluate",
            {"expression": expr, "awaitPromise": True, "returnByValue": True},
            timeout_s=timeout_s + 10.0,
        )
        val = (res.get("result") or {}).get("value")
        return val if isinstance(val, dict) else {"ok": False, "phase": "EVAL_ERROR"}

    async def wait_and_eval_4phase(
        self,
        url: str,
        anchor_js: str,
        extract_js: str,
        timeout_s: float = 20.0,
        quiet_ms: int = 1300,
        navigate: bool = True,
        cushion_s: float = 4.0,
        extract_timeout_s: float = 120.0,
    ) -> Dict[str, Any]:
        """Navega en la única pestaña reciclada aplicando las 4 fases + colchón de 3-5s + 1 recarga controlada."""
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
                    self.state = "ERROR"
                    return {"ok": False, "error": "No se pudo obtener la pestaña única CDP."}
                async with websockets.connect(ws_url, max_size=16 * 1024 * 1024) as ws:
                    await self._cdp_call(ws, "Page.enable")
                    should_nav = navigate
                    if navigate:
                        cur_res = await self._cdp_call(
                            ws,
                            "Runtime.evaluate",
                            {"expression": "location.href", "returnByValue": True},
                            timeout_s=8.0,
                        )
                        cur_url = str(((cur_res.get("result") or {}).get("value") or ""))
                        if cur_url and cur_url.rstrip("/") == url.rstrip("/"):
                            should_nav = False
                    if should_nav:
                        await self._cdp_call(ws, "Page.navigate", {"url": url})
                        await asyncio.sleep(0.4)

                    # Verificar anti-bot antes de esperar anclas
                    ab = await self._detect_antibot(ws, url)
                    if ab:
                        return {"ok": False, "antibot": True, "error": ab}

                    # Fases 1–3 (intento inicial)
                    w_res = await self._wait_4phase_once(ws, anchor_js, timeout_s=timeout_s, quiet_ms=quiet_ms)
                    reloaded = False
                    if not w_res.get("ok"):
                        # Verificar si apareció anti-bot durante la espera
                        ab2 = await self._detect_antibot(ws, url)
                        if ab2:
                            return {"ok": False, "antibot": True, "error": ab2}
                        # Fase 4: 1 única recarga controlada
                        reloaded = True
                        self.last_log = f"Timeout de anclas en {url}; ejecutando recarga única controlada…"
                        await self._cdp_call(ws, "Page.reload", {"ignoreCache": True})
                        await asyncio.sleep(0.5)
                        ab3 = await self._detect_antibot(ws, url)
                        if ab3:
                            return {"ok": False, "antibot": True, "error": ab3}
                        w_res = await self._wait_4phase_once(ws, anchor_js, timeout_s=timeout_s, quiet_ms=quiet_ms)
                        if not w_res.get("ok"):
                            self.state = "IDLE"
                            self.last_log = f"TIMEOUT_CARGA tras recarga única en {url}"
                            return {
                                "ok": False,
                                "timeout": True,
                                "reloaded": True,
                                "error": f"TIMEOUT_CARGA: las anclas reales no aparecieron tras recarga controlada ({timeout_s:.0f}s).",
                            }

                    # Colchón extra de estabilidad (3–5 s) tras aparecer ancla antes de extraer DOM
                    if cushion_s > 0:
                        self.last_log = f"Ancla detectada; esperando colchón de estabilidad ({cushion_s:.0f}s)…"
                        await asyncio.sleep(cushion_s)

                    # Evaluar extracción una vez el DOM está listo, quieto y estabilizado
                    res = await self._cdp_call(
                        ws,
                        "Runtime.evaluate",
                        {
                            "expression": extract_js,
                            "awaitPromise": True,
                            "returnByValue": True,
                        },
                        timeout_s=extract_timeout_s,
                    )
                    if res.get("exceptionDetails"):
                        exc_desc = (
                            (res["exceptionDetails"].get("exception") or {}).get("description")
                            or res["exceptionDetails"].get("text")
                            or "Error evaluando JS en pestaña CDP"
                        )
                        self.state = "IDLE"
                        self.last_log = f"Error JS CDP: {str(exc_desc)[:180]}"
                        return {"ok": False, "error": str(exc_desc)}

                    val = (res.get("result") or {}).get("value")
                    self.processed_count += 1
                    self.last_ram_mb = self._measure_ram_mb()

                    if self.processed_count % 5 == 0:
                        gc.collect()
                        if self.last_ram_mb > RAM_THRESHOLD_MB:
                            await self._cdp_call(ws, "Page.navigate", {"url": "about:blank"})
                            self.last_log = f"Purga de RAM ejecutada ({self.last_ram_mb:.0f} MB)."

                    self.state = "IDLE"
                    return {"ok": True, "value": val, "reloaded": reloaded, "wait_info": w_res}
            except Exception as exc:
                self.state = "ERROR"
                self.last_log = f"Error CDP: {exc}"
                return {"ok": False, "error": str(exc)}

    async def run_tab_script(
        self,
        url: str,
        script_fn_body: str,
        wait_s: float = 2.5,
        timeout_s: float = 35.0,
        navigate: bool = True,
    ) -> Dict[str, Any]:
        """Wrapper compatible que aplica espera mínima de DOM listo + quietud vía wait_and_eval_4phase."""
        anchor = "return Boolean(document.body && document.body.innerText && document.body.innerText.trim().length > 20);"
        return await self.wait_and_eval_4phase(
            url=url,
            anchor_js=anchor,
            extract_js=script_fn_body,
            timeout_s=min(25.0, max(15.0, timeout_s - 10.0)),
            quiet_ms=1100,
            navigate=navigate,
        )

    async def navigate_and_eval(self, url: str, js_expr: str, wait_s: float = 2.0) -> Dict[str, Any]:
        """Navega en la única pestaña reciclada, verifica anti-bot y evalúa JS en el DOM."""
        return await self.run_tab_script(url, js_expr, wait_s=wait_s, timeout_s=25.0, navigate=True)

    async def check_sessions(self, triunfobet_url: str = "https://triunfobet.com/altenar#/sport/66") -> Dict[str, Any]:
        """Inspecciona perfil persistente y verifica sesión SofaScore PRO directo en el DOM (evita HTTP 404)."""
        alive = await self._is_cdp_alive()
        has_data = self.profile_has_session()
        active_tabs: List[str] = []
        sofascore_logged_in: Optional[bool] = None
        sofascore_pro_verified: bool = False
        sofascore_user: Optional[str] = None
        if alive:
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    r = await client.get(f"{CDP_HTTP}/json/list")
                    tabs = [t for t in r.json() if t.get("type") == "page"]
                    active_tabs = [str(t.get("url") or "") for t in tabs]
                    sofa_tab = next((t for t in tabs if "sofascore.com" in str(t.get("url") or "")), None)
                    if sofa_tab and WEBSOCKETS_AVAILABLE and sofa_tab.get("webSocketDebuggerUrl"):
                        async with websockets.connect(sofa_tab["webSocketDebuggerUrl"], max_size=4 * 1024 * 1024) as ws:
                            eval_res = await self._cdp_call(
                                ws,
                                "Runtime.evaluate",
                                {
                                    "expression": """
                                    (() => {
                                      const hdr = document.querySelector('header');
                                      const signInBtn = hdr ? Array.from(hdr.querySelectorAll('button, a')).find(e =>
                                        /^(sign in|iniciar sesi[oó]n|log in)$/i.test((e.innerText || e.getAttribute('aria-label') || '').trim())
                                      ) : null;
                                      const avatarImg = hdr ? Array.from(hdr.querySelectorAll('img')).find(i => {
                                        const alt = String(i.alt || '').toLowerCase();
                                        const src = String(i.src || '').toLowerCase();
                                        return alt.includes('user image') || alt.includes('avatar') || src.includes('avatar.sofascore.com');
                                      }) : null;
                                      const bodyLow = (document.body ? document.body.innerText : '').toLowerCase();
                                      const proSignal = (
                                        bodyLow.includes('sofascore pro') ||
                                        bodyLow.includes('ai match forecast') ||
                                        bodyLow.includes('full-time win probability') ||
                                        bodyLow.includes('previsión del partido de la ia') ||
                                        bodyLow.includes('prevision del partido de la ia') ||
                                        bodyLow.includes('ai insights')
                                      );
                                      const logged = Boolean(avatarImg) || (proSignal && !signInBtn);
                                      return {
                                        logged,
                                        hasAvatar: Boolean(avatarImg),
                                        hasSignIn: Boolean(signInBtn),
                                        proSignal,
                                      };
                                    })()
                                    """,
                                    "returnByValue": True,
                                },
                                timeout_s=10.0,
                            )
                            val = (eval_res.get("result") or {}).get("value")
                            if isinstance(val, dict):
                                if val.get("logged"):
                                    sofascore_logged_in = True
                                    sofascore_pro_verified = bool(val.get("proSignal") or (val.get("hasAvatar") and has_data))
                                    sofascore_user = "Sesión PRO activa" if sofascore_pro_verified else "Sesión activa"
                                elif val.get("hasSignIn"):
                                    sofascore_logged_in = False
                                    sofascore_user = None
            except Exception:
                pass
        return {
            "cdp_alive": alive,
            "profile_has_data": has_data,
            "sofascore_logged_in": sofascore_logged_in,
            "sofascore_pro_verified": sofascore_pro_verified,
            "sofascore_user": sofascore_user,
            "triunfobet_url": triunfobet_url,
            "active_tabs": active_tabs,
            "profile_dir": str(self.profile_dir),
        }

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
        target_urls = urls or ["https://www.sofascore.com/", "https://triunfobet.com/altenar#/sport/66"]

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
