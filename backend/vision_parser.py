from __future__ import annotations

import base64
import datetime as dt
import json
import os
from typing import Any, Dict, List

import httpx


EXTRACTION_PROMPT = """Extrae los datos deportivos y cuotas de estas capturas (SofaScore Pro IA y Triunfobet) y devuelve SOLO un JSON válido con esta estructura:
{
  "partido": "Local vs. Visitante",
  "liga": "Nombre de Liga",
  "league_tag": "ENG-PL",
  "fecha_hora": "YYYY-MM-DDTHH:MM:00",
  "sofascore_ia": {
    "prob_1x2": {"1": 0.45, "X": 0.28, "2": 0.27},
    "goles_prob": {"under_1_5": 0.22, "over_1_5": 0.78, "under_2_5": 0.48, "over_2_5": 0.52},
    "btts_ia": {"pick": "Sí", "confianza": 0.60},
    "estimados_ia": {"tarjetas_amarillas": 4.0, "corners_totales": 9.5},
    "resumen_ia": "Resumen corto de la previsión"
  },
  "stats": {
    "global_stats": {"gf_local": 1.4, "gc_local": 1.2, "gf_visita": 1.3, "gc_visita": 1.1},
    "split_sede": {"gf_local_casa": 1.6, "gc_local_casa": 1.0, "gf_visita_fuera": 1.1, "gc_visita_fuera": 1.3}
  },
  "triunfobet": {
    "fuente": "Triunfobet",
    "1x2": {"1": 2.10, "X": 3.30, "2": 3.50},
    "btts": {"Si": 1.80, "No": 1.95},
    "goles_ou": {"2.5": [1.90, 1.90]}
  }
}"""


def build_default_template() -> Dict[str, Any]:
    today = dt.date.today().isoformat()
    return {
        "partido": "Local vs. Visitante",
        "equipo_local": "Local",
        "equipo_visita": "Visitante",
        "liga": "Premier League",
        "league_tag": "ENG-PL",
        "fecha_hora": f"{today}T15:00:00",
        "estado_partido": "PENDIENTE",
        "clima": {"temperatura_c": 16, "precipitacion_pct": 10, "viento_kmh": 12, "condicion": "Despejado", "adverso": False},
        "sofascore_ia": {
            "prob_1x2": {"1": 0.50, "X": 0.27, "2": 0.23},
            "goles_prob": {"under_1_5": 0.24, "over_1_5": 0.76, "under_2_5": 0.50, "over_2_5": 0.50},
            "btts_ia": {"pick": "Sí", "confianza": 0.55},
            "estimados_ia": {"tarjetas_amarillas": 4.2, "corners_totales": 9.8},
            "resumen_ia": "Completa o revisa los valores extraídos desde las 3 capturas.",
        },
        "stats": {
            "global_stats": {"gf_local": 1.6, "gc_local": 1.1, "gf_visita": 1.2, "gc_visita": 1.4},
            "split_sede": {"gf_local_casa": 1.8, "gc_local_casa": 0.9, "gf_visita_fuera": 1.0, "gc_visita_fuera": 1.6},
        },
        "triunfobet": {
            "fuente": "Triunfobet",
            "1x2": {"1": 1.95, "X": 3.45, "2": 3.80},
            "doble_oportunidad": {"1X": 1.25, "12": 1.28, "X2": 1.80},
            "btts": {"Si": 1.82, "No": 1.92},
            "goles_ou": {"1.5": [1.28, 3.55], "2.5": [1.92, 1.88], "3.5": [3.20, 1.34]},
        },
        "alineaciones": {"estado": "NO_DISPONIBLE"},
    }


async def parse_screenshots(files: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Procesa hasta 3 capturas (2 SofaScore Pro IA + 1 Triunfobet) usando Gemini Vision si GEMINI_API_KEY está activa."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        try:
            from database import get_settings

            api_key = str(get_settings().get("gemini_api_key") or "").strip()
        except Exception:
            api_key = ""
    if not api_key:
        return {
            "mode": "template_fallback",
            "message": (
                f"Se recibieron {len(files)} captura(s). Agrega tu GEMINI_API_KEY en Configuración "
                "para activar extracción automática OCR/VLM. Se cargó la plantilla lista para editar."
            ),
            "files_received": [f["filename"] for f in files],
            "extracted_json": build_default_template(),
        }

    parts: List[Dict[str, Any]] = [{"text": EXTRACTION_PROMPT}]
    for f in files[:3]:
        b64 = base64.b64encode(f["content"]).decode("ascii")
        mime = f.get("content_type") or "image/png"
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={api_key}"
    )
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                url,
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            text = (
                payload["candidates"][0]["content"]["parts"][0]["text"]
            )
            parsed = json.loads(text)
            return {
                "mode": "gemini_vlm",
                "message": "Extracción OCR/VLM completada. Verifica las cuotas antes de auditar.",
                "files_received": [f["filename"] for f in files],
                "extracted_json": parsed,
            }
    except Exception as exc:
        return {
            "mode": "error_fallback",
            "message": f"No se pudo completar la lectura VLM ({exc}). Se cargó la plantilla para edición manual.",
            "files_received": [f["filename"] for f in files],
            "extracted_json": build_default_template(),
        }
