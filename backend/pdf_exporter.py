from __future__ import annotations

import re
import textwrap
from typing import Any, Dict, List


PDF_BRAND_HEADER = "Auditor Deportivo Pro — SofaScore PRO"
PDF_BRAND_FOOTER = "Auditor Deportivo Pro — SofaScore PRO | Inteligencia Local de Auditoría."
PDF_LEGAL_NOTICE = "Cuotas de referencia obtenidas de SofaScore — verificar momio final antes de sellar."


def _pdf_safe_text(text: str) -> str:
    """Normaliza caracteres fuera de WinAnsi/latin-1 y escapa paréntesis/barras para PDF 1.4."""
    s = str(text or "")
    s = (
        s.replace("—", "-")
        .replace("–", "-")
        .replace("·", " | ")
        .replace("→", "->")
        .replace("↔", "<->")
        .replace("≤", "<=")
        .replace("≥", ">=")
        .replace("“", '"')
        .replace("”", '"')
        .replace("’", "'")
        .replace("…", "...")
    )
    # Limpieza total de secuencias LaTeX crudas ($$...$$, $...$, \Delta, \_, \times, barras y $ no monetarios)
    s = re.sub(r"\$\$([^$]*)\$\$", r"\1", s)
    s = re.sub(r"\\times", "x", s)
    s = re.sub(r"\\Delta\s*P\\_", "Diferencial P", s)
    s = re.sub(r"\\Delta\s*", "Diferencial ", s)
    s = re.sub(r"\\_", "_", s)
    # Despojar delimitadores $...$ de expresiones matemáticas preservando montos monetarios como $3.50
    s = re.sub(r"\$([^$]+)\$", r"\1", s)
    s = re.sub(r"(?<!\s)\$(?!\d)", "", s)
    s = re.sub(r"\\+", "", s)
    s = re.sub(r"[λΔρ]", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(line: str, width: int = 88) -> List[str]:
    clean = re.sub(r"\s+", " ", str(line or "")).strip()
    if not clean:
        return [""]
    return textwrap.wrap(clean, width=width, break_long_words=False, break_on_hyphens=False) or [clean]


def build_pdf_filename(match_id: str, fecha: str) -> str:
    """Estándar obligatorio Sección 1: Auditor_Deportivo_Pro_SofaScore_PRO_[ID_PARTIDO]_[FECHA].pdf."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(match_id or "partido")).strip("_") or "partido"
    safe_dt = re.sub(r"[^0-9-]+", "", str(fecha or ""))[:10] or "sin_fecha"
    return f"Auditor_Deportivo_Pro_SofaScore_PRO_{safe_id}_{safe_dt}.pdf"


def generate_match_audit_pdf(detail: Dict[str, Any]) -> bytes:
    """Genera un PDF 1.4 válido en Python puro (sin dependencias externas, cero fórmulas, cero TriunfoBet)."""
    report = detail.get("report") or {}
    r8 = report.get("reporte_8_bloques") or {}
    b1 = r8.get("bloque_1_legibilidad") or {}
    b2 = r8.get("bloque_2_contexto") or {}
    b5 = r8.get("bloque_5_comparativa") or {}
    b6 = r8.get("bloque_6_veredicto") or {}
    b7 = r8.get("bloque_7_escalera") or {}
    b8 = r8.get("bloque_8_superlibre") or {}

    partido = str(detail.get("partido") or b1.get("partido") or "Partido")
    liga = str(detail.get("liga") or b1.get("liga") or "")
    fecha = str(detail.get("match_date") or str(b1.get("fecha_hora") or "")[:10])
    hora = str(detail.get("kickoff_hhmm") or "")
    etiqueta = str(b6.get("etiqueta_bloque_6") or b6.get("etiqueta_auditoria") or detail.get("semaforo_calidad") or "SIN PICK")
    has_split = b5.get("poisson_split") is not None

    lines: List[tuple[str, int, str]] = []  # (font, size, text)
    lines.append(("F2", 15, PDF_BRAND_HEADER))
    lines.append(("F2", 12, f"{partido}"))
    raw_estado = str(detail.get("estado_auditoria") or "LISTO").strip().upper()
    if raw_estado == "PENDIENTE_CIERRE":
        raw_estado = "LISTO_PARA_SELLAR"
    lines.append(("F1", 9, f"{liga} | Fecha: {fecha} {hora} | Estado: {raw_estado}"))
    lines.append(("F2", 10, f"Etiqueta de auditoria: {etiqueta}"))
    if b6.get("lineup_verdict_badge"):
        lines.append(("F2", 9, f"Estado de alineaciones: {b6['lineup_verdict_badge']}"))
    lines.append(("F1", 9, ""))

    # BLOQUE 6
    lines.append(("F2", 11, "BLOQUE 6: Veredicto Consolidado"))
    for w in _wrap(f"La buena (sin concesion): {b6.get('la_buena', '')}"):
        lines.append(("F1", 9, w))
    for w in _wrap(f"La menos mala (concesion / escalera): {b6.get('la_menos_mala', '')}"):
        lines.append(("F1", 9, w))
    if b6.get("dinero_real"):
        for w in _wrap(f"Dinero real: {b6.get('dinero_real', '')}"):
            lines.append(("F1", 9, w))
    if b6.get("justificacion_logica"):
        for w in _wrap(f"Resumen ejecutivo: {b6.get('justificacion_logica', '')}"):
            lines.append(("F1", 9, w))
    lines.append(("F1", 9, ""))

    # BLOQUE 7
    lines.append(("F2", 11, "BLOQUE 7: Escalera (Piso 1.10 | Tope 1.60 unitaria)"))
    lines.append(("F1", 9, f"Seleccion: {b7.get('pick_b7') or b7.get('decision') or 'N/D'}"))
    lines.append(("F1", 9, f"Cumplio reglas: {b7.get('cumplio_reglas_excel', 'N/A')}"))
    if b7.get("motivo_tecnico"):
        for w in _wrap(f"Motivo tecnico: {b7['motivo_tecnico']}"):
            lines.append(("F1", 9, w))
    lines.append(("F1", 9, ""))

    # BLOQUE 8
    lines.append(("F2", 11, "BLOQUE 8: Superlibre (Cuota Totalmente Libre)"))
    lines.append(("F1", 9, f"Seleccion: {b8.get('pick_b8') or b8.get('decision') or 'N/D'}"))
    if b8.get("motivo"):
        for w in _wrap(f"Justificacion de auditoria: {b8['motivo']}"):
            lines.append(("F1", 9, w))
    lines.append(("F1", 9, ""))

    # RESUMEN DE PROBABILIDADES (sin duplicar capa sede)
    lines.append(("F2", 11, "Resumen Comparativo (Global vs Sede)"))
    lines.append(("F1", 9, f"Capa de sede disponible: {'Si (tasas diferenciadas local/visita)' if has_split else 'N/D (usando Global)'}"))
    for row in (b5.get("filas") or [])[:10]:
        pg = f"{row['poisson_global']*100:.1f}%" if row.get("poisson_global") is not None else "N/D"
        ps = f"{row['poisson_split']*100:.1f}%" if row.get("poisson_split") is not None else "N/D (usando Global)"
        lines.append(("F1", 8, f"{row.get('mercado', '')}: cuota {row.get('cuota_real', 0):.2f} | Global {pg} | Sede {ps}"))

    lines.append(("F1", 9, ""))
    arb = b2.get("arbitro") or {}
    arb_name = str(arb.get("nombre") or "").strip()
    if not arb_name or arb_name.upper() in ("N/D", "POR CONFIRMAR"):
        arb_line = "Arbitro: N/D"
    elif arb.get("partidos_temporada"):
        arb_line = f"Arbitro: {arb_name} ({arb['partidos_temporada']} partidos) | Amarillas: {arb.get('amarillas_promedio', 0)} | Penales: {arb.get('penales_promedio', 0)}"
    else:
        arb_line = f"Arbitro: {arb_name} | Amarillas: N/D | Penales: N/D"
    b3_est = (r8.get("bloque_3_coherencia") or {}).get("estimados_ia") or {}
    c_raw = b3_est.get("corners_totales")
    corners_ia_txt = (str(int(c_raw)) if float(c_raw).is_integer() else str(c_raw)) if c_raw is not None else "N/D"
    lines.append(("F1", 8, f"{arb_line} | Corners IA: {corners_ia_txt}"))
    lines.append(("F1", 8, f"Rachas: Local {((b2.get('racha_local') or {}).get('ultimos_10') or '0V-0E-0D')} | Visita {((b2.get('racha_visita') or {}).get('ultimos_10') or '0V-0E-0D')}"))
    lines.append(("F1", 8, PDF_LEGAL_NOTICE))

    # Construir páginas (máximo 52 líneas por página A4)
    per_page = 52
    chunks = [lines[i:i + per_page] for i in range(0, len(lines), per_page)] or [lines]

    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font1 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font2 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_ids: List[int] = []
    pages_placeholder_id = add_obj(b"")  # placeholder

    for pg_idx, chunk in enumerate(chunks, start=1):
        stream_cmds: List[str] = []
        y = 800
        for font, size, txt in chunk:
            safe = _pdf_safe_text(txt)
            stream_cmds.append(f"BT /{font} {size} Tf 45 {y} Td ({safe}) Tj ET")
            y -= (size + 5)
        footer_txt = _pdf_safe_text(f"{PDF_BRAND_FOOTER}  |  Pagina {pg_idx}/{len(chunks)}")
        stream_cmds.append(f"BT /F1 8 Tf 45 28 Td ({footer_txt}) Tj ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", "replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_placeholder_id} 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {font1} 0 R /F2 {font2} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_placeholder_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder_id} 0 R >>".encode("ascii"))

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(obj)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)
