from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

import httpx


TSDB_BASE = "https://www.thesportsdb.com/api/v1/json/123"
ALLOWED_IMAGE_HOSTS = {
    "a.espncdn.com",
    "r2.thesportsdb.com",
    "www.thesportsdb.com",
    "img.sofascore.com",
}

UA_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}


def is_allowed_media_url(url: str) -> bool:
    if not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.scheme in ("http", "https") and (parsed.hostname or "").lower() in ALLOWED_IMAGE_HOSTS
    except Exception:
        return False


def _norm_key(name: str) -> str:
    txt = re.sub(r"[^a-z0-9\s]", " ", (name or "").lower())
    return re.sub(r"\s+", " ", txt).strip()


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    from database import get_conn

    conn = get_conn()
    try:
        row = conn.execute("SELECT value_json FROM media_cache WHERE key = ?", (key,)).fetchone()
        if not row or not row["value_json"]:
            return None
        return json.loads(row["value_json"])
    except Exception:
        return None
    finally:
        conn.close()


def _cache_set(key: str, value: Dict[str, Any]) -> None:
    from database import get_conn

    conn = get_conn()
    try:
        now_iso = dt.datetime.now().isoformat(timespec="seconds")
        conn.execute(
            "INSERT INTO media_cache (key, value_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
            (key, json.dumps(value, ensure_ascii=False), now_iso),
        )
        conn.commit()
    except Exception:
        pass
    finally:
        conn.close()


def _map_pos(pos: str) -> str:
    p = (pos or "").lower()
    if "goalkeep" in p or p in ("g", "gk"):
        return "G"
    if "defend" in p or "back" in p or p in ("d", "df"):
        return "D"
    if "midfield" in p or p in ("m", "mf"):
        return "M"
    if "forward" in p or "striker" in p or "wing" in p or p in ("f", "fw", "st"):
        return "F"
    return (pos[:2].upper() if pos else "—")


async def resolve_team_media(
    client: httpx.AsyncClient, team_name: str, limit_players: int = 4
) -> Dict[str, Any]:
    """Busca escudo y fotos de jugadores en TheSportsDB (v1/json/123) con caché en SQLite."""
    norm = _norm_key(team_name)
    if not norm:
        return {"logo": None, "players": []}

    cache_key = f"tsdb_team:{norm}"
    cached = _cache_get(cache_key)
    if cached and (cached.get("logo") or cached.get("players")):
        return cached

    logo: Optional[str] = None
    tsdb_team_id: Optional[str] = None
    players: List[Dict[str, Any]] = []
    search_variants = [team_name.strip()]
    stripped = re.sub(r"\b(fc|cf|afc|sc|ssc|ac|cd|ca|united|city)\b", "", team_name, flags=re.IGNORECASE).strip()
    if stripped and stripped.lower() != team_name.strip().lower():
        search_variants.append(stripped)

    # 1. Buscar equipo / escudo
    for q in search_variants:
        try:
            r = await client.get(f"{TSDB_BASE}/searchteams.php", params={"t": q})
            if r.status_code != 200:
                continue
            teams = r.json().get("teams") or []
            if teams:
                soccer_teams = [t for t in teams if str(t.get("strSport") or "").lower() == "soccer"]
                chosen = soccer_teams[0] if soccer_teams else teams[0]
                logo = chosen.get("strBadge") or chosen.get("strLogo") or None
                tsdb_team_id = str(chosen.get("idTeam") or "") or None
                break
        except Exception:
            continue

    # 2. Buscar jugadores y cutouts/thumbs via lookup_all_players.php?id={idTeam}
    if tsdb_team_id:
        try:
            r = await client.get(f"{TSDB_BASE}/lookup_all_players.php", params={"id": tsdb_team_id})
            if r.status_code == 200:
                raw_players = [
                    pl
                    for pl in (r.json().get("player") or [])
                    if "manager" not in str(pl.get("strPosition") or "").lower()
                    and "coach" not in str(pl.get("strPosition") or "").lower()
                ]

                def _rank(pl: Dict[str, Any]) -> Tuple[int, int]:
                    img = pl.get("strCutout") or pl.get("strThumb")
                    has_img = 0 if img else 1
                    pos_c = _map_pos(str(pl.get("strPosition") or ""))
                    pos_rank = {"F": 0, "M": 1, "D": 2, "G": 3}.get(pos_c, 2)
                    return (has_img, pos_rank)

                for pl in sorted(raw_players, key=_rank)[:limit_players]:
                    name = str(pl.get("strPlayer") or "").strip()
                    if not name:
                        continue
                    foto = pl.get("strCutout") or pl.get("strThumb") or None
                    players.append(
                        {
                            "nombre": name,
                            "posicion": _map_pos(str(pl.get("strPosition") or "")),
                            "dorsal": str(pl.get("strNumber") or ""),
                            "foto": foto,
                        }
                    )
        except Exception:
            pass

    result = {"logo": logo, "players": players}
    if logo or players:
        _cache_set(cache_key, result)
    return result


