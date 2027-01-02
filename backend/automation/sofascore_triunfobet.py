from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from automation.cdp_browser import cdp_browser
from database import (
    get_match_raw_input,
    list_matches_by_date,
    mark_match_reaudit,
    save_audit_pass,
    update_settlement_stats,
)
from matcher import match_pair, normalize_name
from math_engine import sanitizar_racha
from models import (
    ArbitroInfo,
    BajaClave,
    BttsIA,
    EquipoTabla,
    EstimadosIA,
    H2HEntry,
    LineupSnapshot,
    MatchInput,
    RachaResumen,
    SeasonStatRow,
)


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

CATEGORY_BY_LEAGUE_TAG: Dict[str, int] = {
    "ENG-PL": 1,
    "ENG-CH": 1,
    "ENG-FA": 1,
    "FRA-L1": 7,
    "ITA-SA": 31,
    "ESP-L1": 32,
    "POR-L1": 44,
    "MEX-LMX": 12,
    "GER-BL": 30,
}

DEFAULT_TRIUNFOBET_URL = "https://www.sofascore.com/"


def validar_fecha_h2h(
    fecha_str: Optional[str] = None,
    timestamp: Optional[int] = None,
) -> Optional[str]:
    """Valida fecha H2H estricta YYYY-MM-DD (2000–2099, mes 01–12, día 01–31). Rechaza mes 00."""
    if fecha_str:
        m = re.fullmatch(r"\s*(\d{4})-(\d{2})-(\d{2})\s*", str(fecha_str))
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 2000 <= y <= 2099 and 1 <= mo <= 12 and 1 <= d <= 31:
                try:
                    return dt.date(y, mo, d).isoformat()
                except ValueError:
                    pass
    if timestamp is not None:
        try:
            d_obj = dt.datetime.fromtimestamp(int(timestamp)).date()
            if 2000 <= d_obj.year <= 2099:
                return d_obj.isoformat()
        except (TypeError, ValueError, OSError):
            pass
    return None


