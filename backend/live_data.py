from __future__ import annotations

import datetime as dt
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from database import get_match_raw_input, list_matches_by_date, save_audit_pass
from math_engine import calc_novig_dict, calcular_poisson
from models import MatchInput


LEAGUE_CATALOG: List[Dict[str, str]] = [
    {"tag": "ENG-PL", "country": "Inglaterra", "name": "Premier League", "espn_slug": "eng.1"},
    {"tag": "ENG-CH", "country": "Inglaterra", "name": "Championship", "espn_slug": "eng.2"},
    {"tag": "ENG-FA", "country": "Inglaterra", "name": "FA Cup", "espn_slug": "eng.fa"},
    {"tag": "FRA-L1", "country": "Francia", "name": "Ligue 1", "espn_slug": "fra.1"},
    {"tag": "ITA-SA", "country": "Italia", "name": "Serie A", "espn_slug": "ita.1"},
    {"tag": "ESP-L1", "country": "España", "name": "LaLiga", "espn_slug": "esp.1"},
    {"tag": "POR-L1", "country": "Portugal", "name": "Liga Portugal Betclic", "espn_slug": "por.1"},
    {"tag": "MEX-LMX", "country": "México", "name": "Liga MX", "espn_slug": "mex.1"},
    {"tag": "GER-BL", "country": "Alemania", "name": "Bundesliga", "espn_slug": "ger.1"},
]

LEAGUE_BY_TAG: Dict[str, Dict[str, str]] = {lg["tag"]: lg for lg in LEAGUE_CATALOG}
DEFAULT_LEAGUE_TAGS: List[str] = [lg["tag"] for lg in LEAGUE_CATALOG]


def american_to_decimal(odds_val: Any) -> Optional[float]:
    """Convierte cuota americana (+240, -125, EVEN) a decimal (3.40, 1.80, 2.00)."""
    if odds_val is None:
        return None
    s = str(odds_val).strip().upper()
    if not s:
        return None
    if s in ("EV", "EVEN", "PK"):
        return 2.00
    try:
        num = float(s.replace("+", ""))
    except ValueError:
        return None
    if num == 0:
        return None
    if num > 0:
        dec = 1.0 + (num / 100.0)
    else:
        dec = 1.0 + (100.0 / abs(num))
    return round(max(1.01, dec), 2)


