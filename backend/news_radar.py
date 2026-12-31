from __future__ import annotations

import datetime as dt
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

import httpx


TRUSTED_SOURCES = (
    "bbc",
    "sky sports",
    "espn",
    "the athletic",
    "athletic",
    "marca",
    "as.com",
    "diario as",
    "relevo",
    "fabrizio romano",
    "gazzetta",
    "l'equipe",
    "l'équipe",
    "ole",
    "olé",
    "tyc sports",
    "tyc",
    "the guardian",
    "telegraph",
    "mundo deportivo",
    "sport",
    "kicker",
    "tuttosport",
    "corriere dello sport",
    "fox sports",
    "tudn",
    "clarín",
    "clarin",
    "infobae",
    "reuters",
    "ap news",
)

HIGH_PATTERNS: List[Tuple[str, str]] = [
    (r"\b(partido suspendido|aplazado|postponed|tormenta severa|severe storm|inundado|flooded|alerta roja|granizo)\b", "Clima / Cancha"),
    (r"\b(baja confirmada|descartado|ruled out|out for|se pierde|no viaja|no viajó|did not travel|fractur|rotura|torn acl|desgarro|hamstring tear|lesionado|lesión grave|operado|surgery)\b", "Lesión / Baja"),
    (r"\b(gripe|virus|brote|illness|sick|fever|intoxicación)\b", "Lesión / Baja"),
    (r"\b(suspendido|sancionado|expulsado|red card|suspended|banned|tarjetas acumuladas)\b", "Lesión / Baja"),
    (r"\b(huelga|impagos|despedido|sacked|fired|resigns|dimite|renuncia|crisis institucional|strike)\b", "Crisis / Vestuario"),
    (r"\b(rotación masiva|equipo alternativo|suplentes|second string|heavily rotated|heavy rotation|reserva)\b", "Rotación / Once"),
]

MEDIUM_PATTERNS: List[Tuple[str, str]] = [
    (r"\b(duda|doubt|fitness test|prueba médica|molestias|knock|entrenó aparte|trained separately|questionable)\b", "Lesión / Baja"),
    (r"\b(posible rotación|descanso|rotated|rotation|rested|changes expected|cambios en el once|once probable|alineación probable|lineup)\b", "Rotación / Once"),
    (r"\b(tensión|vestuario|polémica|internal rift|dispute|dressing room)\b", "Crisis / Vestuario"),
    (r"\b(lluvia intensa|heavy rain|viento fuerte|strong wind|cancha pesada|pitch condition|nieve|snow|weather)\b", "Clima / Cancha"),
]