def parse_referee_season_stats(
    dom_text: str,
    ref_api: Optional[Dict[str, Any]] = None,
    ref_season_api: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Lee solo la muestra de la temporada actual (nunca acumulados históricos como 471 o 76) o 'N/D'."""
    name = str((ref_api or {}).get("name") or "").strip()
    out: Dict[str, Any] = {
        "nombre": name if name else "N/D",
        "partidos_temporada": 0,
        "amarillas_promedio": 0.0,
        "rojas_promedio": 0.0,
        "penales_promedio": 0.0,
        "fuente": "nd",
    }
    # Si no hay árbitro oficial en el evento, devolver "N/D" sin inventar ni cruzar datos
    if not name:
        return out

    # 1) Estadística oficial de la competición/temporada actual vía API (descarta totales históricos > 45 partidos)
    if isinstance(ref_season_api, dict):
        st = ref_season_api.get("statistics") if isinstance(ref_season_api.get("statistics"), dict) else ref_season_api
        games = int(st.get("games") or st.get("matches") or 0)
        if 0 < games <= 45:
            yc = float(st.get("yellowCards") or 0.0)
            rc = float(st.get("redCards") or 0.0)
            pen = float(st.get("penalties") or 0.0)
            out["partidos_temporada"] = games
            out["amarillas_promedio"] = round(yc / games, 2)
            out["rojas_promedio"] = round(rc / games, 2)
            out["penales_promedio"] = round(pen / games, 2)
            out["fuente"] = "season_api"
            return out

    # 2) Bloque DOM / AI Insights de temporada actual (descartando "Total Trayectoria" / "Career")
    if dom_text:
        m_sec = re.search(
            r"(?:torneo actual|current\s*season|temporada actual|currentseasonstats|esta temporada|this season)([\s\S]{0,420})",
            dom_text,
            flags=re.IGNORECASE,
        )
        if m_sec:
            seg = re.split(
                r"(?:total trayectoria|career|all competitions|hist[óo]rico)",
                m_sec.group(1),
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            m_y = (
                re.search(r"(\d+(?:[.,]\d+)?)\s*(?:tarjetas?\s*)?(?:amarill[ao]s?|yellow(?:\s*cards?)?)", seg, flags=re.IGNORECASE)
                or re.search(r"(?:amarill[ao]s?|yellow(?:\s*cards?)?)[^\d]{0,15}(\d+(?:[.,]\d+)?)", seg, flags=re.IGNORECASE)
            )
            m_r = (
                re.search(r"(\d+(?:[.,]\d+)?)\s*(?:tarjetas?\s*)?(?:rojas?|red(?:\s*cards?)?)", seg, flags=re.IGNORECASE)
                or re.search(r"(?:rojas?|red(?:\s*cards?)?)[^\d]{0,15}(\d+(?:[.,]\d+)?)", seg, flags=re.IGNORECASE)
            )
            m_p = (
                re.search(r"(\d+(?:[.,]\d+)?)\s*(?:penal(?:es)?|penalt(?:y|ies))", seg, flags=re.IGNORECASE)
                or re.search(r"(?:penal(?:es)?|penalt(?:y|ies))[^\d]{0,15}(\d+(?:[.,]\d+)?)", seg, flags=re.IGNORECASE)
            )
            m_g = re.search(r"(\d+)\s*(?:partidos|matches|games)", seg, flags=re.IGNORECASE)
            games_dom = int(m_g.group(1)) if m_g else 0
            if (m_y or m_p) and games_dom <= 45:
                if m_y:
                    out["amarillas_promedio"] = round(float(m_y.group(1).replace(",", ".")), 2)
                if m_r:
                    out["rojas_promedio"] = round(float(m_r.group(1).replace(",", ".")), 2)
                if m_p:
                    out["penales_promedio"] = round(float(m_p.group(1).replace(",", ".")), 2)
                out["partidos_temporada"] = games_dom
                out["fuente"] = "torneo_actual_dom"
                return out

    # 3) Fallback API base: solo aceptar si es muestra razonable de temporada (<= 45 partidos); nunca 76 o 471
    if isinstance(ref_api, dict):
        games = int(ref_api.get("games") or 0)
        if 0 < games <= 45:
            yc = float(ref_api.get("yellowCards") or 0.0)
            rc = float(ref_api.get("redCards") or 0.0)
            pen = float(ref_api.get("penalties") or 0.0)
            out["partidos_temporada"] = games
            out["amarillas_promedio"] = round(yc / games, 2)
            out["rojas_promedio"] = round(rc / games, 2)
            out["penales_promedio"] = round(pen / games, 2)
            out["fuente"] = "api_season_safe"
    return out


async def scroll_exhaustivo_pestana(
    page: Any,
    selector_contenedor: Optional[str] = None,
    max_pasos: int = 25,
    timeout_segundos: float = 35.0,
) -> str:
    """Scroll geométrico real hasta el fondo del contenedor (sin saltos fijos ni ancla de árbitro)."""
    import asyncio
    import time

    tiempo_inicio = time.time()
    paso = 0
    alturas_estables = 0
    ultimo_scroll_height = await page.evaluate("() => document.scrollingElement.scrollHeight")

    while paso < max_pasos:
        if (time.time() - tiempo_inicio) > timeout_segundos:
            return "SCROLL_INCOMPLETO"
        await page.evaluate(
            "() => { window.scrollBy({ top: window.innerHeight * 0.65, behavior: 'instant' }); }"
        )
        await asyncio.sleep(0.7)
        metricas = await page.evaluate(
            "() => { let el = document.scrollingElement; return { scrollTop: el.scrollTop, clientHeight: el.clientHeight, scrollHeight: el.scrollHeight }; }"
        )
        scroll_top = metricas["scrollTop"]
        client_height = metricas["clientHeight"]
        nuevo_scroll_height = metricas["scrollHeight"]
        ha_llegado_al_fondo = (scroll_top + client_height) >= (nuevo_scroll_height - 5)
        if ha_llegado_al_fondo:
            if nuevo_scroll_height == ultimo_scroll_height:
                alturas_estables += 1
            else:
                alturas_estables = 0
            if alturas_estables >= 2:
                await asyncio.sleep(0.3)
                return "COMPLETADO"
            await asyncio.sleep(1.0)
        else:
            alturas_estables = 0
        ultimo_scroll_height = nuevo_scroll_height
        paso += 1
    return "SCROLL_INCOMPLETO"



def american_to_decimal(val: Any) -> Optional[float]:
    """Convierte cuota americana ('-175', '+320') o decimal ('1.57') a decimal."""
    if val is None:
        return None
    s = str(val).strip().replace(",", ".")
    if re.fullmatch(r"[+-]\d{3,4}", s):
        num = float(s)
        if num == 0:
            return None
        dec = (1.0 + num / 100.0) if num > 0 else (1.0 + 100.0 / abs(num))
        return round(dec, 2) if 1.01 <= dec <= 60.0 else None
    if re.fullmatch(r"[1-9]\d?\.\d{2}", s):
        dec = float(s)
        return round(dec, 2) if 1.01 <= dec <= 60.0 else None
    return None


def _frac_to_dec(val: Any) -> Optional[float]:
    """Convierte cuota fraccional SofaScore ('5/4'), americana o decimal a decimal."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return round(f, 2) if 1.01 <= f <= 60.0 else None
    s = str(val).strip()
    if "/" in s:
        parts = s.split("/", 1)
        try:
            num, den = float(parts[0]), float(parts[1])
            if den > 0:
                dec = 1.0 + (num / den)
                return round(dec, 2) if 1.01 <= dec <= 60.0 else None
        except ValueError:
            return None
    return american_to_decimal(s)


def _parse_ai_text(text: str) -> Dict[str, Any]:
    """Parsea el texto visible de la pestaña 'AI Insights' / 'Análisis con IA' de SofaScore PRO (ES/EN)."""
    out: Dict[str, Any] = {
        "found_ai": False,
        "prob_1x2": None,
        "btts_ia": None,
        "goles_prob": {},
        "estimados_ia": {},
        "resumen_ia": "",
    }
    if not text or len(text.strip()) < 40:
        return out

    low = text.lower()
    ai_markers = (
        "previsión del partido de la ia",
        "prevision del partido de la ia",
        "análisis con ia",
        "analisis con ia",
        "probabilidad de victoria",
        "ai match preview",
        "ai match forecast",
        "ai insights",
        "full-time win probability",
        "sofascore pro",
        "win probability",
        "ambos equipos marcarán",
        "both teams to score",
    )
    if any(m in low for m in ai_markers):
        out["found_ai"] = True

    pct_section = text
    m_sec = re.search(
        r"(?:probabilidad de victoria|full-?time win probability|win probability|sofascore\s*ai|ai match forecast)(.{0,320})",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m_sec:
        pct_section = m_sec.group(1)
    pcts = [int(x) for x in re.findall(r"\b(\d{1,2})\s*%", pct_section)]
    for i in range(max(0, len(pcts) - 2)):
        a, b, c = pcts[i], pcts[i + 1], pcts[i + 2]
        s = a + b + c
        if 95 <= s <= 105 and a > 0 and b > 0 and c > 0:
            out["prob_1x2"] = {
                "1": round(a / s, 4),
                "X": round(b / s, 4),
                "2": round(c / s, 4),
            }
            out["found_ai"] = True
            break

    m_btts = re.search(
        r"(?:ambos equipos marcar[áa]n|both teams to score)[^\n]{0,40}\n?\s*(s[íi]|yes|no)[^\d%]{0,30}(\d{1,3})\s*%",
        text,
        flags=re.IGNORECASE,
    )
    if m_btts:
        pick_raw = m_btts.group(1).lower()
        pick = "Sí" if pick_raw in ("si", "sí", "yes") else "No"
        conf = max(0.0, min(1.0, int(m_btts.group(2)) / 100.0))
        out["btts_ia"] = {"pick": pick, "confianza": round(conf, 3)}
        out["found_ai"] = True

    goal_patterns = [
        ("under_1_5", r"(?:menos de|under)\s*1[.,]5[^\d%]{0,25}(\d{1,3})\s*%"),
        ("under_2_5", r"(?:menos de|under)\s*2[.,]5[^\d%]{0,25}(\d{1,3})\s*%"),
        ("over_2_5", r"(?:m[áa]s de|over)\s*2[.,]5[^\d%]{0,25}(\d{1,3})\s*%"),
        ("over_3_5", r"(?:m[áa]s de|over)\s*3[.,]5[^\d%]{0,25}(\d{1,3})\s*%"),
    ]
    for key, pat in goal_patterns:
        mg = re.search(pat, text, flags=re.IGNORECASE)
        if mg:
            val = int(mg.group(1))
            if 0 <= val <= 100:
                out["goles_prob"][key] = round(val / 100.0, 3)
                out["found_ai"] = True

    m_cards = re.search(
        r"(?:total de tarjetas amarillas|total yellow cards|tarjetas amarillas esperadas)[^\d]{0,20}(\d{1,2}(?:[.,]\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if m_cards:
        try:
            out["estimados_ia"]["tarjetas_amarillas"] = float(m_cards.group(1).replace(",", "."))
            out["found_ai"] = True
        except ValueError:
            pass

    m_corners = re.search(
        r"(?:total de tiros de esquina|tiros de esquina|saques de esquina|total corners|corners totales|c[óo]rners\s*ia|corners\s*esperados)[^\d\n]{0,30}\n?\s*(\d{1,2}(?:[.,]\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if m_corners:
        try:
            c_val = float(m_corners.group(1).replace(",", "."))
            if 0.0 <= c_val <= 30.0:
                out["estimados_ia"]["corners_totales"] = int(c_val) if c_val.is_integer() else round(c_val, 1)
                out["found_ai"] = True
        except ValueError:
            pass

    m_res = re.search(
        r"(?:previsi[óo]n del partido de la ia|ai match forecast|ai match preview)\s*(?:generado[^\n]*|generated[^\n]*)?\n+(.{40,650})",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m_res:
        cleaned = re.sub(r"\s+", " ", m_res.group(1)).strip()
        cleaned = re.split(r"(?:TOTAL|Ganador|Total de tarjetas|Total yellow|Both teams)", cleaned, maxsplit=1)[0].strip()
        if len(cleaned) >= 35:
            out["resumen_ia"] = cleaned[:500]
            out["found_ai"] = True

    return out


def _extract_sofascore_all_odds(
    odds_payload: Any, dom_odds_text: str = ""
) -> Dict[str, Any]:
    """Extrae 1X2, Doble Oportunidad, BTTS, Goles O/U (1.5/2.5/3.5), Córners y Tarjetas desde SofaScore PRO."""
    extracted: Dict[str, Any] = {}
    markets = (odds_payload.get("markets") or []) if isinstance(odds_payload, dict) else []

    for m in markets:
        name = str(m.get("marketName") or "").strip().lower()
        cg = str(m.get("choiceGroup") or "").strip().replace(",", ".")
        choices = m.get("choices") or []

        if name in ("full time", "1x2", "match winner") and not extracted.get("1x2"):
            d1x2: Dict[str, float] = {}
            for ch in choices:
                cn = str(ch.get("name") or "").strip().upper()
                dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
                if dec and cn in ("1", "X", "2"):
                    d1x2[cn] = dec
            if len(d1x2) == 3:
                extracted["1x2"] = d1x2

        elif "double chance" in name and not extracted.get("doble_oportunidad"):
            ddc: Dict[str, float] = {}
            for ch in choices:
                cn = str(ch.get("name") or "").strip().upper().replace(" ", "")
                dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
                if dec and cn in ("1X", "12", "X2"):
                    ddc[cn] = dec
            if len(ddc) == 3:
                extracted["doble_oportunidad"] = ddc

        elif ("both teams to score" in name or "btts" in name) and not extracted.get("btts"):
            dbtts: Dict[str, float] = {}
            for ch in choices:
                cn = str(ch.get("name") or "").strip().lower()
                dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
                if dec and cn in ("yes", "si", "sí"):
                    dbtts["Si"] = dec
                elif dec and cn == "no":
                    dbtts["No"] = dec
            if len(dbtts) == 2:
                extracted["btts"] = dbtts

        elif ("match goals" in name or "total goals" in name or name == "goals over/under") and cg in ("1.5", "2.5", "3.5"):
            ov_v: Optional[float] = None
            un_v: Optional[float] = None
            for ch in choices:
                cn = str(ch.get("name") or "").strip().lower()
                dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
                if not dec:
                    continue
                if "over" in cn or "más" in cn or "mas" in cn:
                    ov_v = dec
                elif "under" in cn or "menos" in cn:
                    un_v = dec
            if ov_v and un_v:
                extracted.setdefault("goles_ou", {})[cg] = (ov_v, un_v)

        elif "corner" in name and cg in ("8.5", "9.5", "10.5", "11.5"):
            ov_v, un_v = None, None
            for ch in choices:
                cn = str(ch.get("name") or "").strip().lower()
                dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
                if dec and ("over" in cn or "más" in cn):
                    ov_v = dec
                elif dec and ("under" in cn or "menos" in cn):
                    un_v = dec
            if ov_v and un_v:
                extracted.setdefault("corners_ou", {})[cg] = (ov_v, un_v)

        elif "card" in name and cg in ("3.5", "4.5", "5.5"):
            ov_v, un_v = None, None
            for ch in choices:
                cn = str(ch.get("name") or "").strip().lower()
                dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
                if dec and ("over" in cn or "más" in cn):
                    ov_v = dec
                elif dec and ("under" in cn or "menos" in cn):
                    un_v = dec
            if ov_v and un_v:
                extracted.setdefault("tarjetas_ou", {})[cg] = (ov_v, un_v)

    # Fallback DOM si /odds/1/all no trajo 1X2
    if not extracted.get("1x2") and dom_odds_text:
        m = re.search(
            r"(?:full-?time|1x2|resultado final)[\s\S]{0,120}?1\s+([1-9]\d?[.,]\d{2})\s+X\s+([1-9]\d?[.,]\d{2})\s+2\s+([1-9]\d?[.,]\d{2})",
            dom_odds_text,
            flags=re.IGNORECASE,
        )
        if m:
            o1 = float(m.group(1).replace(",", "."))
            ox = float(m.group(2).replace(",", "."))
            o2 = float(m.group(3).replace(",", "."))
            if all(1.01 <= v <= 40.0 for v in (o1, ox, o2)):
                extracted["1x2"] = {"1": round(o1, 2), "X": round(ox, 2), "2": round(o2, 2)}

    return extracted


async def fetch_sofascore_calendar_cdp(
    date_str: str, active_leagues: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Consulta la cartelera oficial por categoría (/api/v1/category/{id}/scheduled-events/{date}, HTTP 200)."""
    allowed_tags = set(active_leagues or [])
    if allowed_tags:
        cat_ids = sorted({CATEGORY_BY_LEAGUE_TAG[t] for t in allowed_tags if t in CATEGORY_BY_LEAGUE_TAG})
    else:
        cat_ids = sorted(set(CATEGORY_BY_LEAGUE_TAG.values()))
    if not cat_ids:
        cat_ids = [1, 7, 12, 30, 31, 32, 44]

    cat_json = json.dumps(cat_ids)
    js = f"""
    (async () => {{
      const cats = {cat_json};
      const seen = new Set();
      const events = [];
      let proHeader = false;
      try {{
        const hdr = document.querySelector('header');
        const avatar = hdr ? Array.from(hdr.querySelectorAll('img')).find(i =>
          String(i.alt||'').toLowerCase().includes('user image') || String(i.src||'').toLowerCase().includes('avatar.sofascore.com')
        ) : null;
        proHeader = Boolean(avatar);
      }} catch(e) {{}}
      for (const cid of cats) {{
        try {{
          const resp = await fetch(`https://www.sofascore.com/api/v1/category/${{cid}}/scheduled-events/{date_str}`, {{ credentials: 'include' }});
          if (!resp.ok) continue;
          const data = await resp.json();
          for (const ev of (data.events || [])) {{
            if (!ev || seen.has(ev.id)) continue;
            seen.add(ev.id);
            events.push({{
              id: ev.id,
              slug: ev.slug || '',
              customId: ev.customId || '',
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
            }});
          }}
        }} catch(e) {{}}
      }}
      return {{ events, proHeader }};
    }})()
    """
    anchor_js = "return document.querySelectorAll('a[href*=\"/match/\"], a[href*=\"/event/\"], [class*=\"event\" i]').length > 0 || (document.body && document.body.innerText.length > 250);"
    res = await cdp_browser.wait_and_eval_4phase(
        f"https://www.sofascore.com/football/{date_str}",
        anchor_js=anchor_js,
        extract_js=js,
        timeout_s=20.0,
        quiet_ms=1300,
        cushion_s=2.5,
        extract_timeout_s=60.0,
    )
    if not res.get("ok"):
        return {
            "status": "PAUSADO_ANTIBOT" if res.get("antibot") else "CDP_FALLBACK",
            "fetched": 0,
            "message": res.get("error") or "No se pudo consultar SofaScore en la ventana aislada.",
        }

    payload_val = res.get("value")
    if isinstance(payload_val, dict):
        events = payload_val.get("events") or []
        pro_hdr = bool(payload_val.get("proHeader"))
    elif isinstance(payload_val, list):
        events = payload_val
        pro_hdr = False
    else:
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
        fecha_hora = (
            dt.datetime.fromtimestamp(int(ts)).isoformat(timespec="seconds")
            if ts
            else f"{date_str}T12:00:00"
        )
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
            save_audit_pass(
                existing,
                match_id=mid,
                pass_label="Sync SofaScore PRO",
                override_audit_status="PENDIENTE",
                override_calidad="PENDIENTE",
            )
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
                    "resumen_ia": "Importado desde SofaScore PRO en estado PENDIENTE. Procesando en cola automática…",
                },
                stats={"global_stats": {"gf_local": 1.35, "gc_local": 1.25, "gf_visita": 1.25, "gc_visita": 1.35}},
                triunfobet={"fuente": "SofaScore PRO"},
            )
            save_audit_pass(
                mi,
                match_id=mid,
                pass_label="Cartelera SofaScore PRO",
                override_audit_status="PENDIENTE",
                override_calidad="PENDIENTE",
            )
        fetched += 1

    prefix = "SofaScore: sesión PRO activa · " if pro_hdr else ""
    return {
        "status": "OK_CDP",
        "fetched": fetched,
        "message": f"{prefix}Sincronizados {fetched} partido(s) desde tu sesión aislada de SofaScore.",
    }


async def _resolve_sofascore_event_cdp(
    match_id: str,
    home_team: str,
    away_team: str,
    match_date: str,
) -> Dict[str, Any]:
    """Resuelve event_id, slug y customId usando /api/v1/category/{id}/scheduled-events/{date} (HTTP 200)."""
    if match_id.startswith("sofa-"):
        ev_id = match_id.replace("sofa-", "").strip()
        if ev_id.isdigit():
            return {"ok": True, "event_id": ev_id, "slug": None, "custom_id": None}

    cat_json = json.dumps(sorted(set(CATEGORY_BY_LEAGUE_TAG.values())))
    js = f"""
    (async () => {{
      const cats = {cat_json};
      const seen = new Set();
      const out = [];
      for (const cid of cats) {{
        try {{
          const resp = await fetch(`https://www.sofascore.com/api/v1/category/${{cid}}/scheduled-events/{match_date}`, {{ credentials: 'include' }});
          if (!resp.ok) continue;
          const data = await resp.json();
          for (const ev of (data.events || [])) {{
            if (!ev || seen.has(ev.id)) continue;
            seen.add(ev.id);
            out.push({{
              id: ev.id,
              slug: ev.slug || '',
              customId: ev.customId || '',
              home: ev.homeTeam ? ev.homeTeam.name : '',
              away: ev.awayTeam ? ev.awayTeam.name : '',
            }});
          }}
        }} catch(e) {{}}
      }}
      return out;
    }})()
    """
    res = await cdp_browser.run_tab_script(
        f"https://www.sofascore.com/football/{match_date}",
        js,
        wait_s=1.5,
        timeout_s=25.0,
        navigate=True,
    )
    if not res.get("ok"):
        return {
            "ok": False,
            "antibot": bool(res.get("antibot")),
            "error": res.get("error") or "No se pudo buscar el partido en SofaScore.",
        }
    events = res.get("value")
    if not isinstance(events, list):
        return {"ok": False, "error": "Respuesta inesperada buscando el partido en SofaScore."}

    norm_home = normalize_name(home_team)
    norm_away = normalize_name(away_team)
    best: Optional[Dict[str, Any]] = None
    best_score = 0.0
    for ev in events:
        eh = str(ev.get("home") or "")
        ea = str(ev.get("away") or "")
        if not eh or not ea:
            continue
        mp = match_pair(eh, ea, f"{home_team} vs {away_team}")
        if mp["status"] == "MATCH_CONFIRMADO":
            return {
                "ok": True,
                "event_id": str(ev["id"]),
                "slug": ev.get("slug") or None,
                "custom_id": ev.get("customId") or None,
            }
        nh_ev = normalize_name(eh)
        na_ev = normalize_name(ea)
        sim = float(mp.get("similarity") or 0.0)
        if (norm_home and nh_ev and (norm_home in nh_ev or nh_ev in norm_home)) and (
            norm_away and na_ev and (norm_away in na_ev or na_ev in norm_away)
        ):
            if sim + 0.2 > best_score:
                best_score = sim + 0.2
                best = ev

    if best:
        return {
            "ok": True,
            "event_id": str(best["id"]),
            "slug": best.get("slug") or None,
            "custom_id": best.get("customId") or None,
        }
    return {"ok": False, "error": f"No se encontró '{home_team} vs {away_team}' en SofaScore ({match_date})."}


async def extract_sofascore_match_cdp(
    event_id: str,
    slug: Optional[str] = None,
    custom_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Pipeline único 100% SofaScore PRO: AI Insights + Odds/Cuotas + Lineups en 1 pestaña reciclada."""
    if slug and custom_id:
        url = f"https://www.sofascore.com/football/match/{slug}/{custom_id}#id:{event_id}"
    else:
        url = f"https://www.sofascore.com/event/{event_id}"

    js = f"""
    (async () => {{
      const base = 'https://www.sofascore.com/api/v1';
      const opts = {{ credentials: 'include' }};
      async function getJson(path) {{
        try {{
          const r = await fetch(base + path, opts);
          if (!r.ok) return {{ __httpError: r.status }};
          return await r.json();
        }} catch (e) {{
          return {{ __err: String(e) }};
        }}
      }}
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));

      // Señal 1 en el DOM (avatar de usuario / ausencia de Sign in) — cero /api/v1/user (HTTP 404)
      const hdr = document.querySelector('header');
      const domSignIn = hdr ? Boolean(Array.from(hdr.querySelectorAll('button, a')).find(e =>
        /^(sign in|iniciar sesi[oó]n|log in)$/i.test((e.innerText || e.getAttribute('aria-label') || '').trim())
      )) : false;
      const domAvatar = hdr ? Boolean(Array.from(hdr.querySelectorAll('img')).find(i => {{
        const alt = String(i.alt || '').toLowerCase();
        const src = String(i.src || '').toLowerCase();
        return alt.includes('user image') || alt.includes('avatar') || src.includes('avatar.sofascore.com');
      }})) : false;

      const evData = await getJson('/event/{event_id}');
      const ev = (evData && evData.event) ? evData.event : null;
      const lineups = await getJson('/event/{event_id}/lineups');
      const pregame = await getJson('/event/{event_id}/pregame-form');
      const h2hKey = (ev && ev.customId) ? ev.customId : '{custom_id or event_id}';
      let h2h = await getJson(`/event/${{h2hKey}}/h2h/events`);
      if (h2h && h2h.__httpError) {{
        h2h = await getJson('/event/{event_id}/h2h/events');
      }}
      const odds = await getJson('/event/{event_id}/odds/1/all');

      let homeStats = null;
      let awayStats = null;
      let homeSplitStats = null;
      let awaySplitStats = null;
      let refereeSeasonStats = null;
      if (ev && ev.homeTeam && ev.awayTeam && ev.tournament && ev.tournament.uniqueTournament && ev.season) {{
        const utId = ev.tournament.uniqueTournament.id;
        const sId = ev.season.id;
        homeStats = await getJson(`/team/${{ev.homeTeam.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics/overall`);
        awayStats = await getJson(`/team/${{ev.awayTeam.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics/overall`);
        homeSplitStats = await getJson(`/team/${{ev.homeTeam.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics/home`);
        awaySplitStats = await getJson(`/team/${{ev.awayTeam.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics/away`);
        if (ev.referee && ev.referee.id) {{
          refereeSeasonStats = await getJson(`/referee/${{ev.referee.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics`);
        }}
      }}

      const findTab = (regex) => {{
        const candidates = Array.from(document.querySelectorAll('a, button, [role="tab"], div'));
        return candidates.find(el => {{
          const t = (el.innerText || '').trim();
          if (!t || t.length > 40) return false;
          if (!el.offsetParent) return false;
          return regex.test(t);
        }});
      }};

      // Scroll geométrico real (65% viewport, pausa 0.7s, 2 lecturas estables en fondo + confirmación 1.0s)
      const scrollExhaustivo = async (scopeSelector = null, maxPasos = 25, maxMs = 14000) => {{
        const t0 = Date.now();
        let lastH = document.scrollingElement ? document.scrollingElement.scrollHeight : 0;
        let stable = 0;
        let chunks = [];
        const snap = () => {{
          const sc = scopeSelector ? (document.querySelector(scopeSelector) || document.body) : document.body;
          return sc && sc.innerText ? sc.innerText.slice(0, 14000) : '';
        }};
        chunks.push(snap());
        for (let step = 0; step < maxPasos; step++) {{
          if ((Date.now() - t0) > maxMs) break;
          window.scrollBy({{ top: Math.max(300, Math.round(window.innerHeight * 0.65)), behavior: 'instant' }});
          await sleep(700);
          chunks.push(snap());
          const el = document.scrollingElement || document.documentElement;
          const atBottom = (el.scrollTop + el.clientHeight) >= (el.scrollHeight - 5);
          if (atBottom) {{
            if (el.scrollHeight === lastH) stable += 1;
            else stable = 0;
            if (stable >= 2) {{
              await sleep(300);
              break;
            }}
            await sleep(1000);
          }} else {{
            stable = 0;
          }}
          lastH = el.scrollHeight;
        }}
        window.scrollTo(0, 0);
        return chunks.reduce((best, cur) => (cur.length >= best.length ? cur : best), '');
      }};

      // 1) Pestaña AI Insights / Análisis con IA (sin exigir bloque de árbitro ni ausencias; 3s cambio + 0.9s colchón)
      let aiClicked = false;
      let aiText = '';
      let insightsScopedText = '';
      let refCurrentSeasonText = '';
      try {{
        const tabEl = findTab(/^(an[áa]lisis con ia|ai insights|ai analysis|previsi[óo]n ia|sofascore ai)$/i)
          || findTab(/an[áa]lisis con ia|ai insights/i);
        if (tabEl) {{
          tabEl.click();
          aiClicked = true;
          const aiDl = Date.now() + 3000;
          while (Date.now() < aiDl) {{
            const bl = ((document.body && document.body.innerText) ? document.body.innerText : '').toLowerCase();
            const hasSkel = Boolean(document.querySelector('[role="progressbar"], [aria-busy="true"], [class*="skeleton" i]'));
            const hasFc = bl.includes('ai match forecast') || bl.includes('full-time win probability')
              || bl.includes('previsión del partido de la ia') || bl.includes('prevision del partido de la ia')
              || bl.includes('probabilidad de victoria');
            if (hasFc && !hasSkel) break;
            await sleep(250);
          }}
          await sleep(900);
        }}
        aiText = await scrollExhaustivo('div[class*="InsightsContainer"]', 25, 11000);
        const insNode = document.querySelector('div[class*="InsightsContainer"]');
        insightsScopedText = insNode && insNode.innerText ? insNode.innerText.slice(0, 12000) : '';
        const refNode = document.querySelector('span[class*="CurrentSeasonStats"], [class*="CurrentSeasonStats"]');
        if (refNode && refNode.parentElement) refCurrentSeasonText = refNode.parentElement.innerText || '';
      }} catch (e) {{
        aiText = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 8000) : '';
      }}

      // 2) Pestaña Odds / Cuotas (cambio 3.0s + colchón 0.8s + scroll real)
      let domOddsText = '';
      try {{
        const oddsTab = findTab(/^(odds|cuotas|momios)$/i);
        if (oddsTab) {{
          oddsTab.click();
          const odDl = Date.now() + 3000;
          while (Date.now() < odDl) {{
            const ot = (document.body && document.body.innerText) ? document.body.innerText : '';
            if (/\\b[1-9]\\d?[.,]\\d{{2}}\\b/.test(ot)) break;
            await sleep(250);
          }}
          await sleep(800);
          domOddsText = await scrollExhaustivo(null, 12, 5000);
        }}
      }} catch (e) {{}}

      // 3) Pestaña Lineups / Alineaciones (cambio 3.0s + colchón 0.8s)
      let lineupDomStatus = '';
      try {{
        const luTab = findTab(/^(alineaciones|lineups)$/i);
        if (luTab) {{
          luTab.click();
          await sleep(900);
          const luTxt = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 3500).toLowerCase() : '';
          if (luTxt.includes('confirmada') || luTxt.includes('confirmed')) lineupDomStatus = 'CONFIRMADAS';
          else if (luTxt.includes('posible') || luTxt.includes('probable') || luTxt.includes('predicted')) lineupDomStatus = 'POSIBLES';
        }}
      }} catch (e) {{}}

      return {{
        domAvatar,
        domSignIn,
        event: ev,
        eventErr: evData && evData.__httpError ? evData.__httpError : null,
        lineups,
        lineupDomStatus,
        pregame,
        h2h,
        odds,
        domOddsText,
        homeStats,
        awayStats,
        homeSplitStats,
        awaySplitStats,
        refereeSeasonStats,
        aiClicked,
        aiText,
        insightsScopedText,
        refCurrentSeasonText,
        pageUrl: location.href,
      }};
    }})()
    """
    anchor_js = (
        "return Boolean(document.querySelector('[role=\"tablist\"]')) "
        "|| ((document.body && document.body.innerText) ? document.body.innerText.length > 400 : false);"
    )
    res = await cdp_browser.wait_and_eval_4phase(
        url,
        anchor_js=anchor_js,
        extract_js=js,
        timeout_s=8.0,
        quiet_ms=600,
        cushion_s=1.0,
        extract_timeout_s=45.0,
    )
    if not res.get("ok"):
        return {
            "ok": False,
            "antibot": bool(res.get("antibot")),
            "timeout": bool(res.get("timeout")),
            "error": res.get("error") or "Error leyendo SofaScore.",
        }
    val = res.get("value") or {}
    if isinstance(val, dict):
        ai_raw_text = str(val.get("aiText") or "")
        parsed_ai = _parse_ai_text(ai_raw_text)
        val["parsed_ai"] = parsed_ai
        dom_avatar = bool(val.get("domAvatar"))
        dom_sign_in = bool(val.get("domSignIn"))
        low_ai = ai_raw_text.lower()
        pro_signal = any(
            sig in low_ai
            for sig in (
                "sofascore pro",
                "ai match forecast",
                "full-time win probability",
                "previsión del partido de la ia",
                "prevision del partido de la ia",
                "ai insights",
            )
        )
        paywall_hit = any(
            sig in low_ai
            for sig in (
                "suscríbete a sofascore pro",
                "suscribete a sofascore pro",
                "subscribe to sofascore pro",
                "unlock ai insights",
                "desbloquear con pro",
                "desbloquear análisis con ia",
                "hazte pro",
            )
        )
        if dom_sign_in and not dom_avatar and not pro_signal:
            reason = "Sesión de SofaScore no iniciada (aparece Sign in en cabecera). Inicia sesión en tu cuenta PRO y pulsa Reanudar."
            cdp_browser.trigger_auth_pause(reason, url=url)
            return {"ok": False, "auth_required": True, "error": reason}
        if paywall_hit and not parsed_ai.get("prob_1x2"):
            reason = "Se detectó bloqueo de suscripción SofaScore PRO. Verifica tu cuenta PRO en la ventana aislada y pulsa Reanudar."
            cdp_browser.trigger_auth_pause(reason, url=url)
            return {"ok": False, "auth_required": True, "error": reason}
        val["pro_verified"] = bool(pro_signal or dom_avatar)
    return {"ok": True, "data": val}


def _stat_avg(stats_payload: Any, field: str, fallback: Optional[float] = None) -> Optional[float]:
    if not isinstance(stats_payload, dict):
        return fallback
    st = stats_payload.get("statistics")
    if not isinstance(st, dict):
        return fallback
    matches = st.get("matches")
    val = st.get(field)
    if val is None or not matches:
        return fallback
    try:
        return round(float(val) / float(matches), 2)
    except (TypeError, ValueError, ZeroDivisionError):
        return fallback


def _parse_form_list(form_list: Any) -> Tuple[str, List[str]]:
    if not isinstance(form_list, list) or not form_list:
        return "0V-0E-0D", []
    trans = {"W": "V", "D": "E", "L": "D"}
    mapped = [trans.get(str(x).upper(), "E") for x in form_list]
    v = mapped.count("V")
    e = mapped.count("E")
    d = mapped.count("D")
    return f"{v}V-{e}E-{d}D", mapped[-5:]


def _select_offensive_key_players(players_arr: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Prioriza titulares ofensivos / creadores (F > M > D), excluyendo porteros y defensas descontextualizados."""
    pos_rank = {"F": 0, "M": 1, "D": 2, "G": 9}
    starters: List[Tuple[Tuple[int, float], Dict[str, Any]]] = []
    for entry in players_arr or []:
        if entry.get("substitute"):
            continue
        pl = entry.get("player") or {}
        pid = pl.get("id")
        pname = str(pl.get("name") or "").strip()
        if not pname:
            continue
        pos = str(pl.get("position") or entry.get("position") or "").strip().upper()[:1]
        if pos == "G":
            continue
        st = entry.get("statistics") or {}
        goals = float(st.get("goals") or 0)
        assists = float(st.get("goalAssist") or 0)
        rating = float(st.get("rating") or 0)
        impact = goals * 3.0 + assists * 2.0 + rating * 0.5
        rank = pos_rank.get(pos, 3)
        starters.append(
            (
                (rank, -impact),
                {
                    "nombre": pname,
                    "posicion": pos or str(pl.get("position") or ""),
                    "foto": f"https://img.sofascore.com/api/v1/player/{pid}/image" if pid else None,
                    "goles": int(goals),
                    "asistencias": int(assists),
                },
            )
        )
    starters.sort(key=lambda item: item[0])
    non_def = [item[1] for item in starters if item[1]["posicion"] in ("F", "M")]
    pool = non_def if len(non_def) >= 2 else [item[1] for item in starters]
    return pool[:4]


def apply_sofascore_extraction(
    raw: MatchInput,
    sdata: Dict[str, Any],
) -> Tuple[MatchInput, Dict[str, Any]]:
    """Aplica la extracción aislada de SofaScore PRO limpiando todo contexto residual del partido previo."""
    # Aislamiento total de estado entre partidos (cero contaminación cruzada)
    raw.contexto.bajas_clave = []
    raw.contexto.h2h = []
    raw.contexto.tabla = []
    raw.contexto.arbitro = ArbitroInfo(
        nombre="N/D",
        partidos_temporada=0,
        amarillas_promedio=0.0,
        rojas_promedio=0.0,
        penales_promedio=0.0,
    )
    raw.contexto.racha_local = RachaResumen(ultimos_10="0V-0E-0D", detalle_ultimos_5=[])
    raw.contexto.racha_visita = RachaResumen(ultimos_10="0V-0E-0D", detalle_ultimos_5=[])
    raw.sofascore_ia.jugadores_clave_local = []
    raw.sofascore_ia.jugadores_clave_visita = []
    raw.sofascore_ia.estimados_ia = EstimadosIA(tarjetas_amarillas=None, corners_totales=None)
    raw.sofascore_ia.resumen_ia = ""
    raw.alineaciones = LineupSnapshot(
        estado="NO_DISPONIBLE",
        titulares_local=[],
        titulares_visita=[],
        bajas_confirmadas=[],
    )

    ev = sdata.get("event") or {}
    # Identificación fiel del partido desde SofaScore PRO (nunca hereda nombres de archivo locales)
    ev_home_name = str((ev.get("homeTeam") or {}).get("name") or "").strip()
    ev_away_name = str((ev.get("awayTeam") or {}).get("name") or "").strip()
    if ev_home_name and ev_away_name:
        raw.equipo_local = ev_home_name
        raw.equipo_visita = ev_away_name
        raw.partido = f"{ev_home_name} vs. {ev_away_name}"
    home_team = raw.equipo_local or raw.partido.split("vs")[0].strip()
    away_team = raw.equipo_visita or (raw.partido.split("vs")[1].lstrip(". ").strip() if "vs" in raw.partido else "")

    if ev.get("homeTeam", {}).get("id"):
        raw.logo_local = f"https://img.sofascore.com/api/v1/team/{ev['homeTeam']['id']}/image"
    if ev.get("awayTeam", {}).get("id"):
        raw.logo_visita = f"https://img.sofascore.com/api/v1/team/{ev['awayTeam']['id']}/image"

    st_raw = str((ev.get("status") or {}).get("type") or "").lower()
    if st_raw == "finished":
        raw.estado_partido = "FINALIZADO"
    if ev.get("homeScore", {}).get("current") is not None and ev.get("awayScore", {}).get("current") is not None:
        raw.marcador_final = f"{ev['homeScore']['current']}-{ev['awayScore']['current']}"

    # Árbitro: solo temporada actual o 'N/D'
    ref = ev.get("referee") or {}
    ref_dom_txt = str(sdata.get("refCurrentSeasonText") or sdata.get("insightsScopedText") or sdata.get("aiText") or "")
    parsed_ref = parse_referee_season_stats(
        ref_dom_txt,
        ref if isinstance(ref, dict) and ref.get("name") else None,
        sdata.get("refereeSeasonStats"),
    )
    raw.contexto.arbitro = ArbitroInfo(
        nombre=str(parsed_ref["nombre"] or "N/D"),
        partidos_temporada=int(parsed_ref["partidos_temporada"] or 0),
        amarillas_promedio=float(parsed_ref["amarillas_promedio"] or 0.0),
        rojas_promedio=float(parsed_ref["rojas_promedio"] or 0.0),
        penales_promedio=float(parsed_ref["penales_promedio"] or 0.0),
    )

    # Alineaciones, bajas aisladas y jugadores clave ofensivos
    lu = sdata.get("lineups") or {}
    home_lu = (lu.get("home") or {}).get("players") or []
    away_lu = (lu.get("away") or {}).get("players") or []
    dom_lu = str(sdata.get("lineupDomStatus") or "")
    if lu.get("confirmed") is True or dom_lu == "CONFIRMADAS":
        lu_estado = "CONFIRMADAS"
    elif home_lu or away_lu or dom_lu == "POSIBLES":
        lu_estado = "POSIBLES"
    else:
        lu_estado = "NO_DISPONIBLE"

    tit_l = [str((p.get("player") or {}).get("name") or "").strip() for p in home_lu if not p.get("substitute")][:11]
    tit_v = [str((p.get("player") or {}).get("name") or "").strip() for p in away_lu if not p.get("substitute")][:11]
    seen_bajas = set()
    bajas: List[BajaClave] = []
    for side_key, team_name in (("home", home_team), ("away", away_team)):
        for mp in (lu.get(side_key) or {}).get("missingPlayers") or []:
            pl_obj = mp.get("player") or {}
            p_name = str(pl_obj.get("name") or "").strip()
            if not p_name:
                continue
            dedup_key = (team_name.lower(), p_name.lower())
            if dedup_key in seen_bajas:
                continue
            seen_bajas.add(dedup_key)
            bajas.append(
                BajaClave(
                    equipo=team_name,
                    jugador=p_name,
                    rol="ofensiva",
                    motivo=str(mp.get("description") or mp.get("reason") or "Baja"),
                    impacto_alto=True,
                )
            )
    raw.contexto.bajas_clave = bajas

    raw.sofascore_ia.jugadores_clave_local = _select_offensive_key_players(home_lu)
    raw.sofascore_ia.jugadores_clave_visita = _select_offensive_key_players(away_lu)

    raw.alineaciones = LineupSnapshot(
        estado=lu_estado,  # type: ignore[arg-type]
        titulares_local=[x for x in tit_l if x],
        titulares_visita=[x for x in tit_v if x],
        bajas_confirmadas=[b.jugador for b in bajas],
    )

    # Tabla y rachas sanitizadas (siempre dígitos 0V-1E-4D, nunca 'OV-1E-4D')
    pg = sdata.get("pregame") or {}
    home_pg = pg.get("homeTeam") or {}
    away_pg = pg.get("awayTeam") or {}
    tabla_rows: List[EquipoTabla] = []
    if home_pg.get("position"):
        tabla_rows.append(
            EquipoTabla(
                posicion=int(home_pg["position"]),
                equipo=home_team,
                pj=int(home_pg.get("matches") or 0),
                dif=0,
                pts=int(home_pg.get("value") or 0),
            )
        )
    if away_pg.get("position"):
        tabla_rows.append(
            EquipoTabla(
                posicion=int(away_pg["position"]),
                equipo=away_team,
                pj=int(away_pg.get("matches") or 0),
                dif=0,
                pts=int(away_pg.get("value") or 0),
            )
        )
    if tabla_rows:
        raw.contexto.tabla = sorted(tabla_rows, key=lambda r: r.posicion)

    if isinstance(home_pg.get("form"), str):
        raw.contexto.racha_local = RachaResumen(ultimos_10=sanitizar_racha(home_pg["form"]), detalle_ultimos_5=[])
    elif home_pg.get("form"):
        u10, u5 = _parse_form_list(home_pg["form"])
        raw.contexto.racha_local = RachaResumen(ultimos_10=sanitizar_racha(u10), detalle_ultimos_5=u5)  # type: ignore[arg-type]
    if isinstance(away_pg.get("form"), str):
        raw.contexto.racha_visita = RachaResumen(ultimos_10=sanitizar_racha(away_pg["form"]), detalle_ultimos_5=[])
    elif away_pg.get("form"):
        u10, u5 = _parse_form_list(away_pg["form"])
        raw.contexto.racha_visita = RachaResumen(ultimos_10=sanitizar_racha(u10), detalle_ultimos_5=u5)  # type: ignore[arg-type]

    # H2H validado
    h2h_events = (sdata.get("h2h") or {}).get("events") or []
    h2h_parsed: List[H2HEntry] = []
    for he in h2h_events[:8]:
        ts = he.get("startTimestamp")
        hs = (he.get("homeScore") or {}).get("current")
        as_ = (he.get("awayScore") or {}).get("current")
        if hs is None or as_ is None:
            continue
        fecha_ok = validar_fecha_h2h(he.get("date"), ts)
        if not fecha_ok:
            continue
        h2h_parsed.append(
            H2HEntry(
                fecha=fecha_ok,
                anio=int(fecha_ok[:4]),
                local=str((he.get("homeTeam") or {}).get("name") or ""),
                visitante=str((he.get("awayTeam") or {}).get("name") or ""),
                marcador=f"{hs}-{as_}",
            )
        )
    raw.contexto.h2h = h2h_parsed

    # Estadísticas globales + splits reales (sin duplicar global en sede)
    hs_data = sdata.get("homeStats")
    as_data = sdata.get("awayStats")
    gs = raw.stats.global_stats
    for field, attr in (("goalsScored", "gf_local"), ("goalsConceded", "gc_local")):
        v = _stat_avg(hs_data, field)
        if v is not None:
            setattr(gs, attr, v)
    for field, attr in (("goalsScored", "gf_visita"), ("goalsConceded", "gc_visita")):
        v = _stat_avg(as_data, field)
        if v is not None:
            setattr(gs, attr, v)
    gs.corners_local = _stat_avg(hs_data, "corners", gs.corners_local)
    gs.corners_visita = _stat_avg(as_data, "corners", gs.corners_visita)
    gs.tarjetas_local = _stat_avg(hs_data, "yellowCards", gs.tarjetas_local)
    gs.tarjetas_visita = _stat_avg(as_data, "yellowCards", gs.tarjetas_visita)

    hsp_data = sdata.get("homeSplitStats")
    asp_data = sdata.get("awaySplitStats")
    sp = raw.stats.split_sede
    gf_lc = _stat_avg(hsp_data, "goalsScored")
    gc_lc = _stat_avg(hsp_data, "goalsConceded")
    gf_vf = _stat_avg(asp_data, "goalsScored")
    gc_vf = _stat_avg(asp_data, "goalsConceded")
    if all(v is not None for v in (gf_lc, gc_lc, gf_vf, gc_vf)):
        sp.gf_local_casa = gf_lc
        sp.gc_local_casa = gc_lc
        sp.gf_visita_fuera = gf_vf
        sp.gc_visita_fuera = gc_vf
    else:
        sp.gf_local_casa = None
        sp.gc_local_casa = None
        sp.gf_visita_fuera = None
        sp.gc_visita_fuera = None

    comp_rows: List[SeasonStatRow] = []
    for label, field, unit in (
        ("Goles por partido", "goalsScored", ""),
        ("Goles recibidos", "goalsConceded", ""),
        ("Disparos por partido", "shots", ""),
        ("Tiros a puerta", "shotsOnTarget", ""),
        ("Tiros de esquina", "corners", ""),
        ("Tarjetas amarillas", "yellowCards", ""),
    ):
        vl = _stat_avg(hs_data, field)
        vv = _stat_avg(as_data, field)
        if vl is not None and vv is not None:
            comp_rows.append(SeasonStatRow(metric=label, local=vl, visita=vv, unit=unit))
    if isinstance(hs_data, dict) and isinstance(as_data, dict):
        pl_pos = (hs_data.get("statistics") or {}).get("averageBallPossession")
        pv_pos = (as_data.get("statistics") or {}).get("averageBallPossession")
        if pl_pos is not None and pv_pos is not None:
            comp_rows.append(
                SeasonStatRow(
                    metric="Posesión de pelota",
                    local=round(float(pl_pos), 1),
                    visita=round(float(pv_pos), 1),
                    unit="%",
                )
            )
    if comp_rows:
        gs.comparativa = comp_rows

    # AI Insights (incluye Córners IA entero o None si falta)
    parsed_ai = sdata.get("parsed_ai") or _parse_ai_text(str(sdata.get("aiText") or ""))
    ai_found = bool(parsed_ai.get("prob_1x2"))
    if parsed_ai.get("prob_1x2"):
        raw.sofascore_ia.prob_1x2 = parsed_ai["prob_1x2"]
    if parsed_ai.get("btts_ia"):
        raw.sofascore_ia.btts_ia = BttsIA(**parsed_ai["btts_ia"])
    if parsed_ai.get("goles_prob"):
        raw.sofascore_ia.goles_prob = dict(parsed_ai["goles_prob"])
    est_ai = parsed_ai.get("estimados_ia") or {}
    raw.sofascore_ia.estimados_ia = EstimadosIA(
        tarjetas_amarillas=est_ai.get("tarjetas_amarillas"),
        corners_totales=est_ai.get("corners_totales"),
    )
    if parsed_ai.get("resumen_ia"):
        raw.sofascore_ia.resumen_ia = parsed_ai["resumen_ia"]

    # Cuotas 100% desde SofaScore PRO Odds (sin mezclar estados previos)
    odds_extracted = _extract_sofascore_all_odds(sdata.get("odds"), str(sdata.get("domOddsText") or ""))
    raw.triunfobet.odds_1x2 = {}
    raw.triunfobet.doble_oportunidad = {}
    raw.triunfobet.btts = {}
    raw.triunfobet.goles_ou = {}
    raw.triunfobet.corners_ou = {}
    raw.triunfobet.tarjetas_ou = {}
    odds_status = "SIN_CUOTAS_SOFASCORE"
    odds_detail = "No se detectaron cuotas 1X2 en SofaScore Odds."
    if odds_extracted.get("1x2"):
        o1x2 = odds_extracted["1x2"]
        ov = sum(1.0 / v for v in o1x2.values() if v > 1.0)
        if 1.01 <= ov <= 1.25:
            raw.triunfobet.fuente = "SofaScore PRO"
            raw.triunfobet.odds_1x2 = o1x2
            raw.triunfobet.doble_oportunidad = dict(odds_extracted.get("doble_oportunidad") or {})
            raw.triunfobet.btts = dict(odds_extracted.get("btts") or {})
            raw.triunfobet.goles_ou = dict(odds_extracted.get("goles_ou") or {})
            raw.triunfobet.corners_ou = dict(odds_extracted.get("corners_ou") or {})
            raw.triunfobet.tarjetas_ou = dict(odds_extracted.get("tarjetas_ou") or {})
            odds_status = "OK"
            odds_detail = f"Cuotas SofaScore PRO (1X2: {o1x2['1']}/{o1x2['X']}/{o1x2['2']} · OV {ov:.3f})."
        else:
            odds_status = "OVERROUND_INVALIDO"
            odds_detail = f"Overround 1X2 fuera de rango ({ov:.3f}; esperado 1.01–1.25)."

    return raw, {"ai_found": ai_found, "odds_status": odds_status, "odds_detail": odds_detail}


async def audit_match_sofascore_triunfobet_cdp(
    match_id: str,
    triunfobet_url: str = DEFAULT_TRIUNFOBET_URL,
    reason_tag: str = "SofaScore PRO",
    apply_jitter: bool = False,
    total_events: int = 1,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Orquesta auditoría 100% SofaScore PRO (AI Insights + Odds + Lineups) en 1 pestaña reciclada."""
    raw = get_match_raw_input(match_id)
    if not raw:
        return None, {"ok": False, "error": "Partido no encontrado en base local."}
    if raw.estado_partido == "EN VIVO":
        return None, {"ok": False, "error": "Partido EN VIVO; re-auditoría pre-partido deshabilitada."}

    home_team = raw.equipo_local or raw.partido.split("vs")[0].strip()
    away_team = raw.equipo_visita or (raw.partido.split("vs")[1].strip() if "vs" in raw.partido else "")
    match_date = raw.fecha_hora[:10] if raw.fecha_hora else dt.date.today().isoformat()

    diagnostic: Dict[str, Any] = {
        "ok": True,
        "mode": "cdp_sofascore_triunfobet",
        "sofascore_status": "PENDIENTE",
        "sofascore_ai_found": False,
        "triunfobet_status": "PENDIENTE",
        "triunfobet_detail": "",
        "antibot": False,
    }

    if apply_jitter:
        await cdp_browser.apply_jitter(min_s=2.0, max_s=4.0, total_events=total_events)

    resolved = await _resolve_sofascore_event_cdp(match_id, home_team, away_team, match_date)
    if resolved.get("antibot"):
        diagnostic["antibot"] = True
        diagnostic["sofascore_status"] = "PAUSADO_ANTIBOT"
        diagnostic["triunfobet_detail"] = resolved.get("error") or "Reto anti-bot en SofaScore."
        return None, diagnostic

    override_audit_status: Optional[str] = None
    override_calidad: Optional[str] = None
    override_match_detail: Optional[str] = None

    if not resolved.get("ok"):
        diagnostic["sofascore_status"] = "NO_ENCONTRADO"
        diagnostic["triunfobet_status"] = "NO_ENCONTRADO"
        diagnostic["triunfobet_detail"] = resolved.get("error") or "Evento no encontrado en SofaScore."
        detail = mark_match_reaudit(match_id, diagnostic["triunfobet_detail"], code="NO_ENCONTRADO")
        return detail, diagnostic

    sofa_res = await extract_sofascore_match_cdp(
        str(resolved["event_id"]),
        slug=resolved.get("slug"),
        custom_id=resolved.get("custom_id"),
    )
    if sofa_res.get("auth_required"):
        diagnostic["auth_required"] = True
        diagnostic["sofascore_status"] = "PAUSADO_AUTENTICACION"
        diagnostic["triunfobet_detail"] = sofa_res.get("error") or "Inicia sesión en SofaScore PRO."
        return None, diagnostic
    if sofa_res.get("antibot"):
        diagnostic["antibot"] = True
        diagnostic["sofascore_status"] = "PAUSADO_ANTIBOT"
        diagnostic["triunfobet_detail"] = sofa_res.get("error") or "Reto anti-bot en SofaScore."
        return None, diagnostic
    if sofa_res.get("timeout"):
        diagnostic["sofascore_status"] = "TIMEOUT_CARGA"
        diagnostic["triunfobet_detail"] = sofa_res.get("error") or "Timeout cargando ficha en SofaScore."
        detail = mark_match_reaudit(match_id, diagnostic["triunfobet_detail"], code="TIMEOUT_SOFASCORE")
        return detail, diagnostic
    if not sofa_res.get("ok"):
        diagnostic["sofascore_status"] = "ERROR"
        diagnostic["triunfobet_detail"] = sofa_res.get("error") or "Error leyendo SofaScore."
        detail = mark_match_reaudit(match_id, diagnostic["triunfobet_detail"], code="ERROR_SOFASCORE")
        return detail, diagnostic

    sdata = sofa_res["data"]
    raw, meta = apply_sofascore_extraction(raw, sdata)
    diagnostic["sofascore_ai_found"] = bool(meta["ai_found"])
    diagnostic["sofascore_status"] = "OK_PRO_IA" if meta["ai_found"] else "SIN_IA_SOFASCORE"
    diagnostic["triunfobet_status"] = meta["odds_status"]
    diagnostic["triunfobet_detail"] = meta["odds_detail"]
    if meta["odds_status"] == "OVERROUND_INVALIDO":
        override_audit_status = "REAUDITAR"
        override_calidad = "REAUDITAR"
        override_match_detail = f"[OVERROUND_INVALIDO] {meta['odds_detail']}"
    elif meta["odds_status"] == "SIN_CUOTAS_SOFASCORE":
        override_audit_status = "REAUDITAR"
        override_calidad = "REAUDITAR"
        override_match_detail = "[SIN_CUOTAS_SOFASCORE] No se obtuvieron cuotas 1X2 de referencia en SofaScore Odds."

    # Regla anti-silencio: si faltó AI match forecast, marcar REAUDITAR con el motivo exacto
    if not diagnostic["sofascore_ai_found"] and override_audit_status != "REAUDITAR":
        override_audit_status = "REAUDITAR"
        override_calidad = "REAUDITAR"
        override_match_detail = "[SIN_IA_SOFASCORE] No se renderizó AI match forecast / Full-time win probability en SofaScore."

    short_months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    now = dt.datetime.now()
    date_tag = f"{now.day} {short_months[now.month - 1]}, {now.strftime('%H:%M')}"
    detail = save_audit_pass(
        raw,
        match_id=match_id,
        pass_label=f"{reason_tag} · {date_tag}",
        force_match_status="MATCH_CONFIRMADO",
        override_audit_status=override_audit_status,
        override_calidad=override_calidad,
        override_match_detail=override_match_detail,
    )
    return detail, diagnostic


async def fetch_settlement_stats_cdp(date_str: str) -> Dict[str, Any]:
    """Liquidación desde SofaScore en la pestaña única reciclada solo para PENDIENTE_CIERRE con pick."""
    matches = list_matches_by_date(date_str)
    targets = [
        m
        for m in matches
        if m.get("pick_usuario") and m.get("estado_liquidacion") == "PENDIENTE_CIERRE"
    ]
    if not targets:
        return {"ok": True, "checked": 0, "updated": 0, "message": "Sin picks pendientes de liquidación."}

    updated = 0
    for m in targets:
        mid = m["id"]
        home = m["equipo_local"]
        away = m["equipo_visita"]
        resolved = await _resolve_sofascore_event_cdp(mid, home, away, date_str)
        if resolved.get("antibot"):
            return {"ok": False, "antibot": True, "checked": len(targets), "updated": updated, "message": resolved.get("error")}
        if not resolved.get("ok"):
            continue
        ev_id = str(resolved["event_id"])
        js = f"""
        (async () => {{
          const opts = {{ credentials: 'include' }};
          const evR = await fetch('https://www.sofascore.com/api/v1/event/{ev_id}', opts);
          const evD = evR.ok ? await evR.json() : null;
          const stR = await fetch('https://www.sofascore.com/api/v1/event/{ev_id}/statistics', opts);
          const stD = stR.ok ? await stR.json() : null;
          return {{ event: evD ? evD.event : null, stats: stD }};
        }})()
        """
        res = await cdp_browser.run_tab_script(
            f"https://www.sofascore.com/event/{ev_id}",
            js,
            wait_s=1.5,
            timeout_s=20.0,
            navigate=True,
        )
        if not res.get("ok") or not isinstance(res.get("value"), dict):
            continue
        ev = res["value"].get("event") or {}
        st_type = str((ev.get("status") or {}).get("type") or "").lower()
        hs = (ev.get("homeScore") or {}).get("current")
        as_ = (ev.get("awayScore") or {}).get("current")
        score = f"{hs}-{as_}" if hs is not None and as_ is not None else None
        estado_p = "FINALIZADO" if st_type == "finished" else ("EN VIVO" if st_type == "inprogress" else None)

        corners_total: Optional[int] = None
        cards_total: Optional[int] = None
        all_periods = ((res["value"].get("stats") or {}).get("statistics") or [])
        all_block = next((p for p in all_periods if str(p.get("period") or "").upper() == "ALL"), None)
        if all_block:
            yellow_sum = 0
            red_sum = 0
            found_card = False
            for grp in all_block.get("groups") or []:
                for item in grp.get("statisticsItems") or []:
                    key = str(item.get("key") or item.get("name") or "").lower()
                    hv = item.get("homeValue")
                    av = item.get("awayValue")
                    if hv is None or av is None:
                        continue
                    try:
                        h_num, a_num = int(float(hv)), int(float(av))
                    except (TypeError, ValueError):
                        continue
                    if "corner" in key:
                        corners_total = h_num + a_num
                    elif "yellow" in key and "red" not in key:
                        yellow_sum += h_num + a_num
                        found_card = True
                    elif "red" in key:
                        red_sum += h_num + a_num
                        found_card = True
            if found_card:
                cards_total = yellow_sum + red_sum

        if score or estado_p or corners_total is not None or cards_total is not None:
            update_settlement_stats(
                mid,
                marcador_final=score,
                corners_finales=corners_total,
                tarjetas_finales=cards_total,
                estado_partido=estado_p,
            )
            updated += 1

    return {
        "ok": True,
        "checked": len(targets),
        "updated": updated,
        "message": f"Verificados {len(targets)} partido(s) con pick en SofaScore ({updated} actualizados).",
    }