def _norm_team(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _parse_form(form_str: str) -> Tuple[List[str], str]:
    chars = [c for c in (form_str or "").upper() if c in ("W", "D", "L")]
    mapped = ["V" if c == "W" else ("E" if c == "D" else "D") for c in chars[-5:]]
    w = chars.count("W")
    d = chars.count("D")
    l = chars.count("L")
    return mapped, f"{w}V-{d}E-{l}D"


async def fetch_league_standings(
    client: httpx.AsyncClient, espn_slug: str
) -> Dict[str, Dict[str, Any]]:
    """Obtiene la tabla de posiciones actual de ESPN y calcula medias de goles por partido."""
    url = f"https://site.api.espn.com/apis/v2/sports/soccer/{espn_slug}/standings"
    out: Dict[str, Dict[str, Any]] = {}
    try:
        r = await client.get(url)
        if r.status_code != 200:
            return out
        data = r.json()
        children = data.get("children") or []
        entries = []
        for ch in children:
            entries.extend((ch.get("standings") or {}).get("entries") or [])
        if not entries and data.get("standings"):
            entries = (data.get("standings") or {}).get("entries") or []

        for idx, ent in enumerate(entries, start=1):
            team_name = ((ent.get("team") or {}).get("displayName") or "").strip()
            if not team_name:
                continue
            stats_map = {s.get("name"): s.get("value") for s in (ent.get("stats") or [])}
            pj = int(stats_map.get("gamesPlayed") or 0)
            gf = float(stats_map.get("pointsFor") or 0.0)
            gc = float(stats_map.get("pointsAgainst") or 0.0)
            dif = int(stats_map.get("pointDifferential") or round(gf - gc))
            pts = int(stats_map.get("points") or 0)
            pos = int(stats_map.get("rank") or idx)
            out[_norm_team(team_name)] = {
                "equipo": team_name,
                "posicion": pos,
                "pj": pj,
                "gf_avg": round(gf / pj, 2) if pj > 0 else 1.35,
                "gc_avg": round(gc / pj, 2) if pj > 0 else 1.25,
                "dif": dif,
                "pts": pts,
            }
    except Exception:
        return out
    return out


def _extract_odds_from_competition(comp: Dict[str, Any]) -> Tuple[Dict[str, float], Dict[str, Tuple[float, float]], str]:
    odds_list = comp.get("odds") or []
    if not odds_list:
        return {}, {}, "Sin cuota (Ingresar TriunfoBet)"
    od = odds_list[0] or {}
    provider = ((od.get("provider") or {}).get("displayName") or "Mercado").strip()
    ml = od.get("moneyline") or {}
    c1 = american_to_decimal(((ml.get("home") or {}).get("close") or {}).get("odds") or ((ml.get("home") or {}).get("open") or {}).get("odds"))
    cx = american_to_decimal(((ml.get("draw") or {}).get("close") or {}).get("odds") or ((ml.get("draw") or {}).get("open") or {}).get("odds"))
    c2 = american_to_decimal(((ml.get("away") or {}).get("close") or {}).get("odds") or ((ml.get("away") or {}).get("open") or {}).get("odds"))

    odds_1x2: Dict[str, float] = {}
    if c1 and cx and c2:
        odds_1x2 = {"1": c1, "X": cx, "2": c2}

    goles_ou: Dict[str, Tuple[float, float]] = {}
    tot = od.get("total") or {}
    line_raw = str(((tot.get("over") or {}).get("close") or {}).get("line") or od.get("overUnder") or "2.5")
    line_clean = re.sub(r"[^0-9.]", "", line_raw) or "2.5"
    ov_dec = american_to_decimal(((tot.get("over") or {}).get("close") or {}).get("odds"))
    un_dec = american_to_decimal(((tot.get("under") or {}).get("close") or {}).get("odds"))
    if ov_dec and un_dec:
        goles_ou[line_clean] = (ov_dec, un_dec)

    fuente_label = f"{provider} (Referencia — cargar TriunfoBet)" if odds_1x2 else "Sin cuota (Ingresar TriunfoBet)"
    return odds_1x2, goles_ou, fuente_label


def _event_state(comp: Dict[str, Any]) -> str:
    st_state = (((comp.get("status") or {}).get("type") or {}).get("state") or "pre").lower()
    if st_state == "in":
        return "EN VIVO"
    if st_state == "post":
        return "FINALIZADO"
    return "PENDIENTE"


async def fetch_key_players_for_team(
    client: httpx.AsyncClient, espn_slug: str, team_id: str, limit: int = 4
) -> List[Dict[str, Any]]:
    """Obtiene hasta 4 jugadores clave con foto (priorizando delanteros y mediocampistas)."""
    if not team_id:
        return []
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_slug}/teams/{team_id}/roster"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        athletes = resp.json().get("athletes") or []
    except Exception:
        return []

    def _score(a: Dict[str, Any]) -> Tuple[int, int]:
        pos = str(((a.get("position") or {}).get("abbreviation") or "")).upper()
        has_pic = 0 if ((a.get("headshot") or {}).get("href")) else 1
        pos_rank = {"F": 0, "FW": 0, "ST": 0, "M": 1, "MF": 1, "D": 2, "DF": 2, "G": 3, "GK": 3}.get(pos, 2)
        return (has_pic, pos_rank)

    ranked = sorted(athletes, key=_score)
    out: List[Dict[str, Any]] = []
    for a in ranked[:limit]:
        name = str(a.get("displayName") or "").strip()
        if not name:
            continue
        out.append(
            {
                "nombre": name,
                "posicion": str(((a.get("position") or {}).get("abbreviation") or "")).upper() or "—",
                "dorsal": str(a.get("jersey") or ""),
                "foto": ((a.get("headshot") or {}).get("href")) or None,
            }
        )
    return out


