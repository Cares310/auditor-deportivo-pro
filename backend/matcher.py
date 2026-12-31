from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


from paths import get_data_dir

DATA_DIR = get_data_dir()
ALIASES_PATH = DATA_DIR / "aliases.json"

STOP_TOKENS = {
    "fc",
    "cf",
    "sc",
    "cd",
    "ca",
    "ac",
    "ssc",
    "afc",
    "club",
    "united",
    "city",
    "real",
    "deportes",
    "balompie",
    "deportivo",
    "atletico",
}


def normalize_name(name: str) -> str:
    """Etapa 1: Normalización sintáctica (minúsculas, sin acentos, sin sufijos corporativos)."""
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    # Collapse dotted abbreviations like "c.f.", "f.c.", "s.s.c." before splitting
    text = re.sub(r"\b(?:[a-z]\.){2,}", lambda m: m.group(0).replace(".", ""), text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    tokens = [tok for tok in text.split() if tok not in STOP_TOKENS]
    return " ".join(tokens).strip() or text.strip()


def load_aliases() -> Dict[str, str]:
    if not ALIASES_PATH.exists():
        return {}
    try:
        return json.loads(ALIASES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_alias(operator_name: str, sofascore_name: str) -> Dict[str, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    aliases = load_aliases()
    aliases[normalize_name(operator_name)] = sofascore_name
    ALIASES_PATH.write_text(
        json.dumps(aliases, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return aliases


def delete_alias(alias_key: str) -> Dict[str, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    aliases = load_aliases()
    norm = normalize_name(alias_key)
    aliases.pop(alias_key, None)
    aliases.pop(norm, None)
    ALIASES_PATH.write_text(
        json.dumps(aliases, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return aliases


def levenshtein_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def similarity_ratio(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na and not nb:
        return 1.0
    if not na or not nb:
        return 0.0
    dist = levenshtein_distance(na, nb)
    return 1.0 - (dist / max(len(na), len(nb)))


def _parse_iso(value: Optional[str]) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def match_entity(
    sofascore_name: str,
    operator_name: Optional[str],
    sofascore_kickoff: Optional[str] = None,
    operator_kickoff: Optional[str] = None,
    sofascore_league: Optional[str] = None,
    operator_league: Optional[str] = None,
) -> Dict[str, Any]:
    """Pipeline determinista de emparejamiento en 4 etapas (PDF 2 §6.1)."""
    if not operator_name:
        return {
            "status": "MATCH_CONFIRMADO",
            "stage": "DIRECTO",
            "similarity": 1.0,
            "reason": "Sin nombre alterno de operador; enlace directo.",
        }

    # Etapa 1: Normalización sintáctica exacta
    n_sofa = normalize_name(sofascore_name)
    n_op = normalize_name(operator_name)
    if n_sofa == n_op:
        return {
            "status": "MATCH_CONFIRMADO",
            "stage": "NORMALIZACION",
            "similarity": 1.0,
            "reason": f"Coincidencia exacta normalizada ('{n_sofa}').",
        }

    # Etapa 2: Diccionario persistente aliases.json
    aliases = load_aliases()
    if n_op in aliases and normalize_name(aliases[n_op]) == n_sofa:
        return {
            "status": "MATCH_CONFIRMADO",
            "stage": "ALIAS",
            "similarity": 1.0,
            "reason": f"Resuelto mediante aliases.json ('{operator_name}' -> '{aliases[n_op]}').",
        }

    # Etapa 3: Similitud difusa restringida (Levenshtein >= 0.88 + misma fecha + ±120m + misma liga)
    score = similarity_ratio(sofascore_name, operator_name)
    dt_ok = True
    if sofascore_kickoff and operator_kickoff:
        d1, d2 = _parse_iso(sofascore_kickoff), _parse_iso(operator_kickoff)
        if d1 and d2:
            dt_ok = (d1.date() == d2.date()) and (abs((d1 - d2).total_seconds()) <= 120 * 60)
    league_ok = True
    if sofascore_league and operator_league:
        league_ok = normalize_name(sofascore_league) == normalize_name(operator_league)

    if score >= 0.88 and dt_ok and league_ok:
        return {
            "status": "MATCH_CONFIRMADO",
            "stage": "FUZZY",
            "similarity": round(score, 4),
            "reason": f"Similitud Levenshtein {score*100:.1f}% (≥88%) dentro de fecha/hora/liga.",
        }

    # Etapa 4: Estado de contingencia REVISAR_MATCH (nunca adivinar)
    return {
        "status": "REVISAR_MATCH",
        "stage": "CONTINGENCIA",
        "similarity": round(score, 4),
        "reason": (
            f"Ambigüedad léxica ('{sofascore_name}' vs '{operator_name}', "
            f"similitud {score*100:.1f}%). Requiere enlace manual."
        ),
    }


def match_pair(
    home_sofa: str,
    away_sofa: str,
    operator_match_name: Optional[str],
    kickoff: Optional[str] = None,
    league: Optional[str] = None,
) -> Dict[str, Any]:
    if not operator_match_name:
        return {
            "status": "MATCH_CONFIRMADO",
            "stage": "DIRECTO",
            "similarity": 1.0,
            "reason": "Sin discrepancia de operador.",
        }
    sofa_full = f"{home_sofa} vs {away_sofa}"
    if " vs " in operator_match_name.lower():
        parts = re.split(r"\s+vs\.?\s+", operator_match_name, flags=re.IGNORECASE)
        if len(parts) == 2:
            m1 = match_entity(home_sofa, parts[0], kickoff, kickoff, league, league)
            m2 = match_entity(away_sofa, parts[1], kickoff, kickoff, league, league)
            if m1["status"] == "MATCH_CONFIRMADO" and m2["status"] == "MATCH_CONFIRMADO":
                return {
                    "status": "MATCH_CONFIRMADO",
                    "stage": f"{m1['stage']}+{m2['stage']}",
                    "similarity": round(min(m1["similarity"], m2["similarity"]), 4),
                    "reason": "Local y visitante confirmados entre fuentes.",
                }
            return {
                "status": "REVISAR_MATCH",
                "stage": "CONTINGENCIA",
                "similarity": round(min(m1["similarity"], m2["similarity"]), 4),
                "reason": f"{m1['reason']} | {m2['reason']}",
            }
    return match_entity(sofa_full, operator_match_name, kickoff, kickoff, league, league)
