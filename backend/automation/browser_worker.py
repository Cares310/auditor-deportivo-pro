from __future__ import annotations

import asyncio
import datetime as dt
import gc
import random
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

try:
    from playwright.async_api import async_playwright  # type: ignore
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


from paths import get_data_dir

USER_DATA_DIR = get_data_dir() / "chromium_profile"
RAM_THRESHOLD_MB = 400.0


class SerialBrowserWorker:
    """Gestor serial de Chromium aislado (N=1, 1 pestaña reciclada, purga RAM >400MB, jitter, PAUSADO_ANTIBOT)."""

    def __init__(self) -> None:
        self.state: str = "IDLE"  # IDLE | RUNNING | PAUSADO_ANTIBOT | ERROR
        self.pause_reason: Optional[str] = None
        self.processed_count: int = 0
        self.last_ram_mb: float = 0.0
        self.last_log: str = "En reposo (arranque en frío sin navegador activo)."
        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._playwright = None
        self._context = None
        self._page = None
        self._lock = asyncio.Lock()

    def status(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "pause_reason": self.pause_reason,
            "processed_count": self.processed_count,
            "last_ram_mb": round(self.last_ram_mb, 1),
            "playwright_installed": PLAYWRIGHT_AVAILABLE,
            "user_data_dir": str(USER_DATA_DIR),
            "last_log": self.last_log,
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        }

    def trigger_antibot_pause(self, reason: str) -> None:
        self.state = "PAUSADO_ANTIBOT"
        self.pause_reason = reason
        self.last_log = f"PAUSADO_ANTIBOT: {reason}. Resuelve el reto en Chromium y pulsa Reanudar."
        self._resume_event.clear()

    def resume(self) -> Dict[str, Any]:
        self.state = "IDLE"
        self.pause_reason = None
        self.last_log = "Reanudado manualmente por el usuario."
        self._resume_event.set()
        return self.status()

    def _measure_ram_mb(self) -> float:
        if psutil is None:
            return 0.0
        try:
            proc = psutil.Process()
            rss = proc.memory_info().rss
            for child in proc.children(recursive=True):
                try:
                    rss += child.memory_info().rss
                except Exception:
                    pass
            return rss / (1024 * 1024)
        except Exception:
            return 0.0

    async def ensure_browser(self) -> bool:
        if not PLAYWRIGHT_AVAILABLE:
            self.last_log = "Playwright no está instalado. Usa modo Capturas/Manual o ejecuta: pip install playwright && playwright install chromium"
            return False
        if self._page is not None:
            return True
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(USER_DATA_DIR),
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._page = self._context.pages[0] if self._context.pages else await self._context.new_page()
        self.last_log = "Instancia aislada de Chromium iniciada con perfil persistente."
        return True

    async def maybe_purge_memory(self) -> None:
        self.processed_count += 1
        if self.processed_count % 5 == 0:
            gc.collect()
            self.last_ram_mb = self._measure_ram_mb()
            if self._page is not None and self.last_ram_mb > RAM_THRESHOLD_MB:
                await self._page.goto("about:blank", wait_until="domcontentloaded")
                self.last_log = (
                    f"Purga de RAM ejecutada ({self.last_ram_mb:.0f} MB > {RAM_THRESHOLD_MB:.0f} MB). Lienzo reiniciado."
                )

    async def apply_rate_pacing(self, total_events: int) -> None:
        """Jitter aleatorio 2.8–6.2s y descanso de bloque 45–75s cada 8 partidos si >20 eventos."""
        jitter = random.uniform(2.8, 6.2)
        await asyncio.sleep(jitter)
        if total_events > 20 and self.processed_count > 0 and self.processed_count % 8 == 0:
            rest = random.uniform(45.0, 75.0)
            self.last_log = f"Descanso de bloque ({rest:.0f}s) tras 8 eventos en jornada extensa."
            await asyncio.sleep(rest)

    async def navigate_and_check(self, url: str) -> Optional[str]:
        """Navegación serial única con detección de HTTP 429, latencia >15s y CAPTCHA."""
        async with self._lock:
            await self._resume_event.wait()
            ok = await self.ensure_browser()
            if not ok or self._page is None:
                return None
            self.state = "RUNNING"
            started = dt.datetime.now()
            try:
                response = await self._page.goto(url, wait_until="domcontentloaded", timeout=20000)
                elapsed = (dt.datetime.now() - started).total_seconds()
                if response and response.status == 429:
                    self.trigger_antibot_pause(f"HTTP 429 Too Many Requests en {url}")
                    return None
                if elapsed > 15.0:
                    self.trigger_antibot_pause(f"Latencia excesiva ({elapsed:.1f}s) en {url}")
                    return None
                content = await self._page.content()
                low = content.lower()
                if any(sig in low for sig in ("cf-turnstile", "hcaptcha", "recaptcha", "verify you are human")):
                    self.trigger_antibot_pause(f"Reto CAPTCHA detectado en {url}")
                    return None
                await self.maybe_purge_memory()
                self.state = "IDLE"
                return content
            except Exception as exc:
                self.last_log = f"Error de navegación serial: {exc}"
                self.state = "ERROR"
                return None

    async def open_manual_window(self, url: str = "https://www.sofascore.com/") -> Dict[str, Any]:
        """Abre la ventana visible de Chromium aislado para resolver CAPTCHAs o iniciar sesión."""
        ok = await self.ensure_browser()
        if not ok or self._page is None:
            return {"ok": False, "message": self.last_log}
        try:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=20000)
            self.last_log = f"Navegador aislado abierto manualmente en {url}"
            return {"ok": True, "message": self.last_log}
        except Exception as exc:
            self.last_log = f"Error abriendo navegador aislado: {exc}"
            return {"ok": False, "message": self.last_log}

    async def close(self) -> None:
        if self._context is not None:
            await self._context.close()
        if self._playwright is not None:
            await self._playwright.stop()
        self._page = None
        self._context = None
        self._playwright = None
        self.state = "IDLE"


browser_worker = SerialBrowserWorker()