def _build_match_input_from_espn(
    ev: Dict[str, Any],
    lg: Dict[str, str],
    standings: Dict[str, Dict[str, Any]],
    league_logo: Optional[str] = None,
    players_home: Optional[List[Dict[str, Any]]] = None,
    players_away: Optional[List[Dict[str, Any]]] = None,
) -> Optional[MatchInput]:
    comps = ev.get("competitions") or []
    if not comps:
        return None
    comp = comps[0]
    competitors = comp.get("competitors") or []
    home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
    away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
    if not home_c or not away_c:
        return None

    home_team = home_c.get("team") or {}
    away_team = away_c.get("team") or {}
    home_name = (home_team.get("displayName") or "").strip()
    away_name = (away_team.get("displayName") or "").strip()
    logo_local = home_team.get("logo") or None
    logo_visita = away_team.get("logo") or None
    team_id_local = str(home_team.get("id") or "") or None
    team_id_visita = str(away_team.get("id") or "") or None
    if not home_name or not away_name:
        return None

    ev_id = str(ev.get("id") or "")
    match_id = f"espn-{ev_id}"
    date_iso = str(ev.get("date") or dt.datetime.now().isoformat())
    # Convert UTC Z to local naive ISO YYYY-MM-DDTHH:MM:SS
    try:
        parsed_dt = dt.datetime.fromisoformat(date_iso.replace("Z", "+00:00")).astimezone()
        fecha_hora = parsed_dt.replace(tzinfo=None).isoformat(timespec="seconds")
    except ValueError:
        fecha_hora = date_iso[:19]

    estado = _event_state(comp)
    marcador_final: Optional[str] = None
    if estado in ("EN VIVO", "FINALIZADO"):
        sh = home_c.get("score")
        sa = away_c.get("score")
        if sh is not None and sa is not None:
            marcador_final = f"{sh}-{sa}"

    # Standings lookup
    st_home = standings.get(_norm_team(home_name))
    st_away = standings.get(_norm_team(away_name))
    gf_l = st_home["gf_avg"] if st_home else 1.40
    gc_l = st_home["gc_avg"] if st_home else 1.25
    gf_v = st_away["gf_avg"] if st_away else 1.25
    gc_v = st_away["gc_avg"] if st_away else 1.35

    # Approximate home/away splits from season averages
    gf_l_casa = round(gf_l * 1.12, 2)
    gc_l_casa = round(max(0.35, gc_l * 0.90), 2)
    gf_v_fuera = round(max(0.35, gf_v * 0.88), 2)
    gc_v_fuera = round(gc_v * 1.10, 2)

    tabla = []
    if st_home:
        tabla.append({
            "posicion": st_home["posicion"],
            "equipo": home_name,
            "pj": st_home["pj"],
            "dif": st_home["dif"],
            "pts": st_home["pts"],
        })
    if st_away:
        tabla.append({
            "posicion": st_away["posicion"],
            "equipo": away_name,
            "pj": st_away["pj"],
            "dif": st_away["dif"],
            "pts": st_away["pts"],
        })
    tabla.sort(key=lambda x: x["posicion"])

    # Form
    f_l_list, f_l_txt = _parse_form(home_c.get("form") or "")
    f_v_list, f_v_txt = _parse_form(away_c.get("form") or "")

    # Real odds from ESPN (reference until user enters TriunfoBet odds)
    odds_1x2, goles_ou, fuente_label = _extract_odds_from_competition(comp)

    # Calculate model probabilities from Poisson to populate baseline IA probs when live
    lam_l = (gf_l + gc_v) / 2.0
    lam_v = (gf_v + gc_l) / 2.0
    poisson = calcular_poisson(lam_l, lam_v)["probs"]
    if odds_1x2:
        _, nv, _ = calc_novig_dict(odds_1x2)
        p1 = round(0.55 * nv["1"] + 0.45 * poisson["1"], 3)
        px = round(0.55 * nv["X"] + 0.45 * poisson["X"], 3)
        p2 = round(max(0.01, 1.0 - p1 - px), 3)
    else:
        p1 = round(poisson["1"], 3)
        px = round(poisson["X"], 3)
        p2 = round(max(0.01, 1.0 - p1 - px), 3)

    btts_si_prob = round(poisson["BTTS_Si"], 3)
    btts_pick = "Sí" if btts_si_prob >= 0.50 else "No"
    btts_conf = btts_si_prob if btts_pick == "Sí" else round(1.0 - btts_si_prob, 3)

    return MatchInput(
        match_id=match_id,
        partido=f"{home_name} vs. {away_name}",
        equipo_local=home_name,
        equipo_visita=away_name,
        logo_local=logo_local,
        logo_visita=logo_visita,
        logo_liga=league_logo,
        team_id_local=team_id_local,
        team_id_visita=team_id_visita,
        operator_match_name=f"{home_name} vs {away_name}",
        liga=lg["name"],
        league_tag=lg["tag"],
        fecha_hora=fecha_hora,
        estado_partido=estado,  # type: ignore[arg-type]
        marcador_final=marcador_final,
        sofascore_ia={
            "prob_1x2": {"1": p1, "X": px, "2": p2},
            "goles_prob": {
                "under_1_5": poisson["Under_1.5"],
                "over_1_5": poisson["Over_1.5"],
                "under_2_5": poisson["Under_2.5"],
                "over_2_5": poisson["Over_2.5"],
                "over_3_5": poisson["Over_3.5"],
            },
            "btts_ia": {"pick": btts_pick, "confianza": btts_conf},
            "estimados_ia": {"tarjetas_amarillas": 4.2, "corners_totales": 9.5},
            "jugadores_clave_local": players_home or [],
            "jugadores_clave_visita": players_away or [],
            "resumen_ia": (
                f"Datos reales de {lg['country']} · {lg['name']} obtenidos en vivo (ESPN). "
                "Carga las cuotas reales de TriunfoBet dentro de la ficha para certificar CALIDAD A."
            ),
        },
        contexto={
            "tabla": tabla,
            "racha_local": {"ultimos_10": f_l_txt, "detalle_ultimos_5": f_l_list},
            "racha_visita": {"ultimos_10": f_v_txt, "detalle_ultimos_5": f_v_list},
            "h2h": [],
            "bajas_clave": [],
            "nota_contexto": f"Calendario real sincronizado ({lg['country']} — {lg['name']}).",
        },
        stats={
            "global_stats": {
                "gf_local": gf_l,
                "gc_local": gc_l,
                "gf_visita": gf_v,
                "gc_visita": gc_v,
                "comparativa": [
                    {"metric": "Goles por partido", "local": gf_l, "visita": gf_v},
                    {"metric": "Goles recibidos", "local": gc_l, "visita": gc_v},
                ],
            },
            "split_sede": {
                "gf_local_casa": gf_l_casa,
                "gc_local_casa": gc_l_casa,
                "gf_visita_fuera": gf_v_fuera,
                "gc_visita_fuera": gc_v_fuera,
            },
        },
        triunfobet={
            "fuente": fuente_label,
            "1x2": odds_1x2,
            "goles_ou": goles_ou,
        },
        alineaciones={"estado": "NO_DISPONIBLE"},
    )