async def backfill_players_and_logos(
    client: httpx.AsyncClient,
    home_name: str,
    away_name: str,
    logo_local: Optional[str],
    logo_visita: Optional[str],
    players_local: List[Dict[str, Any]],
    players_visita: List[Dict[str, Any]],
) -> Tuple[Optional[str], Optional[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Completa escudos o fotos faltantes usando TheSportsDB."""
    need_home = (not logo_local) or (not players_local) or any(not p.get("foto") for p in players_local)
    need_away = (not logo_visita) or (not players_visita) or any(not p.get("foto") for p in players_visita)

    if need_home:
        hm = await resolve_team_media(client, home_name, limit_players=4)
        logo_local = logo_local or hm.get("logo")
        tsdb_hp = hm.get("players") or []
        if not players_local:
            players_local = tsdb_hp
        elif tsdb_hp:
            by_name = {_norm_key(p["nombre"]): p.get("foto") for p in tsdb_hp if p.get("foto")}
            fallback_pool = [p["foto"] for p in tsdb_hp if p.get("foto")]
            for i, p in enumerate(players_local):
                if not p.get("foto"):
                    match_foto = by_name.get(_norm_key(p.get("nombre", "")))
                    if match_foto:
                        p["foto"] = match_foto
                    elif i < len(tsdb_hp) and tsdb_hp[i].get("foto"):
                        # Replace with TSDB key player that actually has a photo
                        players_local[i] = tsdb_hp[i]
                    elif fallback_pool:
                        p["foto"] = fallback_pool[0]

    if need_away:
        am = await resolve_team_media(client, away_name, limit_players=4)
        logo_visita = logo_visita or am.get("logo")
        tsdb_ap = am.get("players") or []
        if not players_visita:
            players_visita = tsdb_ap
        elif tsdb_ap:
            by_name = {_norm_key(p["nombre"]): p.get("foto") for p in tsdb_ap if p.get("foto")}
            for i, p in enumerate(players_visita):
                if not p.get("foto"):
                    match_foto = by_name.get(_norm_key(p.get("nombre", "")))
                    if match_foto:
                        p["foto"] = match_foto
                    elif i < len(tsdb_ap) and tsdb_ap[i].get("foto"):
                        players_visita[i] = tsdb_ap[i]

    return logo_local, logo_visita, players_local, players_visita


async def fetch_proxied_image(url: str) -> Tuple[Optional[bytes], str]:
    """Descarga una imagen permitida para servirla localmente sin bloqueos CORS/hotlink."""
    if not is_allowed_media_url(url):
        return None, ""
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=UA_HEADERS) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return None, ""
            ctype = resp.headers.get("content-type", "image/png").split(";")[0].strip()
            if not ctype.startswith("image/"):
                return None, ""
            return resp.content, ctype
    except Exception:
        return None, ""
