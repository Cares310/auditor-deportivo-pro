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
from matcher import load_aliases, match_pair, normalize_name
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
    """Convierte cuota fraccional SofaScore ('5/4') o decimal a decimal."""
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
    try:
        f = float(s.replace(",", "."))
        return round(f, 2) if 1.01 <= f <= 60.0 else None
    except ValueError:
        return None


def _parse_ai_text(text: str) -> Dict[str, Any]:
    """Parsea el texto visible de la pestaña 'Análisis con IA' de SofaScore Pro (ES/EN)."""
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

    # 1) Probabilidad 1X2: buscar ventana tras encabezado ES/EN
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

    # 2) BTTS IA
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

    # 3) Goles totales (Menos de 1.5, Menos de 2.5, Más de 2.5, Más de 3.5)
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

    # 4) Estimados IA (tarjetas amarillas y córners)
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
        r"(?:total de tiros de esquina|total corners|c[óo]rners esperados)[^\d]{0,20}(\d{1,2}(?:[.,]\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if m_corners:
        try:
            out["estimados_ia"]["corners_totales"] = float(m_corners.group(1).replace(",", "."))
            out["found_ai"] = True
        except ValueError:
            pass

    # 5) Resumen IA (ES/EN)
    m_res = re.search(
        r"(?:previsi[óo]n del partido de la ia|ai match forecast|ai match preview)\s*(?:generado[^\n]*|generated[^\n]*)?\n+(.{40,650})",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m_res:
        cleaned = re.sub(r"\s+", " ", m_res.group(1)).strip()
        # Cortar si entra en tabla de métricas
        cleaned = re.split(r"(?:TOTAL|Ganador|Total de tarjetas|Both teams)", cleaned, maxsplit=1)[0].strip()
        if len(cleaned) >= 35:
            out["resumen_ia"] = cleaned[:500]
            out["found_ai"] = True

    return out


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
            # Preserva intactos los partidos ya LISTO (regla PDF §3.2)
            save_audit_pass(
                existing,
                match_id=mid,
                pass_label="Sync SofaScore CDP",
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
                    "resumen_ia": "Importado desde tu sesión aislada de SofaScore en estado PENDIENTE. Pulsa Auditar todos o Re-auditar.",
                },
                stats={"global_stats": {"gf_local": 1.35, "gc_local": 1.25, "gf_visita": 1.25, "gc_visita": 1.35}},
                triunfobet={"fuente": "Sin cuota (Ingresar TriunfoBet)"},
            )
            save_audit_pass(
                mi,
                match_id=mid,
                pass_label="Cartelera SofaScore",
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
        wait_s=2.0,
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
        msg = events.get("error") if isinstance(events, dict) else "Respuesta inesperada"
        return {"ok": False, "error": f"SofaScore búsqueda falló: {msg}"}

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
        # Fallback por inclusión de token normalizado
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
    """Extrae API autenticada + pestaña visible 'Análisis con IA' de SofaScore Pro."""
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
      // Señal 1 en el DOM (avatar de usuario / ausencia de Sign in) — sin depender de /api/v1/user (HTTP 404)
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
      if (ev && ev.homeTeam && ev.awayTeam && ev.tournament && ev.tournament.uniqueTournament && ev.season) {{
        const utId = ev.tournament.uniqueTournament.id;
        const sId = ev.season.id;
        homeStats = await getJson(`/team/${{ev.homeTeam.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics/overall`);
        awayStats = await getJson(`/team/${{ev.awayTeam.id}}/unique-tournament/${{utId}}/season/${{sId}}/statistics/overall`);
      }}

      // Intentar abrir la pestaña 'Análisis con IA' / 'AI Insights' visible en SofaScore Pro
      // con scroll vertical automatizado (tramo superior e inferior, cero ratón físico)
      let aiClicked = false;
      let aiText = '';
      let lineupDomStatus = '';
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const findTab = (regex) => {{
        const candidates = Array.from(document.querySelectorAll('a, button, [role="tab"], div'));
        return candidates.find(el => {{
          const t = (el.innerText || '').trim();
          if (!t || t.length > 40) return false;
          if (!el.offsetParent) return false;
          return regex.test(t);
        }});
      }};
      try {{
        const tabEl = findTab(/^(an[áa]lisis con ia|ai insights|ai analysis|previsi[óo]n ia|sofascore ai)$/i)
          || findTab(/an[áa]lisis con ia|ai insights/i);
        if (tabEl) {{
          tabEl.click();
          aiClicked = true;
          // Espera dinámica hasta 20s a que desaparezcan skeletons y aparezca AI match forecast / win probability
          const aiDeadline = Date.now() + 20000;
          while (Date.now() < aiDeadline) {{
            const bodyLow = ((document.body && document.body.innerText) ? document.body.innerText : '').toLowerCase();
            const hasSkeleton = Boolean(document.querySelector('[role="progressbar"], [aria-busy="true"], [class*="skeleton" i]'));
            const hasForecast = bodyLow.includes('ai match forecast') || bodyLow.includes('full-time win probability')
              || bodyLow.includes('previsión del partido de la ia') || bodyLow.includes('prevision del partido de la ia')
              || bodyLow.includes('probabilidad de victoria');
            if (hasForecast && !hasSkeleton) break;
            await sleep(350);
          }}
          // Colchón extra de estabilidad de 4s antes de leer
          await sleep(4000);
        }}
        // Scroll lento y progresivo por tramos (~65% de viewport) con pausas fijas de 2s
        const chunks = [];
        chunks.push((document.body && document.body.innerText) ? document.body.innerText.slice(0, 12000) : '');
        const stepH = Math.max(400, Math.round((window.innerHeight || 800) * 0.65));
        const maxH = Math.max(document.body ? document.body.scrollHeight : 0, stepH * 2);
        let steps = 0;
        for (let y = stepH; y < maxH && steps < 5; y += stepH, steps++) {{
          window.scrollTo(0, y);
          await sleep(2000);
          chunks.push((document.body && document.body.innerText) ? document.body.innerText.slice(0, 12000) : '');
        }}
        window.scrollTo(0, 0);
        aiText = chunks.reduce((best, cur) => (cur.length >= best.length ? cur : best), '');

        // Cambiar a pestaña Alineaciones para confirmar etiquetas POSIBLES / CONFIRMADAS en el DOM
        const luTab = findTab(/^(alineaciones|lineups)$/i);
        if (luTab) {{
          luTab.click();
          await sleep(2000);
          const luTxt = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 3500).toLowerCase() : '';
          if (luTxt.includes('confirmada') || luTxt.includes('confirmed')) lineupDomStatus = 'CONFIRMADAS';
          else if (luTxt.includes('posible') || luTxt.includes('probable') || luTxt.includes('predicted')) lineupDomStatus = 'POSIBLES';
        }}
      }} catch (e) {{
        aiText = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 8000) : '';
      }}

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
        homeStats,
        awayStats,
        aiClicked,
        aiText,
        pageUrl: location.href,
      }};
    }})()
    """
    anchor_js = (
        "const t = (document.body && document.body.innerText) ? document.body.innerText.toLowerCase() : ''; "
        "return t.includes('alineaciones') || t.includes('lineups') || t.includes('análisis con ia') "
        "|| t.includes('ai insights') || t.includes('detalles') || t.includes('details') || t.length > 400;"
    )
    res = await cdp_browser.wait_and_eval_4phase(
        url,
        anchor_js=anchor_js,
        extract_js=js,
        timeout_s=20.0,
        quiet_ms=1300,
        cushion_s=4.0,
        extract_timeout_s=90.0,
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
        # Verificación obligatoria de sesión PRO en el DOM (Señal 1: avatar/Sign in + Señal 2: sello Sofascore Pro / AI match forecast)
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


DEFAULT_TRIUNFOBET_URL = "https://triunfobet.com/altenar#/sport/66"


async def extract_triunfobet_odds_cdp(
    home_team: str,
    away_team: str,
    triunfobet_url: str = DEFAULT_TRIUNFOBET_URL,
    kickoff: Optional[str] = None,
    league: Optional[str] = None,
) -> Dict[str, Any]:
    """Navega directo a TriunfoBet Altenar (sport/66), busca con aliases.json (Shadow DOM + 4 capas) y valida overround."""
    target_url = (triunfobet_url or DEFAULT_TRIUNFOBET_URL).strip()
    if not target_url.startswith("http"):
        target_url = f"https://{target_url}"
    # Nunca quedarse en la portada genérica sin /altenar
    if "triunfobet.com" in target_url.lower() and "/altenar" not in target_url.lower():
        target_url = DEFAULT_TRIUNFOBET_URL

    q_home = normalize_name(home_team) or home_team
    q_away = normalize_name(away_team) or away_team
    aliases = load_aliases()
    home_alias_tokens = [k for k, v in aliases.items() if normalize_name(v) == q_home]
    away_alias_tokens = [k for k, v in aliases.items() if normalize_name(v) == q_away]
    search_terms: List[str] = []
    for t in [home_team, q_home, *home_alias_tokens, away_team, q_away, *away_alias_tokens]:
        tok = (t or "").strip()
        if tok and tok not in search_terms:
            search_terms.append(tok)

    payload_json = json.dumps(
        {
            "home": home_team,
            "away": away_team,
            "qHome": q_home,
            "qAway": q_away,
            "homeAliases": home_alias_tokens,
            "awayAliases": away_alias_tokens,
            "searchTerms": search_terms[:6],
        },
        ensure_ascii=False,
    )

    js = f"""
    (async () => {{
      const cfg = {payload_json};
      const norm = (s) => (s || '').toLowerCase()
        .normalize('NFD').replace(/[\\u0300-\\u036f]/g, '')
        .replace(/[^a-z0-9\\s]/g, ' ').replace(/\\s+/g, ' ').trim();
      const homeTokens = Array.from(new Set([
        ...norm(cfg.qHome).split(' '),
        ...(cfg.homeAliases || []).flatMap(a => norm(a).split(' ')),
      ])).filter(t => t.length >= 3);
      const awayTokens = Array.from(new Set([
        ...norm(cfg.qAway).split(' '),
        ...(cfg.awayAliases || []).flatMap(a => norm(a).split(' ')),
      ])).filter(t => t.length >= 3);

      const getDocs = () => {{
        const docs = [document];
        let crossOriginIframes = 0;
        for (const fr of Array.from(document.querySelectorAll('iframe'))) {{
          try {{
            if (fr.contentDocument && fr.contentDocument.body) {{
              docs.push(fr.contentDocument);
            }} else {{
              crossOriginIframes++;
            }}
          }} catch (e) {{
            crossOriginIframes++;
          }}
        }}
        return {{ docs, crossOriginIframes }};
      }};

      // Recorrido profundo incluyendo Shadow DOM abierto (Altenar) e iframes mismo origen
      const collectRoots = (root, out = []) => {{
        if (!root) return out;
        out.push(root);
        let all = [];
        try {{ all = root.querySelectorAll('*'); }} catch (e) {{ return out; }}
        for (const el of all) {{
          if (el.shadowRoot) collectRoots(el.shadowRoot, out);
        }}
        return out;
      }};

      const queryAllDeep = (curDocs, selector) => {{
        const hits = [];
        for (const doc of curDocs) {{
          const roots = collectRoots(doc, []);
          for (const r of roots) {{
            try {{
              for (const el of r.querySelectorAll(selector)) hits.push(el);
            }} catch (e) {{}}
          }}
        }}
        return hits;
      }};

      const getDeepText = (curDocs) => {{
        const parts = [];
        for (const doc of curDocs) {{
          if (doc.body && doc.body.innerText) parts.push(doc.body.innerText);
          const roots = collectRoots(doc, []);
          for (const r of roots) {{
            if (r !== doc && r.textContent) parts.push(r.textContent);
          }}
        }}
        return parts.join('\\n').slice(0, 32000);
      }};

      const setReactInput = (el, value) => {{
        const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
        if (proto && proto.set) proto.set.call(el, value);
        else el.value = value;
        el.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }}));
        el.dispatchEvent(new Event('change', {{ bubbles: true, composed: true }}));
        el.dispatchEvent(new KeyboardEvent('keydown', {{ key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true, composed: true }}));
        el.dispatchEvent(new KeyboardEvent('keyup', {{ key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true, composed: true }}));
      }};

      const fireClick = (el) => {{
        if (!el) return;
        el.dispatchEvent(new MouseEvent('mousedown', {{ bubbles: true, composed: true }}));
        el.dispatchEvent(new MouseEvent('mouseup', {{ bubbles: true, composed: true }}));
        el.dispatchEvent(new MouseEvent('click', {{ bubbles: true, composed: true }}));
      }};

      const matchTextHasPair = (t) => {{
        const n = norm(t);
        if (!n) return false;
        const okH = homeTokens.length ? homeTokens.some(tok => n.includes(tok)) : n.includes(norm(cfg.home));
        const okA = awayTokens.length ? awayTokens.some(tok => n.includes(tok)) : n.includes(norm(cfg.away));
        return okH && okA;
      }};

      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const waitNoSpin = async (maxMs = 3000) => {{
        const dl = Date.now() + maxMs;
        while (Date.now() < dl) {{
          const spin = document.querySelector('[role="progressbar"], [aria-busy="true"], [class*="spinner" i], [class*="skeleton" i]');
          if (!spin || !spin.offsetParent) break;
          await sleep(200);
        }}
      }};
      const hasToken = (n, tokens) => tokens.some(tok => n.includes(tok));
      let {{ docs, crossOriginIframes }} = getDocs();
      const candidates = [];

      // Si ya estamos viendo el partido directamente, saltar búsqueda
      let clickedEvent = false;
      const tryClickEvent = (curDocs) => {{
        // 1) Ruta exacta Altenar: EventBoxRoot -> CompetitorName -> click en CompetitorsWrapper
        const boxes = queryAllDeep(curDocs, '[class*="EventBoxRoot"]');
        for (const box of boxes) {{
          const tx = (box.innerText || box.textContent || '').trim().replace(/\\s+/g, ' ');
          const names = Array.from(box.querySelectorAll('[class*="CompetitorName"]'))
            .map(e => (e.innerText || e.textContent || '').trim())
            .filter(Boolean);
          const pairLabel = names.length >= 2 ? `${{names[0]}} vs ${{names[1]}}` : tx;
          const n = norm(pairLabel);
          const okH = hasToken(n, homeTokens);
          const okA = hasToken(n, awayTokens);
          if (okH && okA) {{
            const target = box.querySelector('[class*="CompetitorsWrapper"], [class*="EventBoxContainerBase"]') || box;
            fireClick(target);
            return pairLabel.slice(0, 120);
          }} else if ((okH || okA) && candidates.length < 8) {{
            if (!candidates.includes(pairLabel.slice(0, 100))) candidates.push(pairLabel.slice(0, 100));
          }}
        }}
        // 2) Fallback genérico
        const nodes = queryAllDeep(curDocs, 'a, button, [role="button"], [role="link"]');
        const hits = [];
        for (const el of nodes) {{
          if (!el.offsetParent && el.getBoundingClientRect().width === 0) continue;
          const tx = (el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' ');
          if (tx.length < 6 || tx.length > 140) continue;
          const n = norm(tx);
          if (hasToken(n, homeTokens) && hasToken(n, awayTokens)) {{
            hits.push({{ el, tx }});
          }}
        }}
        hits.sort((a, b) => a.tx.length - b.tx.length);
        if (hits.length > 0) {{
          fireClick(hits[0].el);
          return hits[0].tx.slice(0, 120);
        }}
        return null;
      }};

      let clickedLabel = tryClickEvent(docs);
      if (!clickedLabel) {{
        // Priorizar placeholder exacto de TriunfoBet Altenar ("ingrese el nombre del equipo o de la liga")
        const findSearchInput = (curDocs) => {{
          const prioritized = [
            'input[placeholder*="equipo o del campeonato" i]',
            'input[placeholder*="ingrese el nombre del equipo" i]',
            'input[placeholder*="equipo o de la liga" i]',
            'input[type="search"]',
            'input[placeholder*="buscar" i]',
            'input[placeholder*="search" i]',
            'input[placeholder*="equipo" i]',
            '[class*="search" i] input',
          ];
          for (const sel of prioritized) {{
            const list = queryAllDeep(curDocs, sel);
            const vis = list.find(el => el.offsetParent || el.getBoundingClientRect().width > 0);
            if (vis) return vis;
            if (list.length > 0) return list[0];
          }}
          return null;
        }};
        let searchInput = findSearchInput(docs);
        if (!searchInput) {{
          const btns = queryAllDeep(docs, 'button, [role="button"], a');
          const sBtn = btns.find(el => {{
            if (!el.offsetParent && el.getBoundingClientRect().width === 0) return false;
            const lbl = ((el.getAttribute('aria-label') || '') + ' ' + (el.className || '') + ' ' + (el.innerText || '')).toLowerCase();
            return lbl.includes('buscar') || lbl.includes('search');
          }});
          if (sBtn) {{
            sBtn.click();
            await sleep(700);
            await waitNoSpin(2000);
          }}
          ({{ docs, crossOriginIframes }} = getDocs());
          searchInput = findSearchInput(docs);
        }}

        if (searchInput) {{
          for (const q of (cfg.searchTerms || [homeTokens[0] || cfg.home, awayTokens[0] || cfg.away]).slice(0, 4)) {{
            searchInput.focus();
            setReactInput(searchInput, q);
            await sleep(900);
            await waitNoSpin(2600);
            ({{ docs, crossOriginIframes }} = getDocs());
            clickedLabel = tryClickEvent(docs);
            if (clickedLabel) break;
          }}
        }}
      }}

      if (clickedLabel) {{
        clickedEvent = true;
        // Esperar hasta 75s tras abrir el partido a que cargue /event/{id} y rendericen los mercados reales
        const postDeadline = Date.now() + 75000;
        let marketReady = false;
        while (Date.now() < postDeadline) {{
          ({{ docs, crossOriginIframes }} = getDocs());
          if (location.href.includes('/event/')) {{
            const txtCheck = getDeepText(docs).toLowerCase();
            const hasMarketAnchor = txtCheck.includes('1x2') || txtCheck.includes('total de goles') || txtCheck.includes('doble oportunidad');
            const hasNumericOdds = /[+-]\\d{{3,4}}|\\b[1-9]\\d?[.,]\\d{{2}}\\b/.test(txtCheck);
            const hasSpin = Boolean(queryAllDeep(docs, '[role="progressbar"], [aria-busy="true"], [class*="skeleton" i]').find(e => e.offsetParent));
            if (hasMarketAnchor && hasNumericOdds && !hasSpin) {{
              marketReady = true;
              break;
            }}
          }}
          await sleep(500);
        }}
        if (!marketReady) {{
          return {{
            pageUrl: location.href,
            pageTitle: document.title || '',
            crossOriginIframes,
            clickedEvent: true,
            clickedLabel,
            candidates,
            timedOutAfterOpen: true,
            has1x2: false,
            odds_1x2: [],
          }};
        }}
        // Colchón de estabilidad de 4s antes de scrollear y leer mercados
        await sleep(4000);
        // Scroll lento y progresivo por tramos (~60% viewport) con pausa fija de 2s por tramo
        const stepH = Math.max(400, Math.round((window.innerHeight || 800) * 0.6));
        const maxH = Math.max(document.body ? document.body.scrollHeight : 0, stepH * 3);
        let steps = 0;
        for (let y = stepH; y < maxH && steps < 4; y += stepH, steps++) {{
          window.scrollTo(0, y);
          await sleep(2000);
        }}
        window.scrollTo(0, 0);
        await sleep(600);
        ({{ docs, crossOriginIframes }} = getDocs());
      }}

      // Parser dual: cuotas Americanas (+320 / -175) y Decimales (1.57)
      const parseOddToken = (s) => {{
        const t = String(s || '').trim().replace(',', '.');
        if (/^[+-]\\d{{3,4}}$/.test(t)) {{
          const num = parseFloat(t);
          if (!num) return null;
          const dec = num > 0 ? (1 + num / 100) : (1 + 100 / Math.abs(num));
          return (dec >= 1.01 && dec <= 40.0) ? Math.round(dec * 100) / 100 : null;
        }}
        if (/^[1-9]\\d?\\.\\d{{2}}$/.test(t)) {{
          const dec = parseFloat(t);
          return (dec >= 1.01 && dec <= 40.0) ? Math.round(dec * 100) / 100 : null;
        }}
        return null;
      }};

      const getLeafStream = (curDocs) => {{
        const items = [];
        for (const doc of curDocs) {{
          const roots = collectRoots(doc, []);
          const targetRoots = roots.length > 1 ? roots.filter(r => r !== doc) : roots;
          for (const r of targetRoots) {{
            for (const el of r.querySelectorAll('*')) {{
              if (el.children.length === 0) {{
                const tx = (el.innerText || el.textContent || '').trim();
                if (tx) items.push(tx);
              }}
            }}
          }}
        }}
        return items;
      }};

      let leaf = getLeafStream(docs);

      // Si el acordeón 'Ambos equipos marcan' está colapsado, expandirlo con composed: true
      const tryExpandBtts = () => {{
        const idxB = leaf.findIndex(x => /^ambos equipos marcan$/i.test(x));
        if (idxB < 0) return false;
        const win = leaf.slice(idxB + 1, idxB + 10);
        const oddsInWin = win.map(parseOddToken).filter(v => v !== null);
        if (oddsInWin.length >= 2) return false;
        const hdrs = queryAllDeep(docs, 'div, span, button, p');
        const target = hdrs.find(el => el.children.length <= 2 && /^ambos equipos marcan$/i.test((el.innerText || el.textContent || '').trim()));
        if (target) {{
          fireClick(target);
          return true;
        }}
        return false;
      }};
      if (tryExpandBtts()) {{
        await sleep(800);
        ({{ docs, crossOriginIframes }} = getDocs());
        leaf = getLeafStream(docs);
      }}

      const collectOddsAfter = (startIdx, count, maxScan = 16) => {{
        const found = [];
        for (let i = startIdx; i < Math.min(leaf.length, startIdx + maxScan); i++) {{
          const v = parseOddToken(leaf[i]);
          if (v !== null) found.push(v);
          if (found.length >= count) break;
        }}
        return found;
      }};

      // 1X2: buscar el encabezado ^1x2$ que NO pertenece a CUOTAS MEJORADAS
      let odds1x2 = [];
      for (let i = 0; i < leaf.length; i++) {{
        if (/^(1x2|resultado del partido|tiempo completo|ganador del partido|match result)$/i.test(leaf[i])) {{
          const prevWindow = leaf.slice(Math.max(0, i - 4), i).join(' ').toUpperCase();
          if (prevWindow.includes('CUOTAS MEJORADAS') || prevWindow.includes('BOOST')) continue;
          const next3 = collectOddsAfter(i + 1, 3, 14);
          if (next3.length === 3) {{
            odds1x2 = next3;
            break;
          }}
        }}
      }}

      // Doble oportunidad
      let oddsDC = [];
      const dcIdx = leaf.findIndex(x => /^(doble oportunidad|double chance)$/i.test(x));
      if (dcIdx >= 0) {{
        const next3 = collectOddsAfter(dcIdx + 1, 3, 14);
        if (next3.length === 3) oddsDC = next3;
      }}

      // BTTS (Ambos equipos marcan) — evitar coincidencias dentro de CUOTAS MEJORADAS
      let oddsBtts = [];
      for (let i = 0; i < leaf.length; i++) {{
        if (/^(ambos equipos marcan|ambos equipos anotan|both teams to score)$/i.test(leaf[i])) {{
          const prevW = leaf.slice(Math.max(0, i - 4), i).join(' ').toUpperCase();
          if (prevW.includes('CUOTAS MEJORADAS') || prevW.includes('BOOST')) continue;
          const slice = leaf.slice(i + 1, i + 10);
          const hasYesNo = slice.some(x => /^(s[ií]|yes|no)$/i.test(x));
          const next2 = collectOddsAfter(i + 1, 2, 10);
          if (next2.length === 2 && (hasYesNo || slice.length >= 2)) {{
            oddsBtts = next2;
            break;
          }}
        }}
      }}

      // Total de goles (O/U 1.5, 2.5, 3.5)
      const golesOU = {{}};
      for (let i = 0; i < leaf.length; i++) {{
        const mOv = /^(?:m[áa]s de|over)\\s*(1\\.5|2\\.5|3\\.5)$/i.exec(leaf[i]);
        if (mOv) {{
          const line = mOv[1];
          const ov = parseOddToken(leaf[i + 1]);
          const mUn = /^(?:menos de|under)\\s*(1\\.5|2\\.5|3\\.5)$/i.exec(leaf[i + 2] || '');
          const un = (mUn && mUn[1] === line) ? parseOddToken(leaf[i + 3]) : null;
          if (ov !== null && un !== null && !golesOU[line]) {{
            golesOU[line] = [ov, un];
          }}
        }}
      }}

      // Corners y Tarjetas O/U si aparecen visibles
      const cornersOU = {{}};
      const tarjetasOU = {{}};
      const allText = leaf.join('\\n').slice(0, 28000);
      const loginWall = /iniciar sesi[óo]n|log\\s*in|ingresar a tu cuenta/i.test(allText) && !clickedEvent && odds1x2.length < 3;

      return {{
        pageUrl: location.href,
        pageTitle: document.title || '',
        crossOriginIframes,
        clickedEvent,
        clickedLabel,
        candidates,
        loginWall,
        has1x2: odds1x2.length === 3,
        odds_1x2: odds1x2,
        doble_oportunidad: oddsDC,
        btts: oddsBtts,
        goles_ou: golesOU,
        corners_ou: cornersOU,
        tarjetas_ou: tarjetasOU,
        textPreview: leaf.slice(0, 40).join(' | ').slice(0, 320),
      }};
    }})()
    """

    anchor_js = (
        "const walkText = (root) => { let t = ''; if (!root) return t; "
        "if (root.innerText) t += root.innerText; "
        "for (const el of (root.querySelectorAll ? root.querySelectorAll('*') : [])) { "
        "if (el.shadowRoot) t += ' ' + walkText(el.shadowRoot); } return t; }; "
        "const walkInput = (root) => { if (!root || !root.querySelector) return false; "
        "if (root.querySelector('input[placeholder*=\"equipo o del campeonato\" i], input[placeholder*=\"equipo o de la liga\" i], input[placeholder*=\"ingrese el nombre\" i], input[type=\"search\"], input[placeholder*=\"buscar\" i]')) return true; "
        "for (const el of root.querySelectorAll('*')) { if (el.shadowRoot && walkInput(el.shadowRoot)) return true; } return false; }; "
        "const txt = walkText(document); "
        "const hasSearch = walkInput(document); "
        "const hasOdds = /\\b[1-9]\\d?[.,]\\d{2}\\b/.test(txt); "
        "const hasIframe = document.querySelectorAll('iframe').length > 0; "
        "return hasSearch || hasOdds || hasIframe || txt.trim().length > 250;"
    )
    res = await cdp_browser.wait_and_eval_4phase(
        target_url,
        anchor_js=anchor_js,
        extract_js=js,
        timeout_s=75.0,
        quiet_ms=1300,
        cushion_s=4.0,
        extract_timeout_s=180.0,
    )
    if not res.get("ok"):
        return {
            "ok": False,
            "antibot": bool(res.get("antibot")),
            "timeout": bool(res.get("timeout")),
            "triunfobet_status": (
                "PAUSADO_ANTIBOT"
                if res.get("antibot")
                else ("TIMEOUT_CARGA" if res.get("timeout") else "ERROR_CDP")
            ),
            "triunfobet_detail": res.get("error") or "No se pudo abrir TriunfoBet.",
        }

    val = res.get("value") or {}
    if not isinstance(val, dict):
        return {
            "ok": False,
            "triunfobet_status": "RESPUESTA_INVALIDA",
            "triunfobet_detail": "Respuesta inesperada del DOM de TriunfoBet.",
        }

    if val.get("timedOutAfterOpen"):
        return {
            "ok": False,
            "timeout": True,
            "triunfobet_status": "TIMEOUT_CARGA",
            "triunfobet_detail": "Timeout en TriunfoBet tras 75s esperando mercados después de abrir el partido.",
            "page_title": val.get("pageTitle"),
        }

    # Validar emparejamiento 4 capas en Python (incluye nombres cortos de Altenar ej. 'Swansea' -> 'Swansea City')
    clicked_label = str(val.get("clickedLabel") or "").strip()
    if clicked_label:
        mp = match_pair(home_team, away_team, clicked_label, kickoff, league)
        if mp["status"] == "REVISAR_MATCH":
            parts = re.split(r"\s+vs\.?\s+", clicked_label, flags=re.IGNORECASE)
            short_ok = False
            if len(parts) == 2:
                nh_s, na_s = normalize_name(home_team), normalize_name(away_team)
                nh_o, na_o = normalize_name(parts[0]), normalize_name(parts[1])
                ok_h = (nh_o == nh_s) or (len(nh_o) >= 5 and nh_s.split(" ")[0] == nh_o)
                ok_a = (na_o == na_s) or (len(na_o) >= 5 and na_s.split(" ")[0] == na_o)
                short_ok = ok_h and ok_a
            if not short_ok:
                return {
                    "ok": False,
                    "triunfobet_status": "REVISAR_MATCH",
                    "candidate_name": clicked_label,
                    "triunfobet_detail": f"Emparejamiento ambiguo en TriunfoBet: {mp['reason']}",
                    "page_title": val.get("pageTitle"),
                }

    extracted: Dict[str, Any] = {}
    if val.get("has1x2") and len(val.get("odds_1x2") or []) == 3:
        o1, ox, o2 = [round(float(x), 2) for x in val["odds_1x2"][:3]]
        extracted["1x2"] = {"1": o1, "X": ox, "2": o2}
    if len(val.get("doble_oportunidad") or []) == 3:
        d1x, d12, dx2 = [round(float(x), 2) for x in val["doble_oportunidad"][:3]]
        extracted["doble_oportunidad"] = {"1X": d1x, "12": d12, "X2": dx2}
    if len(val.get("btts") or []) == 2:
        bs, bn = [round(float(x), 2) for x in val["btts"][:2]]
        extracted["btts"] = {"Si": bs, "No": bn}
    if isinstance(val.get("goles_ou"), dict) and val["goles_ou"]:
        extracted["goles_ou"] = {k: (float(v[0]), float(v[1])) for k, v in val["goles_ou"].items() if len(v) == 2}
    if isinstance(val.get("corners_ou"), dict) and val["corners_ou"]:
        extracted["corners_ou"] = {k: (float(v[0]), float(v[1])) for k, v in val["corners_ou"].items() if len(v) == 2}
    if isinstance(val.get("tarjetas_ou"), dict) and val["tarjetas_ou"]:
        extracted["tarjetas_ou"] = {k: (float(v[0]), float(v[1])) for k, v in val["tarjetas_ou"].items() if len(v) == 2}

    if extracted.get("1x2"):
        # Validación aritmética obligatoria de Overround (PDF Paso C: 1.01 a 1.25)
        o_vals = list(extracted["1x2"].values())
        overround = sum(1.0 / v for v in o_vals if v > 1.0)
        if not (1.01 <= overround <= 1.25):
            return {
                "ok": False,
                "triunfobet_status": "OVERROUND_INVALIDO",
                "triunfobet_detail": f"Overround 1X2 fuera de rango ({overround:.3f}; esperado 1.01–1.25). Cuotas descartadas: {extracted['1x2']}.",
                "page_title": val.get("pageTitle"),
            }
        return {
            "ok": True,
            "odds": extracted,
            "overround": round(overround, 4),
            "triunfobet_status": "OK",
            "triunfobet_detail": f"Cuotas reales extraídas de TriunfoBet (1X2: {extracted['1x2']['1']}/{extracted['1x2']['X']}/{extracted['1x2']['2']} · OV {overround:.3f}).",
            "page_title": val.get("pageTitle"),
            "cross_origin_iframes_count": val.get("crossOriginIframes", 0),
        }

    cands = [str(c) for c in (val.get("candidates") or []) if c]
    if not val.get("clickedEvent") and cands:
        return {
            "ok": False,
            "triunfobet_status": "REVISAR_MATCH",
            "candidate_name": cands[0],
            "triunfobet_detail": f"Coincidencia parcial/ambigua en TriunfoBet ('{cands[0]}'). Enlázalo en Excepciones con aliases.json.",
            "page_title": val.get("pageTitle"),
        }

    if val.get("crossOriginIframes", 0) > 0:
        detail = (
            f"TriunfoBet usa {val['crossOriginIframes']} iframe(s) de otro dominio que impiden leer cuotas automáticamente. "
            "Usa 'Cargar Cuotas TriunfoBet' en la ficha o sube captura."
        )
        status = "IFRAME_CROSS_ORIGIN"
    elif not val.get("clickedEvent"):
        detail = (
            f"No se encontró '{home_team} vs {away_team}' en la búsqueda visible de TriunfoBet "
            f"(título: '{val.get('pageTitle') or 'sin título'}'). Abre la sección Deportes o carga las cuotas manualmente."
        )
        status = "EVENTO_NO_ENCONTRADO"
    elif val.get("loginWall"):
        detail = "TriunfoBet mostró aviso de inicio de sesión. Inicia sesión en la ventana aislada."
        status = "REQUIERE_LOGIN"
    else:
        detail = "Se abrió la página en TriunfoBet, pero no se detectó bloque 1X2 completo."
        status = "CUOTAS_INCOMPLETAS"

    return {
        "ok": False,
        "triunfobet_status": status,
        "triunfobet_detail": detail,
        "page_title": val.get("pageTitle"),
        "cross_origin_iframes_count": val.get("crossOriginIframes", 0),
    }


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


def _extract_odds_fallback_probs(odds_payload: Any) -> Optional[Dict[str, float]]:
    if not isinstance(odds_payload, dict):
        return None
    markets = odds_payload.get("markets") or []
    m1x2 = next((m for m in markets if str(m.get("marketName") or "").lower() in ("full time", "1x2", "match winner")), None)
    if not m1x2:
        return None
    choices = m1x2.get("choices") or []
    raw: Dict[str, float] = {}
    for ch in choices:
        name = str(ch.get("name") or "").strip().upper()
        dec = _frac_to_dec(ch.get("fractionalValue") or ch.get("initialFractionalValue"))
        if dec and name in ("1", "X", "2"):
            raw[name] = 1.0 / dec
    if len(raw) == 3:
        s = sum(raw.values())
        if s > 0:
            return {k: round(v / s, 4) for k, v in raw.items()}
    return None


def _parse_form_list(form_list: Any) -> Tuple[str, List[str]]:
    if not isinstance(form_list, list) or not form_list:
        return "0V-0E-0D", []
    trans = {"W": "V", "D": "E", "L": "D"}
    mapped = [trans.get(str(x).upper(), "E") for x in form_list]
    v = mapped.count("V")
    e = mapped.count("E")
    d = mapped.count("D")
    return f"{v}V-{e}E-{d}D", mapped[-5:]


async def audit_match_sofascore_triunfobet_cdp(
    match_id: str,
    triunfobet_url: str = DEFAULT_TRIUNFOBET_URL,
    reason_tag: str = "CDP SofaScore Pro + TriunfoBet",
    apply_jitter: bool = False,
    total_events: int = 1,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Orquesta extracción real desde SofaScore Pro IA + TriunfoBet usando 1 pestaña CDP reciclada."""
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
        await cdp_browser.apply_jitter(total_events=total_events)

    # 1) Resolver evento en SofaScore
    resolved = await _resolve_sofascore_event_cdp(match_id, home_team, away_team, match_date)
    if resolved.get("antibot"):
        diagnostic["antibot"] = True
        diagnostic["sofascore_status"] = "PAUSADO_ANTIBOT"
        diagnostic["triunfobet_detail"] = resolved.get("error") or "Reto anti-bot en SofaScore."
        return None, diagnostic

    # 2) Extraer datos reales de SofaScore Pro
    if resolved.get("ok"):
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
            diagnostic["triunfobet_detail"] = sofa_res.get("error") or "Timeout de carga en SofaScore."
            detail = mark_match_reaudit(match_id, diagnostic["triunfobet_detail"], code="TIMEOUT_SOFASCORE")
            return detail, diagnostic

        if sofa_res.get("ok"):
            sdata = sofa_res["data"]
            ev = sdata.get("event") or {}
            if ev.get("homeTeam", {}).get("id"):
                raw.logo_local = f"https://img.sofascore.com/api/v1/team/{ev['homeTeam']['id']}/image"
            if ev.get("awayTeam", {}).get("id"):
                raw.logo_visita = f"https://img.sofascore.com/api/v1/team/{ev['awayTeam']['id']}/image"

            # Estado y marcador si está disponible
            st_raw = str((ev.get("status") or {}).get("type") or "").lower()
            if st_raw == "finished":
                raw.estado_partido = "FINALIZADO"
            if ev.get("homeScore", {}).get("current") is not None and ev.get("awayScore", {}).get("current") is not None:
                raw.marcador_final = f"{ev['homeScore']['current']}-{ev['awayScore']['current']}"

            # Árbitro
            ref = ev.get("referee") or {}
            if ref.get("name"):
                games = int(ref.get("games") or 0)
                yc = float(ref.get("yellowCards") or 0.0)
                rc = float(ref.get("redCards") or 0.0)
                raw.contexto.arbitro = ArbitroInfo(
                    nombre=str(ref["name"]),
                    partidos_temporada=games,
                    amarillas_promedio=round(yc / games, 2) if games > 0 else raw.contexto.arbitro.amarillas_promedio,
                    rojas_promedio=round(rc / games, 2) if games > 0 else raw.contexto.arbitro.rojas_promedio,
                )

            # Alineaciones, bajas clave y jugadores clave con foto real
            lu = sdata.get("lineups") or {}
            home_lu = (lu.get("home") or {}).get("players") or []
            away_lu = (lu.get("away") or {}).get("players") or []
            if lu.get("confirmed") is True:
                lu_estado = "CONFIRMADAS"
            elif home_lu or away_lu:
                lu_estado = "POSIBLES"
            else:
                lu_estado = "NO_DISPONIBLE"

            tit_l = [str((p.get("player") or {}).get("name") or "") for p in home_lu if not p.get("substitute")][:11]
            tit_v = [str((p.get("player") or {}).get("name") or "") for p in away_lu if not p.get("substitute")][:11]
            bajas: List[BajaClave] = []
            for side_key, team_name in (("home", home_team), ("away", away_team)):
                for mp in (lu.get(side_key) or {}).get("missingPlayers") or []:
                    pl_obj = mp.get("player") or {}
                    p_name = str(pl_obj.get("name") or "").strip()
                    if p_name:
                        bajas.append(
                            BajaClave(
                                equipo=team_name,
                                jugador=p_name,
                                rol="ofensiva",
                                motivo=str(mp.get("description") or mp.get("reason") or "Baja"),
                                impacto_alto=True,
                            )
                        )
            if bajas:
                raw.contexto.bajas_clave = bajas

            def _top_players(players_arr: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
                out_p: List[Dict[str, Any]] = []
                for entry in players_arr[:8]:
                    if entry.get("substitute"):
                        continue
                    pl = entry.get("player") or {}
                    pid = pl.get("id")
                    pname = str(pl.get("name") or "").strip()
                    if not pname:
                        continue
                    out_p.append(
                        {
                            "nombre": pname,
                            "posicion": str(pl.get("position") or entry.get("position") or ""),
                            "foto": f"https://img.sofascore.com/api/v1/player/{pid}/image" if pid else None,
                            "goles": (entry.get("statistics") or {}).get("goals") or 0,
                            "asistencias": (entry.get("statistics") or {}).get("goalAssist") or 0,
                        }
                    )
                    if len(out_p) >= 4:
                        break
                return out_p

            key_l = _top_players(home_lu)
            key_v = _top_players(away_lu)
            if key_l:
                raw.sofascore_ia.jugadores_clave_local = key_l
            if key_v:
                raw.sofascore_ia.jugadores_clave_visita = key_v

            raw.alineaciones = LineupSnapshot(
                estado=lu_estado,  # type: ignore[arg-type]
                titulares_local=[x for x in tit_l if x],
                titulares_visita=[x for x in tit_v if x],
                bajas_confirmadas=[b.jugador for b in bajas],
            )

            # Pregame form (tabla y rachas)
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
            if home_pg.get("form"):
                u10, u5 = _parse_form_list(home_pg["form"])
                raw.contexto.racha_local = RachaResumen(ultimos_10=u10, detalle_ultimos_5=u5)  # type: ignore[arg-type]
            if away_pg.get("form"):
                u10, u5 = _parse_form_list(away_pg["form"])
                raw.contexto.racha_visita = RachaResumen(ultimos_10=u10, detalle_ultimos_5=u5)  # type: ignore[arg-type]

            # H2H
            h2h_events = (sdata.get("h2h") or {}).get("events") or []
            h2h_parsed: List[H2HEntry] = []
            for he in h2h_events[:8]:
                ts = he.get("startTimestamp")
                hs = (he.get("homeScore") or {}).get("current")
                as_ = (he.get("awayScore") or {}).get("current")
                if hs is None or as_ is None:
                    continue
                d_obj = dt.datetime.fromtimestamp(int(ts)).date() if ts else None
                h2h_parsed.append(
                    H2HEntry(
                        fecha=d_obj.isoformat() if d_obj else "",
                        anio=d_obj.year if d_obj else None,
                        local=str((he.get("homeTeam") or {}).get("name") or ""),
                        visitante=str((he.get("awayTeam") or {}).get("name") or ""),
                        marcador=f"{hs}-{as_}",
                    )
                )
            if h2h_parsed:
                raw.contexto.h2h = h2h_parsed

            # Estadísticas reales de temporada
            hs_data = sdata.get("homeStats")
            as_data = sdata.get("awayStats")
            gs = raw.stats.global_stats
            gf_l = _stat_avg(hs_data, "goalsScored", gs.gf_local)
            gc_l = _stat_avg(hs_data, "goalsConceded", gs.gc_local)
            gf_v = _stat_avg(as_data, "goalsScored", gs.gf_visita)
            gc_v = _stat_avg(as_data, "goalsConceded", gs.gc_visita)
            if gf_l is not None:
                gs.gf_local = gf_l
            if gc_l is not None:
                gs.gc_local = gc_l
            if gf_v is not None:
                gs.gf_visita = gf_v
            if gc_v is not None:
                gs.gc_visita = gc_v
            gs.corners_local = _stat_avg(hs_data, "corners", gs.corners_local)
            gs.corners_visita = _stat_avg(as_data, "corners", gs.corners_visita)
            gs.tarjetas_local = _stat_avg(hs_data, "yellowCards", gs.tarjetas_local)
            gs.tarjetas_visita = _stat_avg(as_data, "yellowCards", gs.tarjetas_visita)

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

            # IA Pro parseada desde el DOM
            parsed_ai = sdata.get("parsed_ai") or {}
            if parsed_ai.get("prob_1x2"):
                raw.sofascore_ia.prob_1x2 = parsed_ai["prob_1x2"]
                diagnostic["sofascore_ai_found"] = True
            else:
                # Fallback a no-vig de odds SofaScore
                fb_probs = _extract_odds_fallback_probs(sdata.get("odds"))
                if fb_probs:
                    raw.sofascore_ia.prob_1x2 = fb_probs

            if parsed_ai.get("btts_ia"):
                raw.sofascore_ia.btts_ia = BttsIA(**parsed_ai["btts_ia"])
            if parsed_ai.get("goles_prob"):
                raw.sofascore_ia.goles_prob = {
                    **raw.sofascore_ia.goles_prob,
                    **parsed_ai["goles_prob"],
                }
            if parsed_ai.get("estimados_ia"):
                raw.sofascore_ia.estimados_ia = EstimadosIA(
                    tarjetas_amarillas=parsed_ai["estimados_ia"].get("tarjetas_amarillas", raw.sofascore_ia.estimados_ia.tarjetas_amarillas),
                    corners_totales=parsed_ai["estimados_ia"].get("corners_totales", raw.sofascore_ia.estimados_ia.corners_totales),
                )
            if parsed_ai.get("resumen_ia"):
                raw.sofascore_ia.resumen_ia = parsed_ai["resumen_ia"]
            elif not diagnostic["sofascore_ai_found"]:
                raw.sofascore_ia.resumen_ia = (
                    "Datos reales extraídos desde tu sesión de SofaScore (sin bloque 'Análisis con IA' visible en este partido; "
                    "probabilidades derivadas de mercado/estadísticas)."
                )
            diagnostic["sofascore_status"] = "OK_PRO_IA" if diagnostic["sofascore_ai_found"] else "OK_API_SIN_TAB_IA"
        else:
            diagnostic["sofascore_status"] = "ERROR"
    else:
        diagnostic["sofascore_status"] = "NO_ENCONTRADO"

    # 3) Extraer cuotas reales de TriunfoBet en la misma pestaña reciclada (4 capas + overround)
    tb_res = await extract_triunfobet_odds_cdp(
        home_team,
        away_team,
        triunfobet_url=triunfobet_url,
        kickoff=raw.fecha_hora,
        league=raw.liga,
    )
    tb_status = tb_res.get("triunfobet_status") or "ERROR"
    diagnostic["triunfobet_status"] = tb_status
    diagnostic["triunfobet_detail"] = tb_res.get("triunfobet_detail") or ""
    if tb_res.get("antibot"):
        diagnostic["antibot"] = True
        return None, diagnostic

    force_match_status: Optional[str] = None
    override_audit_status: Optional[str] = None
    override_calidad: Optional[str] = None
    override_match_detail: Optional[str] = None

    if tb_res.get("ok") and tb_res.get("odds"):
        odds_new = tb_res["odds"]
        raw.triunfobet.fuente = "Triunfobet"
        if odds_new.get("1x2"):
            raw.triunfobet.odds_1x2 = odds_new["1x2"]
        if odds_new.get("doble_oportunidad"):
            raw.triunfobet.doble_oportunidad = odds_new["doble_oportunidad"]
        if odds_new.get("btts"):
            raw.triunfobet.btts = odds_new["btts"]
        if odds_new.get("goles_ou"):
            raw.triunfobet.goles_ou = odds_new["goles_ou"]
        if odds_new.get("corners_ou"):
            raw.triunfobet.corners_ou = odds_new["corners_ou"]
        if odds_new.get("tarjetas_ou"):
            raw.triunfobet.tarjetas_ou = odds_new["tarjetas_ou"]
        # Regla anti-silencio: si TriunfoBet cargó OK pero faltó AI match forecast en SofaScore, marcar REAUDITAR
        if not diagnostic.get("sofascore_ai_found"):
            override_audit_status = "REAUDITAR"
            override_calidad = "REAUDITAR"
            override_match_detail = "[SIN_IA_SOFASCORE] No se renderizó AI match forecast / Full-time win probability en SofaScore tras 20s."
    elif tb_status == "REVISAR_MATCH":
        force_match_status = "REVISAR_MATCH"
        raw.operator_match_name = tb_res.get("candidate_name") or raw.operator_match_name
        override_audit_status = "REVISAR"
        override_match_detail = diagnostic["triunfobet_detail"]
    else:
        # Regla anti-silencio: cualquier fallo de cuotas críticas en TriunfoBet se marca REAUDITAR con el motivo exacto
        has_manual_tb = (
            str(raw.triunfobet.fuente or "").lower() == "triunfobet"
            and len(raw.triunfobet.odds_1x2 or {}) == 3
        )
        if not has_manual_tb:
            override_audit_status = "REAUDITAR"
            override_calidad = "REAUDITAR"
            override_match_detail = f"[{tb_status}] {diagnostic['triunfobet_detail'] or 'No se obtuvieron cuotas de TriunfoBet tras 75s.'}"
        elif not diagnostic.get("sofascore_ai_found"):
            override_audit_status = "REAUDITAR"
            override_calidad = "REAUDITAR"
            override_match_detail = "[SIN_IA_SOFASCORE] No se renderizó AI match forecast en SofaScore tras 20s."

    short_months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    now = dt.datetime.now()
    date_tag = f"{now.day} {short_months[now.month - 1]}, {now.strftime('%H:%M')}"
    detail = save_audit_pass(
        raw,
        match_id=match_id,
        pass_label=f"{reason_tag} · {date_tag}",
        force_match_status=force_match_status,
        override_audit_status=override_audit_status,
        override_calidad=override_calidad,
        override_match_detail=override_match_detail,
    )
    return detail, diagnostic


async def fetch_settlement_stats_cdp(date_str: str) -> Dict[str, Any]:
    """Sección 3.5: Liquidación desde SofaScore en la pestaña única reciclada solo para PENDIENTE_CIERRE con pick."""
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