async def fetch_agenda_live(
    date_str: str, active_leagues: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Consulta partidos reales, tabla, forma y cuotas de referencia para las ligas activas."""
    tags = [t for t in (active_leagues or DEFAULT_LEAGUE_TAGS) if t in LEAGUE_BY_TAG]
    if not tags:
        tags = DEFAULT_LEAGUE_TAGS
    yyyymmdd = date_str.replace("-", "")[:8]
    headers = {"User-Agent": "Mozilla/5.0 AuditorDeportivoPro/1.2"}

    fetched = 0
    errors: List[str] = []
    leagues_with_events: List[str] = []

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=headers) as client:
        for tag in tags:
            lg = LEAGUE_BY_TAG[tag]
            slug = lg["espn_slug"]
            try:
                sb_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={yyyymmdd}"
                resp = await client.get(sb_url)
                if resp.status_code != 200:
                    errors.append(f"{lg['name']}: HTTP {resp.status_code}")
                    continue
                sb_json = resp.json()
                events = sb_json.get("events") or []
                if not events:
                    continue
                league_logo = (((sb_json.get("leagues") or [{}])[0].get("logos") or [{}])[0].get("href")) or None
                standings = await fetch_league_standings(client, slug)
                roster_cache: Dict[str, List[Dict[str, Any]]] = {}
                count_lg = 0
                for ev in events:
                    comps = ev.get("competitions") or []
                    h_id = a_id = ""
                    if comps:
                        cs = comps[0].get("competitors") or []
                        hc = next((c for c in cs if c.get("homeAway") == "home"), {})
                        ac = next((c for c in cs if c.get("homeAway") == "away"), {})
                        h_id = str((hc.get("team") or {}).get("id") or "")
                        a_id = str((ac.get("team") or {}).get("id") or "")
                    if h_id and h_id not in roster_cache:
                        roster_cache[h_id] = await fetch_key_players_for_team(client, slug, h_id, limit=4)
                    if a_id and a_id not in roster_cache:
                        roster_cache[a_id] = await fetch_key_players_for_team(client, slug, a_id, limit=4)

                    mi = _build_match_input_from_espn(
                        ev,
                        lg,
                        standings,
                        league_logo=league_logo,
                        players_home=roster_cache.get(h_id, []),
                        players_away=roster_cache.get(a_id, []),
                    )
                    if not mi:
                        continue
                    # Backfill automático con TheSportsDB cuando falte escudo o foto de jugador
                    try:
                        from media_resolver import backfill_players_and_logos

                        ll, lv, pl, pa = await backfill_players_and_logos(
                            client,
                            mi.equipo_local or "",
                            mi.equipo_visita or "",
                            mi.logo_local,
                            mi.logo_visita,
                            mi.sofascore_ia.jugadores_clave_local,
                            mi.sofascore_ia.jugadores_clave_visita,
                        )
                        mi.logo_local = ll
                        mi.logo_visita = lv
                        mi.sofascore_ia.jugadores_clave_local = pl
                        mi.sofascore_ia.jugadores_clave_visita = pa
                    except Exception:
                        pass
                    # No sobrescribir si el usuario ya cargó cuotas verificadas de Triunfobet
                    existing_raw = get_match_raw_input(mi.match_id or "")
                    if existing_raw and existing_raw.triunfobet.fuente.strip().lower() == "triunfobet":
                        existing_raw.estado_partido = mi.estado_partido
                        existing_raw.marcador_final = mi.marcador_final or existing_raw.marcador_final
                        existing_raw.logo_local = mi.logo_local or existing_raw.logo_local
                        existing_raw.logo_visita = mi.logo_visita or existing_raw.logo_visita
                        existing_raw.logo_liga = mi.logo_liga or existing_raw.logo_liga
                        if mi.sofascore_ia.jugadores_clave_local:
                            existing_raw.sofascore_ia.jugadores_clave_local = mi.sofascore_ia.jugadores_clave_local
                        if mi.sofascore_ia.jugadores_clave_visita:
                            existing_raw.sofascore_ia.jugadores_clave_visita = mi.sofascore_ia.jugadores_clave_visita
                        if mi.contexto.tabla:
                            existing_raw.contexto.tabla = mi.contexto.tabla
                        save_audit_pass(existing_raw, match_id=mi.match_id, pass_label="Sync Vivo")
                    else:
                        save_audit_pass(mi, match_id=mi.match_id, pass_label="Sync Agenda Real")
                    fetched += 1
                    count_lg += 1
                if count_lg:
                    leagues_with_events.append(f"{lg['name']} ({count_lg})")
            except Exception as exc:
                errors.append(f"{lg['name']}: {exc}")

    if fetched > 0:
        msg = f"Sincronizados {fetched} partido(s) reales: " + ", ".join(leagues_with_events) + "."
    elif errors:
        msg = "Sin partidos cargados. Avisos: " + "; ".join(errors[:2])
    else:
        msg = f"No hay partidos programados el {date_str} en las {len(tags)} ligas activas."

    return {
        "status": "OK_LIVE",
        "fetched": fetched,
        "leagues_checked": len(tags),
        "leagues_with_events": leagues_with_events,
        "errors": errors,
        "message": msg,
    }


async def enrich_match_from_espn_summary(
    client: httpx.AsyncClient, espn_slug: str, event_id: str, raw: MatchInput
) -> bool:
    """Enriquece el partido con alineaciones reales, árbitro, córners y tarjetas desde ESPN /summary."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_slug}/summary?event={event_id}"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return False
        data = resp.json()
    except Exception:
        return False

    changed = False

    # 1. Árbitro
    officials = ((data.get("gameInfo") or {}).get("officials") or [])
    if officials:
        ref_name = str((officials[0] or {}).get("displayName") or "").strip()
        if ref_name and ref_name != raw.contexto.arbitro.nombre:
            raw.contexto.arbitro.nombre = ref_name
            changed = True

    # 2. Alineaciones (titulares reales)
    rosters = data.get("rosters") or []
    starters_local: List[str] = []
    starters_visita: List[str] = []
    for r in rosters:
        is_home = str(r.get("homeAway") or "").lower() == "home"
        names = [
            str(((p.get("athlete") or {}).get("displayName") or "")).strip()
            for p in (r.get("roster") or [])
            if p.get("starter")
        ]
        names = [n for n in names if n]
        if is_home:
            starters_local = names
        else:
            starters_visita = names

    total_starters = len(starters_local) + len(starters_visita)
    if total_starters >= 18:
        if raw.alineaciones.estado != "CONFIRMADAS" or raw.alineaciones.titulares_local != starters_local:
            raw.alineaciones.estado = "CONFIRMADAS"
            raw.alineaciones.titulares_local = starters_local
            raw.alineaciones.titulares_visita = starters_visita
            changed = True
    elif total_starters > 0 and raw.alineaciones.estado == "NO_DISPONIBLE":
        raw.alineaciones.estado = "POSIBLES"
        raw.alineaciones.titulares_local = starters_local
        raw.alineaciones.titulares_visita = starters_visita
        changed = True

    # 3. Córners y Tarjetas finales desde boxscore
    teams_box = ((data.get("boxscore") or {}).get("teams") or [])
    total_corners = 0
    total_yellow = 0
    total_red = 0
    saw_corners = False
    saw_cards = False
    for tb in teams_box:
        for st in (tb.get("statistics") or []):
            name = str(st.get("name") or "").lower()
            try:
                val = int(float(st.get("displayValue") or 0))
            except ValueError:
                continue
            if "corner" in name or "woncorners" in name:
                total_corners += val
                saw_corners = True
            elif "yellowcard" in name:
                total_yellow += val
                saw_cards = True
            elif "redcard" in name:
                total_red += val
                saw_cards = True

    if saw_corners and raw.corners_finales != total_corners:
        raw.corners_finales = total_corners
        changed = True
    if saw_cards and raw.tarjetas_finales != (total_yellow + total_red):
        raw.tarjetas_finales = total_yellow + total_red
        changed = True

    return changed


async def refresh_single_espn_match(match_id: str) -> bool:
    """Actualiza el detalle profundo (/summary) de un partido espn-* antes de re-auditar."""
    if not match_id.startswith("espn-"):
        return False
    raw = get_match_raw_input(match_id)
    if not raw or raw.league_tag not in LEAGUE_BY_TAG:
        return False
    ev_id = match_id.replace("espn-", "", 1)
    slug = LEAGUE_BY_TAG[raw.league_tag]["espn_slug"]
    headers = {"User-Agent": "Mozilla/5.0 AuditorDeportivoPro/1.3"}
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=headers) as client:
        changed = await enrich_match_from_espn_summary(client, slug, ev_id, raw)
        if changed:
            save_audit_pass(raw, match_id=match_id)
        return changed