def _clean_text(value: str) -> str:
    txt = html.unescape(value or "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def is_trusted_source(source: str) -> bool:
    low = (source or "").lower()
    return any(t in low for t in TRUSTED_SOURCES)


def classify_signal(title: str, source: str = "") -> Dict[str, Any]:
    """Clasifica determinísticamente un titular en SEÑAL ALTA / MEDIA / RUIDO."""
    text = (title or "").lower()
    trusted = is_trusted_source(source)

    for pattern, category in HIGH_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return {
                "severidad": "SEÑAL ALTA",
                "categoria": category,
                "fuente_confiable": trusted,
                "tier_label": "Fuente Confiable" if trusted else "Fuente Externa",
            }

    for pattern, category in MEDIUM_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return {
                "severidad": "SEÑAL MEDIA",
                "categoria": category,
                "fuente_confiable": trusted,
                "tier_label": "Fuente Confiable" if trusted else "Fuente Externa",
            }

    return {
        "severidad": "RUIDO",
        "categoria": "General",
        "fuente_confiable": trusted,
        "tier_label": "Fuente Confiable" if trusted else "Fuente Externa",
    }


def parse_rss_xml(xml_text: str, team_name: str, max_items: int = 12) -> List[Dict[str, Any]]:
    """Parsea XML RSS (Google News) y clasifica cada entrada."""
    items: List[Dict[str, Any]] = []
    if not xml_text or not xml_text.strip():
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    for node in root.findall(".//item")[:max_items]:
        raw_title = _clean_text(node.findtext("title") or "")
        link = (node.findtext("link") or "").strip()
        pub_date = _clean_text(node.findtext("pubDate") or "")
        source_node = node.find("source")
        source = _clean_text(source_node.text if source_node is not None and source_node.text else "")

        # Google News RSS often appends " - Source Name" at end of title
        title = raw_title
        if not source and " - " in raw_title:
            parts = raw_title.rsplit(" - ", 1)
            title, source = parts[0].strip(), parts[1].strip()
        elif source and raw_title.endswith(f" - {source}"):
            title = raw_title[: -(len(source) + 3)].strip()

        if not title:
            continue

        meta = classify_signal(title, source)
        items.append(
            {
                "equipo": team_name,
                "titulo": title,
                "fuente": source or "Prensa / RSS",
                "link": link,
                "fecha": pub_date,
                "severidad": meta["severidad"],
                "categoria": meta["categoria"],
                "fuente_confiable": meta["fuente_confiable"],
                "tier_label": meta["tier_label"],
            }
        )
    return items


def _build_rss_url(query: str, lang: str = "es") -> str:
    encoded = urllib.parse.quote(f"{query} when:2d")
    if lang == "es":
        return f"https://news.google.com/rss/search?q={encoded}&hl=es-419&gl=US&ceid=US:es-419"
    return f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"


async def scan_match_radar(equipo_local: str, equipo_visita: str) -> Dict[str, Any]:
    """Escanea feeds RSS públicos (24–48h) de ambos equipos buscando alertas de veto contextual."""
    now_iso = dt.datetime.now().isoformat(timespec="seconds")
    queries = [
        (equipo_local, f'"{equipo_local}" (lesion OR baja OR duda OR rotacion OR alineacion OR suspendido OR crisis)', "es"),
        (equipo_local, f'"{equipo_local}" (injury OR "ruled out" OR doubt OR rotation OR lineup OR weather)', "en"),
        (equipo_visita, f'"{equipo_visita}" (lesion OR baja OR duda OR rotacion OR alineacion OR suspendido OR crisis)', "es"),
        (equipo_visita, f'"{equipo_visita}" (injury OR "ruled out" OR doubt OR rotation OR lineup OR weather)', "en"),
    ]

    collected: List[Dict[str, Any]] = []
    errors: List[str] = []
    seen_titles = set()

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AuditorDeportivoPro/1.0"
    }

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=headers) as client:
            for team, q, lang in queries:
                url = _build_rss_url(q, lang)
                try:
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        errors.append(f"HTTP {resp.status_code} ({team}, {lang})")
                        continue
                    parsed = parse_rss_xml(resp.text, team_name=team, max_items=10)
                    for item in parsed:
                        key = re.sub(r"[^a-z0-9]", "", item["titulo"].lower())[:80]
                        if key in seen_titles:
                            continue
                        seen_titles.add(key)
                        collected.append(item)
                except Exception as exc:
                    errors.append(f"{team} ({lang}): {exc}")
    except Exception as exc:
        errors.append(f"Error de red: {exc}")

    # Ordenar por severidad y confianza de fuente
    rank = {"SEÑAL ALTA": 0, "SEÑAL MEDIA": 1, "RUIDO": 2}
    collected.sort(
        key=lambda x: (rank.get(x["severidad"], 3), 0 if x["fuente_confiable"] else 1)
    )

    alta_items = [x for x in collected if x["severidad"] == "SEÑAL ALTA"]
    media_items = [x for x in collected if x["severidad"] == "SEÑAL MEDIA"]
    ruido_items = [x for x in collected if x["severidad"] == "RUIDO"]

    sugerir_veto = False
    veto_tipo: Optional[str] = None
    motivo_veto = ""

    if alta_items:
        top = alta_items[0]
        sugerir_veto = True
        if top["categoria"] == "Clima / Cancha":
            veto_tipo = "clima"
        else:
            veto_tipo = "bajas"
        motivo_veto = f"SEÑAL ALTA detectada ({top['equipo']} · {top['categoria']}): \"{top['titulo']}\" ({top['fuente']})."

    payload: Dict[str, Any] = {
        "scanned_at": now_iso,
        "window_hours": 48,
        "counts": {
            "alta": len(alta_items),
            "media": len(media_items),
            "ruido": len(ruido_items),
        },
        "sugerir_veto": sugerir_veto,
        "veto_tipo": veto_tipo,
        "motivo_veto": motivo_veto,
        "items": collected[:30],
    }
    if errors and not collected:
        payload["error"] = "No se pudo consultar el radar en este momento: " + "; ".join(errors[:2])
    elif errors:
        payload["warnings"] = errors[:2]
    return payload
