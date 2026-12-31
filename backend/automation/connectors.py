from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from automation.browser_worker import browser_worker
from database import get_match_raw_input, save_audit_pass
from models import MatchInput


DEFAULT_LEAGUES = ["ENG-PL", "ENG-CH", "ITA-SA", "FRA-L1", "POR-L1", "ESP-L1"]


async def fetch_agenda(date_str: str, leagues: Optional[List[str]] = None, use_browser: bool = False) -> Dict[str, Any]:
    """Consulta la agenda oficial de SofaScore para una fecha (con fallback local si no hay Playwright)."""
    active_leagues = leagues or DEFAULT_LEAGUES
    if use_browser:
        url = f"https://www.sofascore.com/football/{date_str}"
        html = await browser_worker.navigate_and_check(url)
        if browser_worker.state == "PAUSADO_ANTIBOT":
            return {
                "status": "PAUSADO_ANTIBOT",
                "message": browser_worker.pause_reason,
                "fetched": 0,
            }
        if html is None:
            return {
                "status": "SIN_CONECTOR",
                "message": browser_worker.last_log,
                "fetched": 0,
            }
        return {
            "status": "OK_BROWSER",
            "message": f"Página SofaScore ({date_str}) cargada en Chromium aislado. Filtra por {len(active_leagues)} ligas.",
            "fetched": 0,
        }

    # Modo seguro / offline: si no hay eventos para esa fecha, retorna mensaje oficial del PDF 2 §3.3
    return {
        "status": "OK_LOCAL",
        "message": (
            "Modo local activo (sin navegador lanzado). Usa '+ Nueva Auditoría' para cargar capturas/JSON "
            "o activa 'Usar Chromium aislado' si Playwright está instalado."
        ),
        "leagues": active_leagues,
        "date": date_str,
    }


async def run_serial_reaudit(match_id: str, reason_tag: str = "Re-auditoría") -> Optional[Dict[str, Any]]:
    """Encola y re-audita un partido, enriqueciendo primero desde ESPN /summary si aplica."""
    if match_id.startswith("espn-"):
        try:
            from live_data import refresh_single_espn_match

            await refresh_single_espn_match(match_id)
        except Exception:
            pass
    raw = get_match_raw_input(match_id)
    if not raw:
        return None
    if raw.estado_partido == "EN VIVO":
        return None
    short_months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    now = dt.datetime.now()
    date_tag = f"{now.day} {short_months[now.month - 1]}, {now.strftime('%H:%M')}"
    return save_audit_pass(
        raw,
        match_id=match_id,
        pass_label=f"{reason_tag} · {date_tag}",
    )
