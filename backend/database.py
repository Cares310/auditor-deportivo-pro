from __future__ import annotations

import datetime as dt
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from matcher import match_pair
from math_engine import auditar_partido
from models import MatchInput
from paths import get_data_dir


def get_db_path() -> Path:
    return get_data_dir() / "auditor.db"


DATA_DIR = get_data_dir()
DB_PATH = get_db_path()


def get_conn() -> sqlite3.Connection:
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS matches (
                id TEXT PRIMARY KEY,
                match_date TEXT NOT NULL,
                kickoff_iso TEXT NOT NULL,
                kickoff_hhmm TEXT NOT NULL,
                liga TEXT NOT NULL,
                league_tag TEXT NOT NULL,
                partido TEXT NOT NULL,
                equipo_local TEXT NOT NULL,
                equipo_visita TEXT NOT NULL,
                operator_match_name TEXT,
                estado_partido TEXT NOT NULL DEFAULT 'PENDIENTE',
                estado_auditoria TEXT NOT NULL DEFAULT 'PENDIENTE',
                semaforo_calidad TEXT NOT NULL DEFAULT 'PENDIENTE',
                estado_emparejamiento TEXT NOT NULL DEFAULT 'MATCH_CONFIRMADO',
                emparejamiento_detalle TEXT,
                estado_alineacion TEXT NOT NULL DEFAULT 'NO_DISPONIBLE',
                cambio_detectado INTEGER NOT NULL DEFAULT 0,
                cambio_motivo TEXT,
                pick_usuario TEXT,
                pick_cuota REAL,
                pick_bloque TEXT,
                pick_nota TEXT,
                pick_congelado_at TEXT,
                cuota_inicial REAL,
                cuota_actual REAL,
                estado_liquidacion TEXT NOT NULL DEFAULT 'PENDIENTE_CIERRE',
                marcador_final TEXT,
                corners_finales INTEGER,
                tarjetas_finales INTEGER,
                latest_pass_id TEXT,
                latest_report_json TEXT,
                latest_input_json TEXT,
                radar_signals_json TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_matches_date ON matches(match_date);

            CREATE TABLE IF NOT EXISTS audit_passes (
                id TEXT PRIMARY KEY,
                match_id TEXT NOT NULL,
                pass_number INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                label TEXT NOT NULL,
                estado_alineacion TEXT NOT NULL,
                calidad TEXT NOT NULL,
                mejor_pick_label TEXT,
                mejor_pick_cuota REAL,
                mejor_ev REAL,
                overround_1x2 REAL,
                novig_1x2_json TEXT,
                odds_1x2_json TEXT,
                lineup_snapshot_json TEXT,
                report_json TEXT NOT NULL,
                diff_json TEXT,
                FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_passes_match ON audit_passes(match_id, pass_number);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS media_cache (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        # Migración segura para bases de datos existentes
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(matches)").fetchall()]
        if "radar_signals_json" not in cols:
            conn.execute("ALTER TABLE matches ADD COLUMN radar_signals_json TEXT")
        for media_col in ("logo_local", "logo_visita", "logo_liga"):
            if media_col not in cols:
                conn.execute(f"ALTER TABLE matches ADD COLUMN {media_col} TEXT")
        conn.commit()
    finally:
        conn.close()


DEFAULT_SETTINGS: Dict[str, Any] = {
    "active_leagues": [
        "ENG-PL",
        "ENG-CH",
        "ENG-FA",
        "FRA-L1",
        "ITA-SA",
        "ESP-L1",
        "POR-L1",
        "MEX-LMX",
        "GER-BL",
    ],
    "odds_drift_threshold": 0.08,
    "jitter_min_s": 2.5,
    "jitter_max_s": 6.0,
    "recycle_every_matches": 15,
    "update_repo_url": "https://github.com/Cares310/auditor-deportivo-pro",
    "bankroll_total": 100.0,
    "kelly_fraction": 0.25,
    "max_stake_pct": 3.0,
    "daily_stop_loss_u": -3.0,
    "gemini_api_key": "",
    "data_source_mode": "espn_fast",
    "triunfobet_url": "https://triunfobet.com/altenar#/sport/66",
}


def _normalize_triunfobet_url(raw_url: str) -> str:
    u = (raw_url or "").strip()
    if not u:
        return "https://triunfobet.com/altenar#/sport/66"
    low = u.lower().rstrip("/")
    if low in (
        "https://triunfobet.com",
        "https://www.triunfobet.com",
        "http://triunfobet.com",
        "http://www.triunfobet.com",
    ) or ("triunfobet.com" in low and "/altenar" not in low):
        return "https://triunfobet.com/altenar#/sport/66"
    return u


def get_settings() -> Dict[str, Any]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        merged = dict(DEFAULT_SETTINGS)
        for r in rows:
            try:
                merged[r["key"]] = json.loads(r["value"])
            except (TypeError, json.JSONDecodeError):
                merged[r["key"]] = r["value"]
        merged["triunfobet_url"] = _normalize_triunfobet_url(str(merged.get("triunfobet_url") or ""))
        return merged
    finally:
        conn.close()


def save_settings(data: Dict[str, Any]) -> Dict[str, Any]:
    conn = get_conn()
    try:
        current = get_settings()
        for k in DEFAULT_SETTINGS:
            if k in data:
                current[k] = data[k]
        for k, v in current.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, json.dumps(v, ensure_ascii=False)),
            )
        conn.commit()
        return current
    finally:
        conn.close()


def compute_pass_diff(
    prev_pass: Optional[Dict[str, Any]],
    curr_input: MatchInput,
    curr_report: Dict[str, Any],
    drift_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    """Calcula el diferencial analítico entre la pasada actual y la anterior (PDF 2 §4.2B & §5.2)."""
    if drift_threshold is None:
        try:
            drift_threshold = float(get_settings().get("odds_drift_threshold", 0.08))
        except Exception:
            drift_threshold = 0.08
    if prev_pass is None:
        return {
            "is_baseline": True,
            "critical_change": False,
            "summary": "Línea de Base registrada. Sin alertas de volatilidad.",
            "odds_deltas": {},
            "novig_deltas": {},
            "ev_delta": None,
            "lineup_changes": [],
            "verdict_change": None,
        }

    prev_odds = json.loads(prev_pass["odds_1x2_json"] or "{}")
    curr_odds = curr_input.triunfobet.odds_1x2 or {}
    odds_deltas: Dict[str, Dict[str, float]] = {}
    max_odds_move = 0.0
    max_imp_move = 0.0
    for k in ("1", "X", "2"):
        if k in prev_odds and k in curr_odds:
            pa = float(prev_odds[k])
            ca = float(curr_odds[k])
            delta = round(ca - pa, 3)
            odds_deltas[k] = {
                "anterior": pa,
                "actual": ca,
                "delta": delta,
            }
            max_odds_move = max(max_odds_move, abs(delta))
            if pa > 1.0 and ca > 1.0:
                max_imp_move = max(max_imp_move, abs((1.0 / ca) - (1.0 / pa)))
    steam_move = max_imp_move >= 0.04

    prev_nv = json.loads(prev_pass["novig_1x2_json"] or "{}")
    curr_nv = curr_report.get("novig_1x2") or {}
    novig_deltas: Dict[str, float] = {}
    for k in ("1", "X", "2"):
        if k in prev_nv and k in curr_nv:
            novig_deltas[k] = round(float(curr_nv[k]) - float(prev_nv[k]), 4)

    prev_ev = prev_pass.get("mejor_ev")
    curr_ev = curr_report.get("mejor_ev")
    ev_delta = (
        round(float(curr_ev) - float(prev_ev), 4)
        if prev_ev is not None and curr_ev is not None
        else None
    )

    prev_lineup = json.loads(prev_pass["lineup_snapshot_json"] or "{}")
    prev_state = prev_lineup.get("estado", "NO_DISPONIBLE")
    curr_state = curr_input.alineaciones.estado
    lineup_changes: List[str] = []

    if prev_state != curr_state:
        lineup_changes.append(f"Estado de alineación: {prev_state} → {curr_state}")

    prev_bajas = set(prev_lineup.get("bajas_confirmadas") or [])
    curr_bajas = set(curr_input.alineaciones.bajas_confirmadas or [])
    new_bajas = curr_bajas - prev_bajas
    for b in sorted(new_bajas):
        lineup_changes.append(f"Baja confirmada de última hora: {b}")

    prev_key = set(prev_lineup.get("jugadores_clave_confirmados") or [])
    curr_key = set(curr_input.alineaciones.jugadores_clave_confirmados or [])
    for dropped in sorted(prev_key - curr_key):
        lineup_changes.append(f"Rotación/Ausencia de jugador clave: {dropped}")

    # Regla PDF 2 §5.1/5.2 + v2.2.0 Sección 6 (POSIBLES → CONFIRMADAS)
    confirmed_now = curr_state == "CONFIRMADAS"
    prev_titulares = set(prev_lineup.get("titulares_local") or []) | set(prev_lineup.get("titulares_visita") or [])
    curr_titulares = set(curr_input.alineaciones.titulares_local or []) | set(curr_input.alineaciones.titulares_visita or [])
    missing_from_prev_xi = sorted(prev_titulares - curr_titulares) if (prev_titulares and curr_titulares) else []
    dropped_keys = sorted((prev_key - curr_key) | set(missing_from_prev_xi))
    unexpected_absences = sorted(new_bajas | set(dropped_keys))
    lineup_verdict_badge: Optional[str] = None
    if prev_state == "POSIBLES" and curr_state == "CONFIRMADAS":
        if unexpected_absences:
            lineup_verdict_badge = "CAMBIO_ONCE_TITULAR"
            lineup_changes.append(
                "CAMBIO_ONCE_TITULAR: ausencia imprevista de " + ", ".join(unexpected_absences[:4])
            )
        else:
            lineup_verdict_badge = "CONFIRMADO CON ONCE TITULAR"

    critical_odds = max_odds_move >= float(drift_threshold) or steam_move
    critical_lineup = confirmed_now and bool(unexpected_absences)
    critical_change = (confirmed_now and critical_odds) or critical_lineup or (
        prev_pass["calidad"] != curr_report["calidad"]
    )

    verdict_change = None
    if prev_pass["calidad"] != curr_report["calidad"]:
        verdict_change = f"Semáforo: {prev_pass['calidad']} → {curr_report['calidad']}"
    elif steam_move:
        verdict_change = f"STEAM MOVE detectado: cambio implícito {max_imp_move*100:.1f}% (≥4%)"
    elif critical_odds:
        verdict_change = f"Desplazamiento de cuota ≥ ±{float(drift_threshold):.2f} (máx {max_odds_move:.2f})"
    else:
        verdict_change = "Veredicto mantenido sin degradación."

    reasons = []
    if critical_lineup:
        reasons.append("variaciones en titulares clave confirmados")
    if steam_move:
        reasons.append(f"STEAM MOVE ({max_imp_move*100:.1f}% prob. implícita)")
    elif critical_odds:
        reasons.append(f"movimiento de cuotas de hasta {max_odds_move:.2f}")
    if prev_pass["calidad"] != curr_report["calidad"]:
        reasons.append(f"cambio de semáforo a {curr_report['calidad']}")
    if not reasons:
        summary = "Sin divergencias críticas respecto a la pasada anterior."
    else:
        summary = "CAMBIO DETECTADO: " + ", ".join(reasons) + "."

    ev_stable = (ev_delta is not None and abs(float(ev_delta)) < 1e-6) or (prev_ev is None and curr_ev is None)
    no_changes = (max_odds_move == 0.0) and ev_stable and (not lineup_changes)
    estado_seguimiento = "RECALCULO_NOTIFICADO" if (critical_change or not no_changes) else "SEGUIMIENTO_ACTIVO"

    return {
        "is_baseline": False,
        "critical_change": critical_change,
        "steam_move": steam_move,
        "max_imp_move_pct": round(max_imp_move * 100, 2),
        "max_odds_move": round(max_odds_move, 3),
        "no_changes": no_changes,
        "estado_seguimiento": estado_seguimiento,
        "lineup_verdict_badge": lineup_verdict_badge,
        "unexpected_absences": unexpected_absences,
        "summary": summary,
        "odds_deltas": odds_deltas,
        "novig_deltas": novig_deltas,
        "ev_delta": ev_delta,
        "ev_anterior": prev_ev,
        "ev_actual": curr_ev,
        "lineup_changes": lineup_changes,
        "verdict_change": verdict_change,
    }


def save_audit_pass(
    m: MatchInput,
    match_id: Optional[str] = None,
    pass_label: Optional[str] = None,
    created_at_override: Optional[str] = None,
    force_match_status: Optional[str] = None,
    override_audit_status: Optional[str] = None,
    override_calidad: Optional[str] = None,
    override_match_detail: Optional[str] = None,
) -> Dict[str, Any]:
    """Ejecuta el motor matemático, persiste partido + pasada y calcula Diff."""
    mid = match_id or m.match_id or str(uuid.uuid4())[:12]
    match_date = m.fecha_hora[:10]
    kickoff_hhmm = m.fecha_hora[11:16] if len(m.fecha_hora) >= 16 else "00:00"
    home = m.equipo_local or m.partido.split(" vs")[0].strip()
    away = m.equipo_visita or (
        m.partido.split(" vs")[1].lstrip(". ").strip() if " vs" in m.partido else "Visita"
    )

    report = auditar_partido(m)
    mp = report.get("mejor_pick")
    mp_label = f"{mp['mercado']} @ {mp['cuota_real']:.2f}" if mp else None
    mp_cuota = float(mp["cuota_real"]) if mp else None

    pair_res = match_pair(home, away, m.operator_match_name, m.fecha_hora, m.liga)
    match_status = force_match_status or pair_res["status"]
    match_detail = override_match_detail or pair_res["reason"]

    now_iso = created_at_override or dt.datetime.now().isoformat(timespec="seconds")
    now_hhmm = now_iso[11:16] if len(now_iso) >= 16 else "00:00"

    conn = get_conn()
    try:
        existing = conn.execute("SELECT * FROM matches WHERE id = ?", (mid,)).fetchone()
        # Regla PDF §3.2 + v2.2.0: al importar cartelera, NO sobreescribir partidos ya LISTO, LISTO_PARA_SELLAR o SIN_CAMBIOS
        if existing and override_audit_status == "PENDIENTE" and existing["estado_auditoria"] in ("LISTO", "LISTO_PARA_SELLAR", "SIN_CAMBIOS"):
            conn.execute(
                """
                UPDATE matches SET
                    estado_partido = ?,
                    marcador_final = COALESCE(?, marcador_final),
                    logo_local = COALESCE(?, logo_local),
                    logo_visita = COALESCE(?, logo_visita),
                    updated_at = ?
                WHERE id = ?
                """,
                (m.estado_partido, m.marcador_final, m.logo_local, m.logo_visita, now_iso, mid),
            )
            conn.commit()
            return get_match_detail(mid)  # type: ignore[return-value]

        prev_pass_row = conn.execute(
            "SELECT * FROM audit_passes WHERE match_id = ? ORDER BY pass_number DESC LIMIT 1",
            (mid,),
        ).fetchone()
        prev_pass = dict(prev_pass_row) if prev_pass_row else None
        pass_number = (prev_pass["pass_number"] + 1) if prev_pass else 1

        if not pass_label:
            short_months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
            try:
                ndt = dt.datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
                date_tag = f"{ndt.day} {short_months[ndt.month - 1]}, {now_hhmm}"
            except ValueError:
                date_tag = now_hhmm
            if now_iso[:10] < match_date:
                pass_label = f"Audición {pass_number} · {date_tag} (Previa adelantada)"
            elif m.alineaciones.estado == "CONFIRMADAS":
                pass_label = f"Audición {pass_number} · {date_tag} (Alineaciones confirmadas)"
            else:
                pass_label = f"Audición {pass_number} · {date_tag}"

        diff = compute_pass_diff(prev_pass, m, report)
        pass_id = str(uuid.uuid4())[:12]

        # Sección 6 · Transición POSIBLES → CONFIRMADAS sin borrar el análisis previo
        b6_ref = report["reporte_8_bloques"]["bloque_6_veredicto"]
        lv_badge = diff.get("lineup_verdict_badge")
        if lv_badge == "CONFIRMADO CON ONCE TITULAR":
            b6_ref["lineup_verdict_badge"] = lv_badge
            report["lineup_verdict_badge"] = lv_badge
        elif lv_badge == "CAMBIO_ONCE_TITULAR":
            b6_ref["lineup_verdict_badge"] = lv_badge
            report["lineup_verdict_badge"] = lv_badge
            abs_names = ", ".join(diff.get("unexpected_absences") or []) or "jugador clave"
            if report.get("mejor_pick") and "score" in report["mejor_pick"]:
                report["mejor_pick"]["score"] = round(max(0.0, float(report["mejor_pick"]["score"]) - 5.0), 2)
            # Degrada clasificación: CALIDAD A -> CALIDAD B -> SIN PICK
            if report["calidad"] == "CALIDAD A":
                report["calidad"] = "CALIDAD B"
                report["etiqueta_bloque_6"] = "CALIDAD B · LA MENOS MALA"
            elif report["calidad"] == "CALIDAD B":
                report["calidad"] = "SIN PICK"
                report["etiqueta_bloque_6"] = "SIN PICK"
            b6_ref["etiqueta_auditoria"] = report["calidad"]
            b6_ref["etiqueta_bloque_6"] = report["etiqueta_bloque_6"]
            extra_note = f" Alerta CAMBIO_ONCE_TITULAR: baja imprevista de {abs_names}; se aplicó ajuste conservador."
            report["razon"] = (report.get("razon") or "") + extra_note
            b6_ref["razon"] = report["razon"]
            b6_ref["justificacion_logica"] = (b6_ref.get("justificacion_logica") or "") + extra_note
            diff["verdict_change"] = f"CAMBIO_ONCE_TITULAR → {report['etiqueta_bloque_6']}"

        # Estado de auditoría / semáforo + Máquina de estados auto-cierre (Sección 1)
        calidad = override_calidad or report["calidad"]
        cambio_flag = 1 if (diff.get("critical_change") and override_audit_status != "PENDIENTE") else 0
        cambio_motivo = diff.get("summary") if cambio_flag else None
        if override_audit_status:
            estado_auditoria = override_audit_status
        elif pass_number >= 3 and diff.get("no_changes") and calidad in ("CALIDAD A", "CALIDAD B", "SIN PICK"):
            existing_pick = str(existing["pick_usuario"] or "").strip() if existing else ""
            has_sealed_pick = bool(existing_pick and existing_pick != "No Sellado / Observación")
            estado_auditoria = "SIN_CAMBIOS" if has_sealed_pick else "LISTO_PARA_SELLAR"
            diff["estado_seguimiento"] = estado_auditoria
        else:
            estado_auditoria = (
                "REVISAR"
                if (match_status == "REVISAR_MATCH" or cambio_flag and calidad == "REVISAR")
                else ("LISTO" if calidad in ("CALIDAD A", "CALIDAD B", "SIN PICK") else calidad)
            )

        # Preservar cuota inicial
        cuota_inicial = (
            existing["cuota_inicial"]
            if existing and existing["cuota_inicial"] is not None
            else (mp_cuota or (m.triunfobet.odds_1x2 or {}).get("1"))
        )

        if existing:
            conn.execute(
                """
                UPDATE matches SET
                    match_date = ?, kickoff_iso = ?, kickoff_hhmm = ?,
                    liga = ?, league_tag = ?, partido = ?,
                    equipo_local = ?, equipo_visita = ?, operator_match_name = ?,
                    estado_partido = ?, estado_auditoria = ?, semaforo_calidad = ?,
                    estado_emparejamiento = ?, emparejamiento_detalle = ?,
                    estado_alineacion = ?,
                    cambio_detectado = CASE WHEN ? = 1 THEN 1 ELSE cambio_detectado END,
                    cambio_motivo = CASE WHEN ? = 1 THEN ? ELSE cambio_motivo END,
                    cuota_inicial = ?, cuota_actual = ?,
                    marcador_final = COALESCE(?, marcador_final),
                    corners_finales = COALESCE(?, corners_finales),
                    tarjetas_finales = COALESCE(?, tarjetas_finales),
                    latest_pass_id = ?, latest_report_json = ?, latest_input_json = ?,
                    logo_local = COALESCE(?, logo_local),
                    logo_visita = COALESCE(?, logo_visita),
                    logo_liga = COALESCE(?, logo_liga),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    match_date, m.fecha_hora, kickoff_hhmm,
                    m.liga, m.league_tag, m.partido,
                    home, away, m.operator_match_name,
                    m.estado_partido, estado_auditoria, calidad,
                    match_status, match_detail,
                    m.alineaciones.estado,
                    cambio_flag,
                    cambio_flag, cambio_motivo,
                    cuota_inicial, mp_cuota,
                    m.marcador_final, m.corners_finales, m.tarjetas_finales,
                    pass_id, json.dumps(report, ensure_ascii=False),
                    json.dumps(m.model_dump(by_alias=True), ensure_ascii=False),
                    m.logo_local, m.logo_visita, m.logo_liga,
                    now_iso, mid,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO matches (
                    id, match_date, kickoff_iso, kickoff_hhmm, liga, league_tag,
                    partido, equipo_local, equipo_visita, operator_match_name,
                    estado_partido, estado_auditoria, semaforo_calidad,
                    estado_emparejamiento, emparejamiento_detalle, estado_alineacion,
                    cambio_detectado, cambio_motivo,
                    cuota_inicial, cuota_actual, estado_liquidacion,
                    marcador_final, corners_finales, tarjetas_finales,
                    latest_pass_id, latest_report_json, latest_input_json,
                    logo_local, logo_visita, logo_liga, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    mid, match_date, m.fecha_hora, kickoff_hhmm, m.liga, m.league_tag,
                    m.partido, home, away, m.operator_match_name,
                    m.estado_partido, estado_auditoria, calidad,
                    match_status, match_detail, m.alineaciones.estado,
                    cambio_flag, cambio_motivo,
                    cuota_inicial, mp_cuota, "PENDIENTE_CIERRE",
                    m.marcador_final, m.corners_finales, m.tarjetas_finales,
                    pass_id, json.dumps(report, ensure_ascii=False),
                    json.dumps(m.model_dump(by_alias=True), ensure_ascii=False),
                    m.logo_local, m.logo_visita, m.logo_liga, now_iso,
                ),
            )

        conn.execute(
            """
            INSERT INTO audit_passes (
                id, match_id, pass_number, created_at, label, estado_alineacion,
                calidad, mejor_pick_label, mejor_pick_cuota, mejor_ev, overround_1x2,
                novig_1x2_json, odds_1x2_json, lineup_snapshot_json, report_json, diff_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                pass_id, mid, pass_number, now_iso, pass_label, m.alineaciones.estado,
                calidad, mp_label, mp_cuota, report.get("mejor_ev"), report.get("overround_1x2"),
                json.dumps(report.get("novig_1x2") or {}),
                json.dumps(m.triunfobet.odds_1x2 or {}),
                json.dumps(m.alineaciones.model_dump(), ensure_ascii=False),
                json.dumps(report, ensure_ascii=False),
                json.dumps(diff, ensure_ascii=False),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return get_match_detail(mid)  # type: ignore[return-value]


def _serialize_match_row(row: sqlite3.Row, include_report: bool = False) -> Dict[str, Any]:
    d = dict(row)
    report = json.loads(d.pop("latest_report_json") or "{}")
    radar_raw = d.pop("radar_signals_json", None)
    d.pop("latest_input_json", None)
    d["cambio_detectado"] = bool(d["cambio_detectado"])
    d["available_picks"] = report.get("available_picks") or [
        {"label": "No Sellado / Observación", "cuota": None, "ev": None, "key": "OBS"}
    ]
    d["mejor_pick"] = report.get("mejor_pick")
    d["mejor_ev"] = report.get("mejor_ev")
    d["overround_1x2"] = report.get("overround_1x2")
    if include_report:
        d["report"] = report
        d["radar_signals"] = json.loads(radar_raw) if radar_raw else None
    return d


def list_available_dates() -> List[str]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT DISTINCT match_date FROM matches ORDER BY match_date DESC"
        ).fetchall()
        dates = [r["match_date"] for r in rows]
        today = dt.date.today().isoformat()
        if today not in dates:
            dates.insert(0, today)
        return dates
    finally:
        conn.close()


def list_matches_by_date(match_date: str) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM matches WHERE match_date = ? ORDER BY kickoff_iso ASC",
            (match_date,),
        ).fetchall()
        return [_serialize_match_row(r, include_report=False) for r in rows]
    finally:
        conn.close()


def get_match_detail(match_id: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            return None
        match_data = _serialize_match_row(row, include_report=True)
        pass_rows = conn.execute(
            "SELECT * FROM audit_passes WHERE match_id = ? ORDER BY pass_number ASC",
            (match_id,),
        ).fetchall()
        passes = []
        for pr in pass_rows:
            pd = dict(pr)
            pd["novig_1x2"] = json.loads(pd.pop("novig_1x2_json") or "{}")
            pd["odds_1x2"] = json.loads(pd.pop("odds_1x2_json") or "{}")
            pd["lineup_snapshot"] = json.loads(pd.pop("lineup_snapshot_json") or "{}")
            pd["report"] = json.loads(pd.pop("report_json") or "{}")
            pd["diff"] = json.loads(pd.pop("diff_json") or "{}")
            passes.append(pd)
        match_data["passes"] = passes
        return match_data
    finally:
        conn.close()


def get_match_raw_input(match_id: str) -> Optional[MatchInput]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT latest_input_json FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row or not row["latest_input_json"]:
            return None
        return MatchInput.model_validate(json.loads(row["latest_input_json"]))
    finally:
        conn.close()


def freeze_user_pick(
    match_id: str,
    pick_label: str,
    cuota_seleccionada: Optional[float],
    bloque_origen: str,
    nota: str = "",
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            return False, "Partido no encontrado.", None
        if row["estado_partido"] == "EN VIVO":
            return False, "El partido está EN VIVO; no se permite modificar el pick.", None
        now_iso = dt.datetime.now().isoformat(timespec="seconds")
        conn.execute(
            """
            UPDATE matches SET
                pick_usuario = ?,
                pick_cuota = ?,
                pick_bloque = ?,
                pick_nota = ?,
                pick_congelado_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (pick_label, cuota_seleccionada, bloque_origen, nota, now_iso, now_iso, match_id),
        )
        conn.commit()
    finally:
        conn.close()
    return True, "Pick congelado correctamente.", get_match_detail(match_id)


def ack_change_badge(match_id: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE matches SET cambio_detectado = 0 WHERE id = ?",
            (match_id,),
        )
        conn.commit()
    finally:
        conn.close()
    return get_match_detail(match_id)


def mark_match_reaudit(
    match_id: str,
    reason: str,
    code: str = "REAUDITAR",
) -> Optional[Dict[str, Any]]:
    """Marca un partido como REAUDITAR sin destruir sus datos previos ni detener la cola."""
    now_iso = dt.datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    try:
        conn.execute(
            """
            UPDATE matches SET
                estado_auditoria = 'REAUDITAR',
                semaforo_calidad = 'REAUDITAR',
                emparejamiento_detalle = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (f"[{code}] {reason}", now_iso, match_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_match_detail(match_id)


def update_settlement_stats(
    match_id: str,
    marcador_final: Optional[str] = None,
    corners_finales: Optional[int] = None,
    tarjetas_finales: Optional[int] = None,
    estado_partido: Optional[str] = None,
) -> None:
    """Persiste marcador y estadísticas finales reales sin corromper métricas aún no publicadas."""
    now_iso = dt.datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    try:
        conn.execute(
            """
            UPDATE matches SET
                marcador_final = COALESCE(?, marcador_final),
                corners_finales = COALESCE(?, corners_finales),
                tarjetas_finales = COALESCE(?, tarjetas_finales),
                estado_partido = COALESCE(?, estado_partido),
                updated_at = ?
            WHERE id = ?
            """,
            (marcador_final, corners_finales, tarjetas_finales, estado_partido, now_iso, match_id),
        )
        conn.commit()
    finally:
        conn.close()


def resolve_match_entity(match_id: str, status: str = "MATCH_CONFIRMADO", detail: str = "") -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        conn.execute(
            """
            UPDATE matches SET
                estado_emparejamiento = ?,
                emparejamiento_detalle = ?,
                estado_auditoria = CASE WHEN estado_auditoria = 'REVISAR' THEN 'LISTO' ELSE estado_auditoria END
            WHERE id = ?
            """,
            (status, detail or "Emparejamiento confirmado manualmente y guardado en aliases.json.", match_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_match_detail(match_id)


def update_match_odds(match_id: str, odds_payload: Dict[str, Any]) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Actualiza cuotas reales de TriunfoBet sobre cualquier partido y re-audita con Diff."""
    raw = get_match_raw_input(match_id)
    if not raw:
        return False, "Partido no encontrado.", None
    if raw.estado_partido == "EN VIVO":
        return False, "El partido está EN VIVO; no se pueden editar cuotas pre-partido.", None

    raw.triunfobet.fuente = str(odds_payload.get("fuente") or "Triunfobet").strip()
    if odds_payload.get("odds_1x2"):
        raw.triunfobet.odds_1x2 = {k: float(v) for k, v in odds_payload["odds_1x2"].items() if v and float(v) > 1.0}
    if odds_payload.get("btts"):
        raw.triunfobet.btts = {k: float(v) for k, v in odds_payload["btts"].items() if v and float(v) > 1.0}
    if odds_payload.get("goles_ou"):
        raw.triunfobet.goles_ou = {
            k: (float(pair[0]), float(pair[1]))
            for k, pair in odds_payload["goles_ou"].items()
            if pair and len(pair) == 2 and float(pair[0]) > 1.0 and float(pair[1]) > 1.0
        }
    if "bet_builder_cuota_real" in odds_payload:
        val = odds_payload.get("bet_builder_cuota_real")
        raw.triunfobet.bet_builder_cuota_real = float(val) if val else None

    now_hhmm = dt.datetime.now().strftime("%H:%M")
    detail = save_audit_pass(
        raw,
        match_id=match_id,
        pass_label=f"Cuotas TriunfoBet · {now_hhmm}",
    )
    return True, "Cuotas actualizadas y 8 bloques recalculados.", detail


def save_radar_signals(match_id: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        now_iso = dt.datetime.now().isoformat(timespec="seconds")
        conn.execute(
            "UPDATE matches SET radar_signals_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), now_iso, match_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_match_detail(match_id)


def apply_radar_veto(
    match_id: str, veto_tipo: str, motivo: str
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Aplica la bandera de veto contextual (bajas/clima) y genera una nueva pasada sin tocar Poisson/No-Vig."""
    raw = get_match_raw_input(match_id)
    if not raw:
        return False, "Partido no encontrado.", None
    if raw.estado_partido == "EN VIVO":
        return False, "El partido está EN VIVO; no se permite aplicar vetos pre-partido.", None

    if veto_tipo == "clima":
        raw.clima_adverso = True
        raw.clima.adverso = True
    else:
        raw.bajas_criticas_en_favorito = True

    tag_note = f"[Radar 24-48h] {motivo}".strip()
    if raw.contexto.nota_contexto:
        if tag_note not in raw.contexto.nota_contexto:
            raw.contexto.nota_contexto = f"{raw.contexto.nota_contexto} | {tag_note}"
    else:
        raw.contexto.nota_contexto = tag_note

    now_hhmm = dt.datetime.now().strftime("%H:%M")
    detail = save_audit_pass(
        raw,
        match_id=match_id,
        pass_label=f"Radar Señales · {now_hhmm}",
    )
    return True, "Veto aplicado al Bloque 2 y nueva pasada registrada.", detail


def evaluate_pick_outcome(
    pick_label: str,
    marcador_final: Optional[str],
    corners_finales: Optional[int],
    tarjetas_finales: Optional[int],
) -> str:
    """Evalúa resultado post-partido (VERDE, ROJO, NULO, PENDIENTE_CIERRE)."""
    if not pick_label or pick_label.startswith("No Sellado"):
        return "NULO"
    if not marcador_final or "-" not in marcador_final:
        return "PENDIENTE_CIERRE"
    try:
        gl, gv = [int(x.strip()) for x in marcador_final.split("-")[:2]]
    except ValueError:
        return "PENDIENTE_CIERRE"

    total_goles = gl + gv
    pl = pick_label.lower()

    if "córners" in pl or "corners" in pl:
        if corners_finales is None:
            return "PENDIENTE_CIERRE"
        threshold = float(pl.split("de ")[-1].split(" ")[0])
        if "más" in pl or "over" in pl:
            return "VERDE" if corners_finales > threshold else "ROJO"
        return "VERDE" if corners_finales < threshold else "ROJO"

    if "tarjetas" in pl:
        if tarjetas_finales is None:
            return "PENDIENTE_CIERRE"
        threshold = float(pl.split("de ")[-1].split(" ")[0])
        if "más" in pl or "over" in pl:
            return "VERDE" if tarjetas_finales > threshold else "ROJO"
        return "VERDE" if tarjetas_finales < threshold else "ROJO"

    if "1 (gana local)" in pl:
        return "VERDE" if gl > gv else "ROJO"
    if "2 (gana visitante)" in pl:
        return "VERDE" if gv > gl else "ROJO"
    if "x (empate)" in pl:
        return "VERDE" if gl == gv else "ROJO"
    if "1x" in pl:
        return "VERDE" if gl >= gv else "ROJO"
    if "x2" in pl:
        return "VERDE" if gv >= gl else "ROJO"
    if "btts — sí" in pl or "btts si" in pl:
        return "VERDE" if (gl >= 1 and gv >= 1) else "ROJO"
    if "btts — no" in pl or "btts no" in pl:
        return "VERDE" if (gl == 0 or gv == 0) else "ROJO"
    if "más de" in pl or "over" in pl:
        try:
            thr = float(pl.split("de ")[-1].split(" ")[0])
            return "VERDE" if total_goles > thr else "ROJO"
        except ValueError:
            return "PENDIENTE_CIERRE"
    if "menos de" in pl or "under" in pl:
        try:
            thr = float(pl.split("de ")[-1].split(" ")[0])
            return "VERDE" if total_goles < thr else "ROJO"
        except ValueError:
            return "PENDIENTE_CIERRE"

    return "PENDIENTE_CIERRE"


def settle_matches(
    date: Optional[str] = None,
    match_id: Optional[str] = None,
    override_result: Optional[str] = None,
    marcador_final: Optional[str] = None,
    corners_finales: Optional[int] = None,
    tarjetas_finales: Optional[int] = None,
) -> Dict[str, Any]:
    """Liquida partidos FINALIZADOS con pick congelado y en PENDIENTE_CIERRE (PDF 2 §7)."""
    conn = get_conn()
    results = []
    try:
        if match_id:
            rows = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchall()
        elif date:
            rows = conn.execute(
                """
                SELECT * FROM matches
                WHERE match_date = ?
                  AND estado_partido = 'FINALIZADO'
                  AND pick_usuario IS NOT NULL
                  AND pick_usuario != ''
                  AND estado_liquidacion = 'PENDIENTE_CIERRE'
                """,
                (date,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM matches
                WHERE estado_partido = 'FINALIZADO'
                  AND pick_usuario IS NOT NULL
                  AND estado_liquidacion = 'PENDIENTE_CIERRE'
                """
            ).fetchall()

        now_iso = dt.datetime.now().isoformat(timespec="seconds")
        for r in rows:
            mf = marcador_final if marcador_final is not None else r["marcador_final"]
            cf = corners_finales if corners_finales is not None else r["corners_finales"]
            tf = tarjetas_finales if tarjetas_finales is not None else r["tarjetas_finales"]
            outcome = override_result or evaluate_pick_outcome(r["pick_usuario"], mf, cf, tf)
            conn.execute(
                """
                UPDATE matches SET
                    estado_liquidacion = ?,
                    marcador_final = ?,
                    corners_finales = ?,
                    tarjetas_finales = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (outcome, mf, cf, tf, now_iso, r["id"]),
            )
            results.append(
                {
                    "id": r["id"],
                    "partido": r["partido"],
                    "pick_usuario": r["pick_usuario"],
                    "resultado": outcome,
                    "marcador_final": mf,
                }
            )
        conn.commit()
    finally:
        conn.close()
    return {"settled_count": len(results), "items": results}


def get_dashboard_analytics(days: int = 30) -> Dict[str, Any]:
    """Calcula métricas acumuladas (Escalera vs Superlibre, A vs B, tendencia, ligas y arrastre)."""
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM matches ORDER BY kickoff_iso ASC").fetchall()
    finally:
        conn.close()

    today_str = dt.date.today().isoformat()
    cutoff = (dt.date.today() - dt.timedelta(days=max(1, days) - 1)).isoformat()

    all_items = [dict(r) for r in rows]
    period_items = [m for m in all_items if m["match_date"] >= cutoff]

    prev_pending_settle = sum(
        1
        for m in all_items
        if m["match_date"] < today_str
        and m["estado_partido"] == "FINALIZADO"
        and m.get("pick_usuario")
        and m["estado_liquidacion"] == "PENDIENTE_CIERRE"
    )
    exceptions_count = sum(
        1
        for m in all_items
        if m["estado_emparejamiento"] == "REVISAR_MATCH"
        or m["estado_auditoria"] in ("REVISAR", "REAUDITAR")
    )

    today_items = [m for m in all_items if m["match_date"] == today_str]
    t_verde = sum(1 for m in today_items if m["estado_liquidacion"] == "VERDE")
    t_rojo = sum(1 for m in today_items if m["estado_liquidacion"] == "ROJO")
    t_nulo = sum(1 for m in today_items if m["estado_liquidacion"] == "NULO")
    t_pend = sum(1 for m in today_items if m["estado_liquidacion"] == "PENDIENTE_CIERRE")
    t_hit = round((t_verde / (t_verde + t_rojo)) * 100, 1) if (t_verde + t_rojo) > 0 else 0.0

    # Escalera (Bloque 7) vs Superlibre (Bloque 8)
    esc_picks = [
        m for m in period_items if m.get("pick_usuario") and "Bloque 7" in (m.get("pick_bloque") or "")
    ]
    sup_picks = [
        m for m in period_items if m.get("pick_usuario") and "Bloque 8" in (m.get("pick_bloque") or "")
    ]

    def _calc_strategy(picks: List[Dict[str, Any]]) -> Dict[str, Any]:
        won = sum(1 for m in picks if m["estado_liquidacion"] == "VERDE")
        lost = sum(1 for m in picks if m["estado_liquidacion"] == "ROJO")
        settled = won + lost
        hit = round((won / settled) * 100, 1) if settled > 0 else 0.0
        staked = float(settled)
        returned = sum(
            float(m["pick_cuota"] or m["cuota_actual"] or 1.0)
            for m in picks
            if m["estado_liquidacion"] == "VERDE"
        )
        net = round(returned - staked, 2)
        yld = round((net / staked) * 100, 1) if staked > 0 else 0.0
        # Racha activa
        streak = 0
        for m in reversed(picks):
            if m["estado_liquidacion"] == "VERDE":
                streak += 1
            elif m["estado_liquidacion"] == "ROJO":
                break
        return {
            "total": len(picks),
            "won": won,
            "lost": lost,
            "settled": settled,
            "hit_rate_pct": hit,
            "net_units": net,
            "yield_pct": yld,
            "active_streak": streak,
        }

    esc_stats = _calc_strategy(esc_picks)
    sup_stats = _calc_strategy(sup_picks)

    # Disciplina operativa (% de partidos con Bloque 7 cumplio_reglas = SÍ o N/A no violado)
    b7_total = 0
    b7_compliant = 0
    sup_recommended = 0
    for m in period_items:
        rep = json.loads(m.get("latest_report_json") or "{}")
        r8 = rep.get("reporte_8_bloques") or {}
        b7_ok = (r8.get("bloque_7_escalera") or {}).get("cumplio_reglas_excel")
        if b7_ok in ("SÍ", "NO"):
            b7_total += 1
            if b7_ok == "SÍ":
                b7_compliant += 1
        b8_dec = (r8.get("bloque_8_superlibre") or {}).get("decision", "")
        if b8_dec.startswith("SELLAR"):
            sup_recommended += 1

    esc_stats["rules_compliance_pct"] = (
        round((b7_compliant / b7_total) * 100, 1) if b7_total > 0 else 100.0
    )
    sup_stats["recommended"] = sup_recommended
    sup_stats["executed"] = len(sup_picks)

    # Comparativo Semáforos CALIDAD A vs B
    def _sem_row(label: str) -> Dict[str, Any]:
        grp = [m for m in period_items if m["semaforo_calidad"] == label]
        won = sum(1 for m in grp if m["estado_liquidacion"] == "VERDE")
        lost = sum(1 for m in grp if m["estado_liquidacion"] == "ROJO")
        hit = round((won / (won + lost)) * 100, 1) if (won + lost) > 0 else 0.0
        return {"calidad": label, "total": len(grp), "won": won, "lost": lost, "hit_rate_pct": hit}

    # Tendencia diaria
    by_date: Dict[str, List[Dict[str, Any]]] = {}
    for m in period_items:
        by_date.setdefault(m["match_date"], []).append(m)
    trend = []
    for d_str in sorted(by_date.keys()):
        g = by_date[d_str]
        w = sum(1 for m in g if m["estado_liquidacion"] == "VERDE")
        l = sum(1 for m in g if m["estado_liquidacion"] == "ROJO")
        hit = round((w / (w + l)) * 100, 1) if (w + l) > 0 else 0.0
        trend.append(
            {
                "date": d_str,
                "total": len(g),
                "verde": w,
                "rojo": l,
                "hit_rate_pct": hit,
            }
        )

    # Ranking por ligas (Top 3 / Bottom 2)
    by_league: Dict[str, List[Dict[str, Any]]] = {}
    for m in period_items:
        by_league.setdefault(m["league_tag"], []).append(m)
    league_rows = []
    for lg, g in by_league.items():
        w = sum(1 for m in g if m["estado_liquidacion"] == "VERDE")
        l = sum(1 for m in g if m["estado_liquidacion"] == "ROJO")
        hit = round((w / (w + l)) * 100, 1) if (w + l) > 0 else None
        ev_vals = []
        for m in g:
            rep = json.loads(m.get("latest_report_json") or "{}")
            if rep.get("mejor_ev") is not None:
                ev_vals.append(float(rep["mejor_ev"]))
        avg_ev = round((sum(ev_vals) / len(ev_vals)) * 100, 2) if ev_vals else 0.0
        league_rows.append(
            {
                "league_tag": lg,
                "matches": len(g),
                "won": w,
                "lost": l,
                "hit_rate_pct": hit,
                "avg_ev_pct": avg_ev,
            }
        )
    league_rows.sort(key=lambda x: ((x["hit_rate_pct"] if x["hit_rate_pct"] is not None else -1), x["avg_ev_pct"]), reverse=True)

    return {
        "days": days,
        "today": today_str,
        "carry_over": {
            "prev_pending_settle": prev_pending_settle,
            "exceptions_count": exceptions_count,
        },
        "latest_day": {
            "total": len(today_items),
            "sealed": sum(1 for m in today_items if m.get("pick_usuario")),
            "verde": t_verde,
            "rojo": t_rojo,
            "nulo": t_nulo,
            "pendiente": t_pend,
            "hit_rate_pct": t_hit,
        },
        "escalera": esc_stats,
        "superlibre": sup_stats,
        "semaforos_cmp": [_sem_row("CALIDAD A"), _sem_row("CALIDAD B")],
        "trend": trend,
        "top_leagues": league_rows[:3],
        "bottom_leagues": list(reversed(league_rows[-2:])) if len(league_rows) > 3 else [],
    }


def _detect_market_group(pick_label: str) -> str:
    pl = (pick_label or "").lower()
    if "córner" in pl or "corner" in pl or "tarjeta" in pl:
        return "Córners / Tarjetas"
    if "btts" in pl or "ambos" in pl:
        return "BTTS"
    if "más de" in pl or "menos de" in pl or "over" in pl or "under" in pl:
        return "Goles O/U"
    return "1X2 / Doble Op."


def get_history_balance(match_date: str) -> Dict[str, Any]:
    """Devuelve balance de cierre en modo solo lectura + CLV + Stop-Loss + Calibración + TSV."""
    matches = list_matches_by_date(match_date)
    picks = [m for m in matches if m.get("pick_usuario")]
    verde = sum(1 for m in picks if m["estado_liquidacion"] == "VERDE")
    rojo = sum(1 for m in picks if m["estado_liquidacion"] == "ROJO")
    nulo = sum(1 for m in picks if m["estado_liquidacion"] == "NULO")
    pend = sum(1 for m in picks if m["estado_liquidacion"] == "PENDIENTE_CIERRE")

    staked = float(verde + rojo)
    returned = sum(
        float(m["pick_cuota"] or m["cuota_actual"] or 1.0)
        for m in picks
        if m["estado_liquidacion"] == "VERDE"
    )
    net = round(returned - staked, 2)
    roi = round((net / staked) * 100, 1) if staked > 0 else 0.0

    # Stop-Loss diario configurable
    cfg = get_settings()
    stop_loss_u = float(cfg.get("daily_stop_loss_u", -3.0))
    stop_loss_triggered = net <= stop_loss_u and staked > 0

    # CLV promedio (Closing Line Value)
    clv_vals = []
    for m in picks:
        pick_c = m.get("pick_cuota")
        close_c = m.get("cuota_actual")
        if pick_c and close_c and float(close_c) > 1.0:
            clv_vals.append(((float(pick_c) / float(close_c)) - 1.0) * 100.0)
    avg_clv_pct = round(sum(clv_vals) / len(clv_vals), 2) if clv_vals else 0.0

    # Calibración por mercado
    calib_map: Dict[str, Dict[str, Any]] = {}
    for grp in ("1X2 / Doble Op.", "BTTS", "Goles O/U", "Córners / Tarjetas"):
        calib_map[grp] = {"mercado": grp, "total": 0, "verde": 0, "rojo": 0, "net_units": 0.0, "hit_rate_pct": 0.0}
    for m in picks:
        grp = _detect_market_group(m.get("pick_usuario") or "")
        row = calib_map[grp]
        row["total"] += 1
        if m["estado_liquidacion"] == "VERDE":
            row["verde"] += 1
            c = float(m.get("pick_cuota") or m.get("cuota_actual") or 1.0)
            row["net_units"] = round(row["net_units"] + (c - 1.0), 2)
        elif m["estado_liquidacion"] == "ROJO":
            row["rojo"] += 1
            row["net_units"] = round(row["net_units"] - 1.0, 2)
    for row in calib_map.values():
        settled = row["verde"] + row["rojo"]
        row["hit_rate_pct"] = round((row["verde"] / settled) * 100, 1) if settled > 0 else 0.0

    def _split(bloque_key: str) -> Dict[str, Any]:
        sub = [m for m in picks if bloque_key in (m.get("pick_bloque") or "")]
        w = sum(1 for m in sub if m["estado_liquidacion"] == "VERDE")
        l = sum(1 for m in sub if m["estado_liquidacion"] == "ROJO")
        stk = float(w + l)
        ret = sum(float(m["pick_cuota"] or m["cuota_actual"] or 1.0) for m in sub if m["estado_liquidacion"] == "VERDE")
        n = round(ret - stk, 2)
        return {
            "total": len(sub),
            "verde": w,
            "rojo": l,
            "hit_rate_pct": round((w / stk) * 100, 1) if stk > 0 else 0.0,
            "net_units": n,
            "yield_pct": round((n / stk) * 100, 1) if stk > 0 else 0.0,
        }

    # TSV output for Google Sheets / Excel copy
    tsv_lines = ["Fecha\tHora\tLiga\tPartido\tCalidad\tPick\tCuota\tEstrategia\tResultado\tUnidades"]
    for m in matches:
        res = m["estado_liquidacion"]
        cuota = m.get("pick_cuota") or m.get("cuota_actual") or ""
        if m.get("pick_usuario") and res == "VERDE" and cuota:
            units = f"+{float(cuota) - 1.0:.2f}"
        elif m.get("pick_usuario") and res == "ROJO":
            units = "-1.00"
        else:
            units = "0.00"
        tsv_lines.append(
            f"{m['match_date']}\t{m['kickoff_hhmm']}\t{m['league_tag']}\t{m['partido']}\t"
            f"{m['semaforo_calidad']}\t{m.get('pick_usuario') or ''}\t{cuota}\t"
            f"{m.get('pick_bloque') or ''}\t{res}\t{units}"
        )

    return {
        "date": match_date,
        "readonly": match_date < dt.date.today().isoformat(),
        "balance": {
            "total_matches": len(matches),
            "total_picks": len(picks),
            "units_staked": round(staked, 2),
            "units_returned": round(returned, 2),
            "net_units": net,
            "roi_pct": roi,
            "verde": verde,
            "rojo": rojo,
            "nulo": nulo,
            "pendiente_cierre": pend,
            "avg_clv_pct": avg_clv_pct,
            "stop_loss_u": stop_loss_u,
            "stop_loss_triggered": stop_loss_triggered,
        },
        "escalera": _split("Bloque 7"),
        "superlibre": _split("Bloque 8"),
        "calibracion_mercados": list(calib_map.values()),
        "matches": matches,
        "tsv_text": "\n".join(tsv_lines),
    }


def get_exceptions() -> Dict[str, Any]:
    """Devuelve conflictos de nombres (REVISAR_MATCH) y retenciones/fallos de datos."""
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM matches ORDER BY kickoff_iso ASC").fetchall()
    finally:
        conn.close()

    name_conflicts: List[Dict[str, Any]] = []
    data_failures = []
    for r in rows:
        item = _serialize_match_row(r, include_report=False)
        if item["estado_auditoria"] in ("REVISAR", "REAUDITAR") or item["semaforo_calidad"] in ("REVISAR", "REAUDITAR"):
            det = str(item["emparejamiento_detalle"] or "")
            if det.startswith("[") and "]" in det:
                code = det[1:det.index("]")].strip() or "REAUDITAR"
            elif item["semaforo_calidad"] == "REVISAR":
                code = "FALTA_MERCADO"
            else:
                code = "REAUDITAR"
            data_failures.append(
                {
                    "id": item["id"],
                    "partido": item["partido"],
                    "league_tag": item["league_tag"],
                    "error_code": code,
                    "detalle": item["emparejamiento_detalle"] or item["cambio_motivo"] or "Revisión manual requerida.",
                    "updated_at": item["updated_at"],
                }
            )
    return {
        "total": len(data_failures),
        "name_conflicts": name_conflicts,
        "data_failures": data_failures,
    }


def seed_initial_data() -> None:
    """Siembra 3 partidos realistas basados en los PDFs y capturas solo si la DB está vacía."""
    conn = get_conn()
    try:
        count = conn.execute("SELECT COUNT(*) AS c FROM matches").fetchone()["c"]
        if count > 0:
            return
    finally:
        conn.close()

    today = dt.date.today().isoformat()

    # 1. Fulham vs. Arsenal (Ejemplo exacto PDF 1 §6 + Captura 2 — 2 pasadas con Diff)
    fulham_base = MatchInput(
        match_id="fulham-arsenal",
        partido="Fulham vs. Arsenal",
        equipo_local="Fulham",
        equipo_visita="Arsenal",
        operator_match_name="Fulham vs Arsenal",
        liga="Premier League",
        league_tag="ENG-PL",
        fecha_hora=f"{today}T14:30:00",
        estado_partido="PENDIENTE",
        clima={
            "temperatura_c": 14,
            "precipitacion_pct": 10,
            "viento_kmh": 11,
            "condicion": "Nublado leve",
            "adverso": False,
        },
        sofascore_ia={
            "prob_1x2": {"1": 0.11, "X": 0.22, "2": 0.67},
            "goles_prob": {
                "under_1_5": 0.26,
                "over_1_5": 0.74,
                "under_2_5": 0.52,
                "over_2_5": 0.48,
                "over_3_5": 0.27,
            },
            "btts_ia": {"pick": "No", "confianza": 0.58},
            "marcadores_top": [
                {"marcador": "0-2", "probabilidad": 0.142},
                {"marcador": "0-1", "probabilidad": 0.131},
                {"marcador": "1-2", "probabilidad": 0.098},
            ],
            "estimados_ia": {"tarjetas_amarillas": 3.8, "corners_totales": 9.4},
            "resumen_ia": "Arsenal lidera con solidez defensiva y domina los indicadores de xG. Fulham acumula 10 partidos sin ganar y 3 sin anotar, con bajas sensibles en línea ofensiva.",
        },
        contexto={
            "tabla": [
                {"posicion": 1, "equipo": "Arsenal", "pj": 18, "dif": 22, "pts": 43},
                {"posicion": 16, "equipo": "Fulham", "pj": 18, "dif": -9, "pts": 15},
            ],
            "racha_local": {
                "ultimos_10": "0V-4E-6D",
                "gf": 7,
                "gc": 18,
                "detalle_ultimos_5": ["D", "E", "D", "D", "E"],
                "nota": "10 sin ganar, 3 sin anotar.",
            },
            "racha_visita": {
                "ultimos_10": "8V-1E-1D",
                "gf": 21,
                "gc": 6,
                "detalle_ultimos_5": ["V", "V", "E", "V", "V"],
                "nota": "Sólido atrás y gran eficacia a balón parado.",
            },
            "h2h": [
                {"fecha": "2026-04-12", "anio": 2026, "local": "Arsenal", "visitante": "Fulham", "marcador": "2-0"},
                {"fecha": "2025-11-08", "anio": 2025, "local": "Fulham", "visitante": "Arsenal", "marcador": "0-2"},
                {"fecha": "2024-12-08", "anio": 2024, "local": "Fulham", "visitante": "Arsenal", "marcador": "1-1"},
                {"fecha": "2019-01-01", "anio": 2019, "local": "Arsenal", "visitante": "Fulham", "marcador": "4-1"},
            ],
            "bajas_clave": [
                {"equipo": "Fulham", "jugador": "R. Jiménez", "rol": "ofensiva", "motivo": "Lesión muscular", "impacto_alto": True},
                {"equipo": "Fulham", "jugador": "S. Lukić", "rol": "contención", "motivo": "Suspensión amarillas", "impacto_alto": True},
                {"equipo": "Fulham", "jugador": "A. Robinson", "rol": "defensa", "motivo": "Duda física", "impacto_alto": False},
            ],
            "arbitro": {
                "nombre": "Michael Oliver",
                "partidos_temporada": 13,
                "amarillas_promedio": 3.7,
                "rojas_promedio": 0.1,
                "penales_promedio": 0.2,
                "delta_amarillas": -0.3,
                "delta_rojas": 0.0,
                "delta_penales": -0.1,
                "historico_local": {"amarillas": 1.9, "rojas": 0.0, "penales": 0.1},
                "historico_visita": {"amarillas": 1.6, "rojas": 0.0, "penales": 0.1},
            },
            "nota_contexto": "Veto total para Fulham por racha negativa y 3 bajas relevantes.",
        },
        stats={
            "global_stats": {
                "gf_local": 0.9,
                "gc_local": 1.6,
                "gf_visita": 1.7,
                "gc_visita": 0.9,
                "corners_local": 4.2,
                "corners_visita": 6.4,
                "tarjetas_local": 2.3,
                "tarjetas_visita": 1.7,
                "comparativa": [
                    {"metric": "Goles por partido", "local": 0.9, "visita": 1.7},
                    {"metric": "Goles recibidos", "local": 1.6, "visita": 0.9},
                    {"metric": "Grandes ocasiones", "local": 1.4, "visita": 2.8},
                    {"metric": "Disparos por partido", "local": 10.6, "visita": 15.9},
                    {"metric": "Tiros a puerta", "local": 3.2, "visita": 5.8},
                    {"metric": "Tiros de esquina", "local": 4.2, "visita": 6.4},
                    {"metric": "Posesión de pelota", "local": 44, "visita": 59, "unit": "%"},
                    {"metric": "Tarjetas amarillas", "local": 2.3, "visita": 1.7},
                ],
            },
            "split_sede": {
                "gf_local_casa": 0.9,
                "gc_local_casa": 2.0,
                "gf_visita_fuera": 1.1,
                "gc_visita_fuera": 0.9,
            },
        },
        triunfobet={
            "fuente": "Triunfobet",
            "1x2": {"1": 6.00, "X": 3.90, "2": 1.58},
            "doble_oportunidad": {"1X": 2.22, "12": 1.24, "X2": 1.14},
            "btts": {"Si": 2.00, "No": 1.76},
            "goles_ou": {
                "1.5": (1.30, 3.40),
                "2.5": (1.94, 1.88),
                "3.5": (3.25, 1.33),
            },
            "corners_ou": {"7.5": (1.28, 3.35), "9.5": (1.85, 1.88)},
            "tarjetas_ou": {"3.5": (1.72, 2.05)},
            "bet_builder_legs": [
                {"mercado": "2 (Arsenal)", "cuota": 1.55},
                {"mercado": "Más de 7.5 córners", "cuota": 1.28},
            ],
            "bet_builder_cuota_real": 1.86,
        },
        alineaciones={
            "estado": "POSIBLES",
            "titulares_local": ["Leno", "Tete", "Andersen", "Bassey", "Castagne", "Reed", "Pereira", "Iwobi", "Traoré", "Muniz", "Smith Rowe"],
            "titulares_visita": ["Raya", "Timber", "Saliba", "Gabriel", "Calafiori", "Rice", "Ødegaard", "Merino", "Saka", "Havertz", "Martinelli"],
            "jugadores_clave_confirmados": ["Saka", "Ødegaard", "Saliba", "Rice"],
            "bajas_confirmadas": ["R. Jiménez"],
        },
    )
    save_audit_pass(
        fulham_base,
        match_id="fulham-arsenal",
        pass_label="Audición 1 · 04:00",
        created_at_override=f"{today}T04:00:00",
    )

    # Pasada 2: Alineaciones confirmadas + ajuste de cuota (1.58 -> 1.55 exacto PDF 1)
    fulham_p2 = fulham_base.model_copy(deep=True)
    fulham_p2.triunfobet.odds_1x2 = {"1": 6.33, "X": 4.00, "2": 1.55}
    fulham_p2.alineaciones.estado = "CONFIRMADAS"
    fulham_p2.alineaciones.bajas_confirmadas = ["R. Jiménez", "S. Lukić"]
    save_audit_pass(
        fulham_p2,
        match_id="fulham-arsenal",
        pass_label="Audición 2 · 13:45 [Alineaciones]",
        created_at_override=f"{today}T13:45:00",
    )
    freeze_user_pick(
        "fulham-arsenal",
        "2 (Gana Visitante) @ 1.55",
        1.55,
        "Bloque 7 (Escalera)",
        "Cumple rango 1.25–1.60, EV+ y margen limpio.",
    )

    # 2. Aston Villa vs. Liverpool (Inspirado en Captura 1 Sofascore Pro — FINALIZADO)
    villa = MatchInput(
        match_id="aston-villa-liverpool",
        partido="Aston Villa vs. Liverpool",
        equipo_local="Aston Villa",
        equipo_visita="Liverpool",
        operator_match_name="Aston Villa vs Liverpool",
        liga="Premier League",
        league_tag="ENG-PL",
        fecha_hora=f"{today}T10:15:00",
        estado_partido="FINALIZADO",
        marcador_final="2-5",
        corners_finales=11,
        tarjetas_finales=4,
        clima={
            "temperatura_c": 11,
            "precipitacion_pct": 25,
            "viento_kmh": 14,
            "condicion": "Lluvia ligera",
            "adverso": False,
        },
        sofascore_ia={
            "prob_1x2": {"1": 0.45, "X": 0.29, "2": 0.26},
            "goles_prob": {
                "under_1_5": 0.13,
                "over_1_5": 0.87,
                "under_2_5": 0.37,
                "over_2_5": 0.63,
                "over_3_5": 0.40,
            },
            "btts_ia": {"pick": "Sí", "confianza": 0.65},
            "marcadores_top": [
                {"marcador": "1-1", "probabilidad": 0.121},
                {"marcador": "2-1", "probabilidad": 0.088},
                {"marcador": "1-2", "probabilidad": 0.075},
            ],
            "estimados_ia": {"tarjetas_amarillas": 4.0, "corners_totales": 11.0},
            "resumen_ia": "Se prevé que ambos equipos anoten; Aston Villa promedia 1.8 goles y Liverpool 1.4, con bajas sensibles en la zaga visitante (Van Dijk y Kerkez).",
        },
        contexto={
            "tabla": [
                {"posicion": 5, "equipo": "Liverpool", "pj": 17, "dif": 7, "pts": 30},
                {"posicion": 7, "equipo": "Aston Villa", "pj": 17, "dif": 8, "pts": 28},
            ],
            "racha_local": {
                "ultimos_10": "4V-5E-1D",
                "gf": 18,
                "gc": 11,
                "detalle_ultimos_5": ["V", "V", "V", "E", "V"],
                "nota": "3 victorias seguidas sin recibir goles.",
            },
            "racha_visita": {
                "ultimos_10": "5V-3E-2D",
                "gf": 17,
                "gc": 13,
                "detalle_ultimos_5": ["V", "E", "D", "V", "V"],
                "nota": "Invicto en 4 pero sin dejar el arco en cero en 3.",
            },
            "h2h": [
                {"fecha": "2025-10-25", "anio": 2025, "local": "Aston Villa", "visitante": "Liverpool", "marcador": "4-2"},
                {"fecha": "2025-05-11", "anio": 2025, "local": "Liverpool", "visitante": "Aston Villa", "marcador": "2-0"},
                {"fecha": "2024-12-29", "anio": 2024, "local": "Aston Villa", "visitante": "Liverpool", "marcador": "2-2"},
            ],
            "bajas_clave": [
                {"equipo": "Liverpool", "jugador": "Virgil van Dijk", "rol": "defensa", "motivo": "Lesión rodilla", "impacto_alto": True},
                {"equipo": "Liverpool", "jugador": "Miloš Kerkez", "rol": "defensa", "motivo": "Amarillas acumuladas", "impacto_alto": False},
                {"equipo": "Aston Villa", "jugador": "Victor Lindelöf", "rol": "defensa", "motivo": "Isquiotibiales", "impacto_alto": False},
                {"equipo": "Aston Villa", "jugador": "João Gomes", "rol": "contención", "motivo": "Tarjeta roja", "impacto_alto": True},
            ],
            "arbitro": {
                "nombre": "Andy Madley",
                "partidos_temporada": 11,
                "amarillas_promedio": 4.1,
                "rojas_promedio": 0.0,
                "penales_promedio": 0.4,
                "delta_amarillas": 0.8,
                "delta_rojas": -0.2,
                "delta_penales": 0.1,
                "historico_local": {"amarillas": 2.0, "rojas": 0.1, "penales": 0.1},
                "historico_visita": {"amarillas": 1.9, "rojas": 0.0, "penales": 0.0},
            },
            "nota_contexto": "Duelo directo por puestos europeos separados por 2 puntos.",
        },
        stats={
            "global_stats": {
                "gf_local": 1.8,
                "gc_local": 1.4,
                "gf_visita": 1.4,
                "gc_visita": 1.0,
                "corners_local": 4.7,
                "corners_visita": 6.6,
                "tarjetas_local": 2.4,
                "tarjetas_visita": 2.5,
                "comparativa": [
                    {"metric": "Goles por partido", "local": 1.8, "visita": 1.4},
                    {"metric": "Goles recibidos", "local": 1.4, "visita": 1.0},
                    {"metric": "Grandes ocasiones", "local": 2.5, "visita": 2.8},
                    {"metric": "Disparos por partido", "local": 14.1, "visita": 17.9},
                    {"metric": "Tiros a puerta", "local": 4.5, "visita": 5.4},
                    {"metric": "Tiros de esquina", "local": 4.7, "visita": 6.6},
                    {"metric": "Posesión de pelota", "local": 50, "visita": 55, "unit": "%"},
                    {"metric": "Tarjetas amarillas", "local": 2.4, "visita": 2.5},
                ],
            },
            "split_sede": {
                "gf_local_casa": 1.4,
                "gc_local_casa": 1.2,
                "gf_visita_fuera": 1.5,
                "gc_visita_fuera": 1.1,
            },
        },
        triunfobet={
            "fuente": "Triunfobet",
            "1x2": {"1": 2.30, "X": 3.55, "2": 3.10},
            "doble_oportunidad": {"1X": 1.38, "12": 1.28, "X2": 1.62},
            "btts": {"Si": 1.62, "No": 2.25},
            "goles_ou": {
                "1.5": (1.22, 4.10),
                "2.5": (1.68, 2.18),
                "3.5": (2.60, 1.48),
            },
            "corners_ou": {"9.5": (1.65, 2.15), "10.5": (1.92, 1.85)},
            "tarjetas_ou": {"3.5": (1.62, 2.20)},
        },
        alineaciones={"estado": "CONFIRMADAS"},
    )
    save_audit_pass(
        villa,
        match_id="aston-villa-liverpool",
        pass_label="Audición 1 · 08:30 [Alineaciones]",
        created_at_override=f"{today}T08:30:00",
    )
    freeze_user_pick(
        "aston-villa-liverpool",
        "BTTS — Sí @ 1.62",
        1.62,
        "Bloque 8 (Superlibre)",
        "Listo para liquidar con botón Liquidar / Verificar.",
    )

    # 3. Inter vs. Napoli (Demuestra estado REVISAR_MATCH de emparejamiento)
    inter = MatchInput(
        match_id="inter-napoli",
        partido="Inter vs. Napoli",
        equipo_local="Inter",
        equipo_visita="Napoli",
        operator_match_name="F.C. Amb. Milano vs SSC Partenope",
        liga="Serie A",
        league_tag="ITA-SA",
        fecha_hora=f"{today}T16:45:00",
        estado_partido="PENDIENTE",
        clima={
            "temperatura_c": 9,
            "precipitacion_pct": 65,
            "viento_kmh": 22,
            "condicion": "Lluvia intensa",
            "adverso": True,
        },
        sofascore_ia={
            "prob_1x2": {"1": 0.48, "X": 0.29, "2": 0.23},
            "goles_prob": {"under_1_5": 0.31, "under_2_5": 0.56, "over_2_5": 0.44},
            "btts_ia": {"pick": "No", "confianza": 0.54},
            "marcadores_top": [
                {"marcador": "1-0", "probabilidad": 0.135},
                {"marcador": "1-1", "probabilidad": 0.122},
            ],
            "estimados_ia": {"tarjetas_amarillas": 4.9, "corners_totales": 9.8},
            "resumen_ia": "Partido táctico con lluvia prevista; ligero favoritismo local pero margen ajustado en 1X2.",
        },
        contexto={
            "tabla": [
                {"posicion": 2, "equipo": "Inter", "pj": 17, "dif": 21, "pts": 38},
                {"posicion": 3, "equipo": "Napoli", "pj": 17, "dif": 16, "pts": 36},
            ],
            "racha_local": {"ultimos_10": "6V-3E-1D", "gf": 19, "gc": 8, "detalle_ultimos_5": ["V", "E", "V", "V", "E"]},
            "racha_visita": {"ultimos_10": "6V-2E-2D", "gf": 15, "gc": 9, "detalle_ultimos_5": ["V", "D", "V", "E", "V"]},
            "h2h": [
                {"fecha": "2025-11-10", "anio": 2025, "local": "Inter", "visitante": "Napoli", "marcador": "1-1"},
                {"fecha": "2025-03-02", "anio": 2025, "local": "Napoli", "visitante": "Inter", "marcador": "1-1"},
            ],
            "bajas_clave": [],
            "arbitro": {"nombre": "Daniele Orsato", "partidos_temporada": 9, "amarillas_promedio": 5.1, "rojas_promedio": 0.2, "penales_promedio": 0.3},
        },
        stats={
            "global_stats": {
                "gf_local": 1.9,
                "gc_local": 0.8,
                "gf_visita": 1.5,
                "gc_visita": 0.9,
                "comparativa": [
                    {"metric": "Goles por partido", "local": 1.9, "visita": 1.5},
                    {"metric": "Goles recibidos", "local": 0.8, "visita": 0.9},
                    {"metric": "Disparos por partido", "local": 15.2, "visita": 12.8},
                    {"metric": "Posesión de pelota", "local": 54, "visita": 51, "unit": "%"},
                ],
            },
            "split_sede": {
                "gf_local_casa": 2.1,
                "gc_local_casa": 0.7,
                "gf_visita_fuera": 1.3,
                "gc_visita_fuera": 1.0,
            },
        },
        triunfobet={
            "fuente": "Triunfobet",
            "1x2": {"1": 2.05, "X": 3.25, "2": 3.55},
            "doble_oportunidad": {"1X": 1.28, "12": 1.31, "X2": 1.72},
            "btts": {"Si": 1.88, "No": 1.84},
            "goles_ou": {"2.5": (2.05, 1.76)},
        },
        alineaciones={"estado": "NO_DISPONIBLE"},
        clima_adverso=True,
    )
    save_audit_pass(
        inter,
        match_id="inter-napoli",
        pass_label="Audición 1 · 04:05",
        created_at_override=f"{today}T04:05:00",
    )