async def refresh_live_scores_for_date(date_str: str) -> int:
    """Actualiza estado, marcador final, córners y tarjetas de partidos espn-* antes de liquidar."""
    matches = list_matches_by_date(date_str)
    tags_needed = sorted({m["league_tag"] for m in matches if m["id"].startswith("espn-") and m["league_tag"] in LEAGUE_BY_TAG})
    if not tags_needed:
        return 0
    yyyymmdd = date_str.replace("-", "")[:8]
    updated = 0
    headers = {"User-Agent": "Mozilla/5.0 AuditorDeportivoPro/1.3"}
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=headers) as client:
        for tag in tags_needed:
            lg = LEAGUE_BY_TAG[tag]
            try:
                resp = await client.get(
                    f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg['espn_slug']}/scoreboard?dates={yyyymmdd}"
                )
                if resp.status_code != 200:
                    continue
                for ev in resp.json().get("events") or []:
                    ev_id = str(ev.get("id"))
                    mid = f"espn-{ev_id}"
                    raw = get_match_raw_input(mid)
                    if not raw:
                        continue
                    comp = (ev.get("competitions") or [{}])[0]
                    new_state = _event_state(comp)
                    competitors = comp.get("competitors") or []
                    home_c = next((c for c in competitors if c.get("homeAway") == "home"), {})
                    away_c = next((c for c in competitors if c.get("homeAway") == "away"), {})
                    new_score = (
                        f"{home_c.get('score')}-{away_c.get('score')}"
                        if new_state in ("EN VIVO", "FINALIZADO") and home_c.get("score") is not None and away_c.get("score") is not None
                        else raw.marcador_final
                    )
                    changed = new_state != raw.estado_partido or new_score != raw.marcador_final
                    raw.estado_partido = new_state  # type: ignore[assignment]
                    raw.marcador_final = new_score
                    # Enriquecer alineaciones, árbitro, córners y tarjetas
                    if await enrich_match_from_espn_summary(client, lg["espn_slug"], ev_id, raw):
                        changed = True
                    if changed:
                        save_audit_pass(raw, match_id=mid, pass_label="Actualización Marcador y Stats")
                        updated += 1
            except Exception:
                continue
    return updated
