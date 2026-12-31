from __future__ import annotations

import io
import json
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from database import get_conn


HEADER_FILL = PatternFill(start_color="131C2E", end_color="131C2E", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
SUB_FILL = PatternFill(start_color="1D2A44", end_color="1D2A44", fill_type="solid")
GREEN_FILL = PatternFill(start_color="0F5132", end_color="0F5132", fill_type="solid")
RED_FILL = PatternFill(start_color="842029", end_color="842029", fill_type="solid")
AMBER_FILL = PatternFill(start_color="664D03", end_color="664D03", fill_type="solid")
WHITE_BOLD = Font(color="FFFFFF", bold=True, size=10)


def _style_header(ws, headers: List[str]) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24


def _auto_fit(ws) -> None:
    for col in ws.columns:
        max_len = 10
        col_letter = col[0].column_letter
        for cell in col:
            if cell.value is not None:
                max_len = max(max_len, min(len(str(cell.value)) + 3, 44))
        ws.column_dimensions[col_letter].width = max_len


def _color_result(cell, val: str) -> None:
    v = (val or "").upper()
    if v in ("VERDE", "SÍ", "CALIDAD A"):
        cell.fill = GREEN_FILL
        cell.font = WHITE_BOLD
    elif v in ("ROJO", "NO", "SIN PICK"):
        cell.fill = RED_FILL
        cell.font = WHITE_BOLD
    elif v in ("CALIDAD B", "PENDIENTE_CIERRE", "REVISAR"):
        cell.fill = AMBER_FILL
        cell.font = WHITE_BOLD


def export_date_excel(match_date: str) -> bytes:
    """Genera Excel multi-hoja (Bloque 7 Escalera, Bloque 8 Superlibre, Resumen Jornada)."""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM matches WHERE match_date = ? ORDER BY kickoff_iso ASC",
            (match_date,),
        ).fetchall()
    finally:
        conn.close()

    wb = Workbook()

    # Hoja 1: Bloque 7 - Escalera
    ws_b7 = wb.active
    ws_b7.title = "Bloque 7 - Escalera"
    _style_header(
        ws_b7,
        [
            "Hora",
            "Liga",
            "Partido",
            "Calidad",
            "Decisión B7",
            "Pick Congelado",
            "Cuota Inicial",
            "Cuota Actual",
            "¿Cumplió Reglas?",
            "Liquidación",
            "Marcador",
            "EV+",
        ],
    )

    # Hoja 2: Bloque 8 - Superlibre
    ws_b8 = wb.create_sheet(title="Bloque 8 - Superlibre")
    _style_header(
        ws_b8,
        [
            "Hora",
            "Liga",
            "Partido",
            "Tipo",
            "Calidad",
            "Decisión B8",
            "Alternativa Secundaria",
            "Pick Congelado",
            "Cuota",
            "Liquidación",
            "Marcador",
        ],
    )

    # Hoja 3: Resumen Jornada
    ws_res = wb.create_sheet(title="Resumen Jornada")
    _style_header(
        ws_res,
        [
            "Fecha",
            "Hora",
            "Liga",
            "Partido",
            "Estado Partido",
            "Semáforo",
            "Emparejamiento",
            "Alineación",
            "Cambio Detectado",
            "Overround 1X2",
            "Mejor EV+",
            "Pick Usuario",
            "Bloque",
            "Liquidación",
        ],
    )

    for r in rows:
        rep = json.loads(r["latest_report_json"] or "{}")
        b7 = (rep.get("reporte_8_bloques") or {}).get("bloque_7_escalera") or {}
        b8 = (rep.get("reporte_8_bloques") or {}).get("bloque_8_superlibre") or {}
        ev = rep.get("mejor_ev")
        ov = rep.get("overround_1x2")

        ws_b7.append(
            [
                r["kickoff_hhmm"],
                r["league_tag"],
                r["partido"],
                r["semaforo_calidad"],
                b7.get("decision", ""),
                r["pick_usuario"] or "Sin seleccionar",
                r["cuota_inicial"],
                r["cuota_actual"],
                b7.get("cumplio_reglas_excel", "N/A"),
                r["estado_liquidacion"],
                r["marcador_final"] or "",
                f"{ev*100:+.2f}%" if ev is not None else "",
            ]
        )
        _color_result(ws_b7.cell(row=ws_b7.max_row, column=4), r["semaforo_calidad"])
        _color_result(ws_b7.cell(row=ws_b7.max_row, column=9), b7.get("cumplio_reglas_excel", ""))
        _color_result(ws_b7.cell(row=ws_b7.max_row, column=10), r["estado_liquidacion"])

        ws_b8.append(
            [
                r["kickoff_hhmm"],
                r["league_tag"],
                r["partido"],
                b8.get("tipo_excel", "Libre / No-Escalera"),
                r["semaforo_calidad"],
                b8.get("decision", ""),
                b8.get("alternativa_secundaria") or "",
                r["pick_usuario"] or "Sin seleccionar",
                r["pick_cuota"] or r["cuota_actual"],
                r["estado_liquidacion"],
                r["marcador_final"] or "",
            ]
        )
        _color_result(ws_b8.cell(row=ws_b8.max_row, column=5), r["semaforo_calidad"])
        _color_result(ws_b8.cell(row=ws_b8.max_row, column=10), r["estado_liquidacion"])

        ws_res.append(
            [
                r["match_date"],
                r["kickoff_hhmm"],
                r["league_tag"],
                r["partido"],
                r["estado_partido"],
                r["semaforo_calidad"],
                r["estado_emparejamiento"],
                r["estado_alineacion"],
                "SÍ" if r["cambio_detectado"] else "NO",
                f"{ov*100:.2f}%" if ov is not None else "",
                f"{ev*100:+.2f}%" if ev is not None else "",
                r["pick_usuario"] or "",
                r["pick_bloque"] or "",
                r["estado_liquidacion"],
            ]
        )
        _color_result(ws_res.cell(row=ws_res.max_row, column=6), r["semaforo_calidad"])
        _color_result(ws_res.cell(row=ws_res.max_row, column=14), r["estado_liquidacion"])

    for ws in (ws_b7, ws_b8, ws_res):
        ws.freeze_panes = "A2"
        _auto_fit(ws)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
