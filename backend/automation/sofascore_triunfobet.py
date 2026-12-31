from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from automation.cdp_browser import cdp_browser
from database import get_match_raw_input, save_audit_pass
from models import MatchInput


SOFA_LEAGUE_MAP: Dict[str, Dict[str, str]] = {
    "premier league": {"tag": "ENG-PL", "name": "Premier League"},
    "championship": {"tag": "ENG-CH", "name": "Championship"},
    "fa cup": {"tag": "ENG-FA", "name": "FA Cup"},
    "ligue 1": {"tag": "FRA-L1", "name": "Ligue 1"},
    "serie a": {"tag": "ITA-SA", "name": "Serie A"},
    "laliga": {"tag": "ESP-L1", "name": "LaLiga"},
    "la liga": {"tag": "ESP-L1", "name": "LaLiga"},
    "liga portugal": {"tag": "POR-L1", "name": "Liga Portugal Betclic"},
    "liga mx": {"tag": "MEX-LMX", "name": "Liga MX"},
    "bundesliga": {"tag": "GER-BL", "name": "Bundesliga"},
}


async def fetch_sofascore_calendar_cdp(
    date_str: str, active_leagues: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Consulta la cartelera oficial dentro del navegador aislado autenticado en SofaScore."""
    allowed_tags = set(active_leagues or [])
    js = f"""
    (async () => {{
      const resp = await fetch('https://www.sofascore.com/api/v1/sport/football/scheduled-events/{date_str}', {{ credentials: 'include' }});
      if (!resp.ok) return {{ error: 'HTTP ' + resp.status }};
      const data = await resp.json();
      return (data.events || []).map(ev => ({{
        id: ev.id,
        slug: ev.slug,
        startTimestamp: ev.startTimestamp,
        status: ev.status ? ev.status.type : 'notstarted',
        tournament: ev.tournament ? ev.tournament.name : '',
        country: (ev.tournament && ev.tournament.category) ? ev.tournament.category.name : '',
        home: ev.homeTeam ? ev.homeTeam.name : '',
        homeId: ev.homeTeam ? ev.homeTeam.id : null,
        away: ev.awayTeam ? ev.awayTeam.name : '',
        awayId: ev.awayTeam ? ev.awayTeam.id : null,
        homeScore: ev.homeScore && ev.homeScore.current != null ? ev.homeScore.current : null,
        awayScore: ev.awayScore && ev.awayScore.current != null ? ev.awayScore.current : null,
      }}));
    }})()
    """
    res = await cdp_browser.navigate_and_eval(f"https://www.sofascore.com/football/{date_str}", js, wait_s=2.5)
    if not res.get("ok"):
        return {
            "status": "PAUSADO_ANTIBOT" if res.get("antibot") else "CDP_FALLBACK",
            "fetched": 0,
            "message": res.get("error") or "No se pudo consultar SofaScore en la ventana aislada.",
        }

    events = res.get("value")
    if isinstance(events, dict) and events.get("error"):
        return {
            "status": "CDP_FALLBACK",
            "fetched": 0,
            "message": f"SofaScore devolvió {events['error']}. Abre la ventana aislada en Configuración e inicia sesión.",
        }
    if not isinstance(events, list):
        return {"status": "CDP_FALLBACK", "fetched": 0, "message": "Respuesta inesperada de SofaScore."}

    fetched = 0
    for ev in events:
        t_low = str(ev.get("tournament") or "").lower()
        mapped = next((v for k, v in SOFA_LEAGUE_MAP.items() if k in t_low), None)
        if not mapped:
            continue
        if allowed_tags and mapped["tag"] not in allowed_tags:
            continue

        mid = f"sofa-{ev['id']}"
        ts = ev.get("startTimestamp")
        if ts:
            fecha_hora = dt.datetime.fromtimestamp(int(ts)).isoformat(timespec="seconds")
        else:
            fecha_hora = f"{date_str}T12:00:00"

        st_raw = str(ev.get("status") or "").lower()
        estado = "EN VIVO" if st_raw == "inprogress" else ("FINALIZADO" if st_raw == "finished" else "PENDIENTE")
        score = (
            f"{ev['homeScore']}-{ev['awayScore']}"
            if ev.get("homeScore") is not None and ev.get("awayScore") is not None
            else None
        )
        home_id = ev.get("homeId")
        away_id = ev.get("awayId")
        logo_l = f"https://img.sofascore.com/api/v1/team/{home_id}/image" if home_id else None
        logo_v = f"https://img.sofascore.com/api/v1/team/{away_id}/image" if away_id else None

        existing = get_match_raw_input(mid)
        if existing:
            existing.estado_partido = estado  # type: ignore[assignment]
            existing.marcador_final = score or existing.marcador_final
            existing.logo_local = existing.logo_local or logo_l
            existing.logo_visita = existing.logo_visita or logo_v
            save_audit_pass(existing, match_id=mid, pass_label="Sync SofaScore CDP")
        else:
            mi = MatchInput(
                match_id=mid,
                partido=f"{ev['home']} vs. {ev['away']}",
                equipo_local=ev["home"],
                equipo_visita=ev["away"],
                logo_local=logo_l,
                logo_visita=logo_v,
                liga=mapped["name"],
                league_tag=mapped["tag"],
                fecha_hora=fecha_hora,
                estado_partido=estado,  # type: ignore[arg-type]
                marcador_final=score,
                sofascore_ia={
                    "prob_1x2": {"1": 0.34, "X": 0.33, "2": 0.33},
                    "resumen_ia": "Importado desde tu sesión aislada de SofaScore. Pulsa Re-auditar o carga cuotas TriunfoBet.",
                },
                stats={"global_stats": {"gf_local": 1.35, "gc_local": 1.25, "gf_visita": 1.25, "gc_visita": 1.35}},
                triunfobet={"fuente": "Sin cuota (Ingresar TriunfoBet)"},
            )
            save_audit_pass(mi, match_id=mid, pass_label="Cartelera SofaScore")
        fetched += 1

    return {
        "status": "OK_CDP",
        "fetched": fetched,
        "message": f"Sincronizados {fetched} partido(s) desde tu sesión aislada de SofaScore.",
    }
