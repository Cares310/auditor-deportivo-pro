from __future__ import annotations

import datetime as dt
import io
import sys
from pathlib import Path

from openpyxl import load_workbook

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import (
    apply_radar_veto,
    compute_pass_diff,
    get_conn,
    get_dashboard_analytics,
    get_exceptions,
    get_history_balance,
    get_settings,
    init_db,
    save_audit_pass,
    save_radar_signals,
    save_settings,
    seed_initial_data,
    settle_matches,
    update_match_odds,
)
from excel_exporter import export_date_excel
from live_data import LEAGUE_CATALOG, american_to_decimal
from matcher import delete_alias, match_entity, save_alias
from media_resolver import is_allowed_media_url
from updater import parse_version
from math_engine import auditar_partido, calc_kelly_stake, calc_novig_dict, calcular_poisson, classify_margin
from models import MatchInput
from news_radar import classify_signal, parse_rss_xml


def _fulham_arsenal_input() -> MatchInput:
    return MatchInput(
        partido="Fulham vs. Arsenal",
        equipo_local="Fulham",
        equipo_visita="Arsenal",
        liga="Premier League",
        league_tag="ENG-PL",
        fecha_hora=f"{dt.date.today().isoformat()}T14:30:00",
        sofascore_ia={
            "prob_1x2": {"1": 0.11, "X": 0.22, "2": 0.67},
            "goles_prob": {"under_1_5": 0.26, "over_2_5": 0.48},
            "btts_ia": {"pick": "No", "confianza": 0.58},
        },
        stats={
            "global_stats": {"gf_local": 0.9, "gc_local": 1.6, "gf_visita": 1.7, "gc_visita": 0.9},
            "split_sede": {"gf_local_casa": 0.9, "gc_local_casa": 2.0, "gf_visita_fuera": 1.1, "gc_visita_fuera": 0.9},
        },
        triunfobet={
            "fuente": "Triunfobet",
            "1x2": {"1": 6.33, "X": 4.00, "2": 1.55},
            "doble_oportunidad": {"1X": 2.25, "12": 1.23, "X2": 1.13},
            "btts": {"Si": 2.00, "No": 1.76},
            "goles_ou": {"1.5": (1.30, 3.40), "2.5": (1.94, 1.88), "3.5": (3.25, 1.33)},
        },
    )


def _calidad_a_v21_input() -> MatchInput:
    m = _fulham_arsenal_input()
    m.triunfobet.fuente = "SofaScore PRO"
    m.alineaciones.estado = "CONFIRMADAS"
    m.triunfobet.odds_1x2 = {"1": 1.42, "X": 4.90, "2": 9.50}
    m.sofascore_ia.prob_1x2 = {"1": 0.754, "X": 0.166, "2": 0.080}
    m.triunfobet.doble_oportunidad = {}
    m.triunfobet.btts = {}
    m.triunfobet.goles_ou = {}
    return m


def test_fulham_arsenal_matches_pdf1():
    # v2.2.0: coherencia obligatoria B6 ↔ B7 (si B7 aprueba X2 @ 1.13, B6 es al menos CALIDAD B · LA MENOS MALA)
    res = auditar_partido(_fulham_arsenal_input())
    # Overround 1X2 = 1/6.33 + 1/4.00 + 1/1.55 - 1 ≈ 0.0531 (5.31%)
    assert abs(res["overround_1x2"] - 0.0531) < 0.002
    assert classify_margin("1x2", res["overround_1x2"]) == "LIMPIO"
    # EV IA crudo de PDF 1 se conserva por fila (Arsenal 0.67*1.55-1 = +3.85%)
    row2 = next(r for r in res["reporte_8_bloques"]["bloque_5_comparativa"]["filas"] if r["key"] == "2")
    assert abs(row2["ev_ia"] - 0.0385) < 0.002
    # C4: P_est = 0.60*61.26 + 0.40*67 = 63.56% -> EV -1.49% (sin lineups confirmadas)
    assert abs(row2["p_est"] - 63.556) < 0.05
    assert abs(row2["ev_pct"] - (-1.488)) < 0.05
    assert res["calidad"] == "CALIDAD B"
    assert res["etiqueta_bloque_6"] == "CALIDAD B · LA MENOS MALA"
    assert res["poisson_split"] is not None
    b7 = res["reporte_8_bloques"]["bloque_7_escalera"]
    assert b7["pick_b7"].startswith("Doble Op. X2 — Cuota: 1.13")
    assert b7["cumplio_reglas_excel"] == "SÍ"
    b8 = res["reporte_8_bloques"]["bloque_8_superlibre"]
    assert b8["tipo_excel"] == "Libre / No-Escalera"
    assert b8["es_alternativa_secundaria"] is True or "SIN VALOR OPERATIVO" in b8["pick_b8"]


def test_margin_thresholds():
    assert classify_margin("1x2", 0.052) == "LIMPIO"
    assert classify_margin("1x2", 0.060) == "ACEPTABLE"
    assert classify_margin("1x2", 0.069) == "CRITICO"
    assert classify_margin("btts_goles", 0.064) == "LIMPIO"
    assert classify_margin("btts_goles", 0.071) == "ACEPTABLE"
    assert classify_margin("btts_goles", 0.075) == "CRITICO"
    assert classify_margin("corners_tarjetas", 0.085) == "LIMPIO"
    assert classify_margin("corners_tarjetas", 0.092) == "ACEPTABLE"
    assert classify_margin("corners_tarjetas", 0.096) == "CRITICO"


def test_ia_sum_alert_forces_sin_pick():
    m = _fulham_arsenal_input()
    m.sofascore_ia.prob_1x2 = {"1": 0.40, "X": 0.40, "2": 0.40}
    res = auditar_partido(m)
    assert res["calidad"] == "SIN PICK"
    assert res["reporte_8_bloques"]["bloque_3_coherencia"]["alerta_ia"] is True


def test_non_triunfobet_source_forces_sin_pick():
    # v2.0.0: SofaScore PRO es fuente verificada; fuentes desconocidas fuerzan SIN PICK
    m_ok = _calidad_a_v21_input()
    assert auditar_partido(m_ok)["calidad"] == "CALIDAD A"

    m_bad = _calidad_a_v21_input()
    m_bad.triunfobet.fuente = "Fuente Desconocida"
    assert auditar_partido(m_bad)["calidad"] == "SIN PICK"


def test_bet_builder_veto():
    m = _fulham_arsenal_input()
    m.triunfobet.bet_builder_legs = [
        {"mercado": "2 (Arsenal)", "cuota": 1.55},
        {"mercado": "Más de 7.5 córners", "cuota": 1.28},
    ]
    # Teórica = 1.984, real = 1.59 -> veto (<1.65 y recorte >15%)
    m.triunfobet.bet_builder_cuota_real = 1.59
    res = auditar_partido(m)
    bb = res["reporte_8_bloques"]["bloque_6_veredicto"]["bet_builder"]
    assert bb["veto"] is True
    assert res["reporte_8_bloques"]["bloque_7_escalera"]["cumplio_reglas_excel"] == "NO"


def test_poisson_matrix_properties():
    p = calcular_poisson(1.5, 1.2)
    s = p["probs"]["1"] + p["probs"]["X"] + p["probs"]["2"]
    assert abs(s - 1.0) < 0.01
    assert len(p["matrix_6x6"]) == 6
    assert len(p["matrix_6x6"][0]) == 6


def test_entity_matcher_4_stages():
    # Stage 1: Normalization
    r1 = match_entity("FC Barcelona", "Barcelona C.F.")
    assert r1["status"] == "MATCH_CONFIRMADO"
    # Stage 2: Alias
    save_alias("test alias club", "Liverpool")
    r2 = match_entity("Liverpool", "Test Alias Club")
    assert r2["status"] == "MATCH_CONFIRMADO"
    # Stage 3: Fuzzy >= 0.88
    r3 = match_entity("Manchester", "Manchestr")
    assert r3["status"] == "MATCH_CONFIRMADO"
    # Stage 4: Fallback REVISAR_MATCH
    r4 = match_entity("Inter", "F.C. Amb. Milano")
    assert r4["status"] == "REVISAR_MATCH"


def test_seed_settlement_and_excel_export():
    from database import list_available_dates, list_matches_by_date

    init_db()
    seed_initial_data()
    dates = list_available_dates()
    target_date = next((d for d in dates if list_matches_by_date(d)), dt.date.today().isoformat())
    xlsx = export_date_excel(target_date)
    wb = load_workbook(io.BytesIO(xlsx))
    assert "Bloque 7 - Escalera" in wb.sheetnames
    assert "Bloque 8 - Superlibre" in wb.sheetnames
    assert "Resumen Jornada" in wb.sheetnames
    assert wb["Bloque 7 - Escalera"].max_row >= 2


def test_diff_engine_detects_odds_shift():
    m1 = _fulham_arsenal_input()
    r1 = auditar_partido(m1)
    prev_pass = {
        "odds_1x2_json": '{"1": 6.33, "X": 4.00, "2": 1.55}',
        "novig_1x2_json": '{"1": 0.15, "X": 0.24, "2": 0.61}',
        "lineup_snapshot_json": '{"estado": "POSIBLES", "bajas_confirmadas": [], "jugadores_clave_confirmados": ["Saka"]}',
        "mejor_ev": 0.0385,
        "calidad": "CALIDAD A",
    }
    m2 = m1.model_copy(deep=True)
    m2.triunfobet.odds_1x2["2"] = 1.44  # delta -0.11 (>= 0.08)
    m2.alineaciones.estado = "CONFIRMADAS"
    m2.alineaciones.bajas_confirmadas = ["S. Lukić"]
    r2 = auditar_partido(m2)
    diff = compute_pass_diff(prev_pass, m2, r2)
    assert diff["critical_change"] is True
    assert diff["odds_deltas"]["2"]["delta"] == -0.11
    assert any("S. Lukić" in c for c in diff["lineup_changes"])


def test_radar_classify_signal():
    alta = classify_signal("Saka ruled out with hamstring tear before clash", "BBC Sport")
    assert alta["severidad"] == "SEÑAL ALTA"
    assert alta["categoria"] == "Lesión / Baja"
    assert alta["fuente_confiable"] is True

    alta_clima = classify_signal("Partido suspendido por tormenta severa", "Marca")
    assert alta_clima["severidad"] == "SEÑAL ALTA"
    assert alta_clima["categoria"] == "Clima / Cancha"

    media = classify_signal("Ödegaard es duda y entrenó aparte hoy", "Diario AS")
    assert media["severidad"] == "SEÑAL MEDIA"
    assert media["fuente_confiable"] is True

    ruido = classify_signal("Los hinchas sueñan con la remontada este domingo", "Blog Fanático")
    assert ruido["severidad"] == "RUIDO"
    assert ruido["fuente_confiable"] is False


def test_radar_parse_rss_xml():
    sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Star striker ruled out for Arsenal - Sky Sports</title>
        <link>https://example.com/1</link>
        <pubDate>Thu, 31 Dec 2026 02:00:00 GMT</pubDate>
        <source>Sky Sports</source>
      </item>
      <item>
        <title>Top 5 goals of the season - Random Blog</title>
        <link>https://example.com/2</link>
        <pubDate>Thu, 31 Dec 2026 01:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""
    items = parse_rss_xml(sample_xml, "Arsenal")
    assert len(items) == 2
    assert items[0]["severidad"] == "SEÑAL ALTA"
    assert items[0]["fuente_confiable"] is True
    assert items[0]["titulo"] == "Star striker ruled out for Arsenal"
    assert items[1]["severidad"] == "RUIDO"
    assert items[1]["fuente"] == "Random Blog"


def test_apply_radar_veto_preserves_poisson_and_adds_pass():
    init_db()
    m = _fulham_arsenal_input()
    m.match_id = "test-radar-veto"
    base = save_audit_pass(m, match_id="test-radar-veto", pass_label="Base Radar Test")
    base_poisson = base["report"]["poisson_global"]
    base_passes = len(base["passes"])

    save_radar_signals("test-radar-veto", {"counts": {"alta": 1, "media": 0, "ruido": 0}, "sugerir_veto": True, "veto_tipo": "bajas", "motivo_veto": "Baja clave confirmada", "items": [], "scanned_at": "2026-12-31T02:45:00", "window_hours": 48})
    ok, msg, updated = apply_radar_veto("test-radar-veto", "bajas", "Baja clave confirmada por BBC")
    assert ok is True
    assert updated is not None
    assert len(updated["passes"]) == base_passes + 1
    assert updated["report"]["reporte_8_bloques"]["bloque_2_contexto"]["bajas_criticas_en_favorito"] is True
    assert updated["report"]["poisson_global"] == base_poisson
    assert updated["radar_signals"] is not None
    # Clean up test row
    from database import get_conn
    conn = get_conn()
    conn.execute("DELETE FROM audit_passes WHERE match_id = ?", ("test-radar-veto",))
    conn.execute("DELETE FROM matches WHERE id = ?", ("test-radar-veto",))
    conn.commit()
    conn.close()


def test_v11_settings_aliases_analytics_history_exceptions():
    init_db()
    seed_initial_data()

    # Settings persistence
    s = save_settings({"odds_drift_threshold": 0.12, "recycle_every_matches": 10})
    assert s["odds_drift_threshold"] == 0.12
    assert get_settings()["recycle_every_matches"] == 10
    save_settings({"odds_drift_threshold": 0.08, "recycle_every_matches": 15})

    # Delete alias
    save_alias("temp delete club", "Liverpool")
    after_del = delete_alias("temp delete club")
    assert "temp delete club" not in after_del

    # Dashboard analytics
    an = get_dashboard_analytics(30)
    assert "escalera" in an and "superlibre" in an
    assert "semaforos_cmp" in an and len(an["semaforos_cmp"]) == 2
    assert "carry_over" in an

    # History balance + TSV
    today = dt.date.today().isoformat()
    hb = get_history_balance(today)
    assert "balance" in hb and "tsv_text" in hb
    assert hb["tsv_text"].startswith("Fecha\tHora\tLiga\tPartido")

    # Exceptions
    exc = get_exceptions()
    assert "name_conflicts" in exc and "data_failures" in exc


def test_v12_leagues_updater_and_odds_edit():
    assert len(LEAGUE_CATALOG) == 9
    names = {lg["name"] for lg in LEAGUE_CATALOG}
    assert {"Premier League", "Championship", "FA Cup", "Ligue 1", "Serie A", "LaLiga", "Liga Portugal Betclic", "Liga MX", "Bundesliga"}.issubset(names)

    assert american_to_decimal("+240") == 3.40
    assert american_to_decimal("-125") == 1.80
    assert american_to_decimal("EVEN") == 2.00

    assert parse_version("v1.2.0") > parse_version("1.1.0")
    assert parse_version("1.2.0") == parse_version("v1.2")

    # update_match_odds recalculates with Triunfobet source
    init_db()
    m = _calidad_a_v21_input()
    m.match_id = "test-odds-edit"
    m.triunfobet.fuente = "DraftKings (Referencia)"
    save_audit_pass(m, match_id="test-odds-edit", pass_label="Ref")
    ok, msg, updated = update_match_odds(
        "test-odds-edit",
        {"fuente": "SofaScore PRO", "odds_1x2": {"1": 1.42, "X": 4.90, "2": 9.50}},
    )
    assert ok is True and updated is not None
    assert updated["report"]["reporte_8_bloques"]["bloque_1_legibilidad"]["fuente_autenticada"] is True
    assert updated["semaforo_calidad"] == "CALIDAD A"
    conn = get_conn()
    conn.execute("DELETE FROM audit_passes WHERE match_id = ?", ("test-odds-edit",))
    conn.execute("DELETE FROM matches WHERE id = ?", ("test-odds-edit",))
    conn.commit()
    conn.close()


def test_v13_dixon_coles_kelly_steam_move_and_clv():
    # Dixon-Coles renormalization & metadata
    p = calcular_poisson(1.4, 1.1)
    assert p["dixon_coles_rho"] == -0.06
    assert abs((p["probs"]["1"] + p["probs"]["X"] + p["probs"]["2"]) - 1.0) < 0.01

    # Fractional Kelly (1/4 Kelly capped at 3%)
    k = calc_kelly_stake(0.67, 1.55, bankroll=100.0, kelly_fraction=0.25, max_stake_pct=3.0)
    assert k["recomendado"] is True
    assert 0.5 < k["pct_banca"] <= 3.0
    k_neg = calc_kelly_stake(0.50, 1.80, bankroll=100.0)
    assert k_neg["recomendado"] is False

    # Steam Move >= 4% implied probability shift
    m1 = _fulham_arsenal_input()
    prev_pass = {
        "odds_1x2_json": '{"1": 6.33, "X": 4.00, "2": 1.55}',
        "novig_1x2_json": '{"1": 0.15, "X": 0.24, "2": 0.61}',
        "lineup_snapshot_json": '{"estado": "POSIBLES", "bajas_confirmadas": [], "jugadores_clave_confirmados": []}',
        "mejor_ev": 0.0385,
        "calidad": "CALIDAD A",
    }
    m2 = m1.model_copy(deep=True)
    m2.triunfobet.odds_1x2["2"] = 1.40  # 1/1.40 - 1/1.55 = 0.0691 (~6.9% steam move)
    diff = compute_pass_diff(prev_pass, m2, auditar_partido(m2))
    assert diff["steam_move"] is True
    assert diff["max_imp_move_pct"] >= 4.0

    # CLV, Stop-Loss & Market Calibration in history balance
    init_db()
    seed_initial_data()
    hb = get_history_balance(dt.date.today().isoformat())
    assert "avg_clv_pct" in hb["balance"]
    assert "stop_loss_triggered" in hb["balance"]
    assert "calibracion_mercados" in hb and len(hb["calibracion_mercados"]) == 4

    # Previa adelantada auto-label when auditing tomorrow's match today
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    m_tmrw = _fulham_arsenal_input()
    m_tmrw.match_id = "test-previa-adelantada"
    m_tmrw.fecha_hora = f"{tomorrow}T15:00:00"
    saved = save_audit_pass(m_tmrw, match_id="test-previa-adelantada")
    assert "Previa adelantada" in saved["passes"][-1]["label"]
    conn = get_conn()
    conn.execute("DELETE FROM audit_passes WHERE match_id = ?", ("test-previa-adelantada",))
    conn.execute("DELETE FROM matches WHERE id = ?", ("test-previa-adelantada",))
    conn.commit()
    conn.close()


def test_v15_media_whitelist_and_cdp_status():
    assert is_allowed_media_url("https://a.espncdn.com/i/teamlogos/soccer/500/359.png") is True
    assert is_allowed_media_url("https://img.sofascore.com/api/v1/team/42/image") is True
    assert is_allowed_media_url("https://r2.thesportsdb.com/images/media/team/badge/test.png") is True
    assert is_allowed_media_url("https://evil.example.com/x.png") is False
    assert is_allowed_media_url("file:///etc/passwd") is False

    from automation.cdp_browser import cdp_browser
    st = cdp_browser.status()
    assert "state" in st and "chromium_found" in st and "user_data_dir" in st


def test_v17_pending_preserve_reaudit_and_finished_block():
    import asyncio
    from fastapi import HTTPException
    from database import get_conn, get_exceptions, init_db, mark_match_reaudit, save_audit_pass
    import main as api_main

    init_db()
    mid_new = "test-v17-pending"
    mid_listo = "test-v17-listo"
    try:
        # 1) Nuevo partido importado de cartelera queda PENDIENTE
        m_pend = _fulham_arsenal_input()
        m_pend.match_id = mid_new
        d_pend = save_audit_pass(
            m_pend,
            match_id=mid_new,
            pass_label="Cartelera SofaScore",
            override_audit_status="PENDIENTE",
            override_calidad="PENDIENTE",
        )
        assert d_pend["estado_auditoria"] == "PENDIENTE"
        assert d_pend["semaforo_calidad"] == "PENDIENTE"

        # 2) Partido ya LISTO NO se sobreescribe al re-importar cartelera
        m_listo = _fulham_arsenal_input()
        m_listo.match_id = mid_listo
        d_listo = save_audit_pass(m_listo, match_id=mid_listo)
        assert d_listo["estado_auditoria"] == "LISTO"
        d_sync = save_audit_pass(
            m_listo,
            match_id=mid_listo,
            override_audit_status="PENDIENTE",
            override_calidad="PENDIENTE",
        )
        assert d_sync["estado_auditoria"] == "LISTO"
        assert d_sync["semaforo_calidad"] == d_listo["semaforo_calidad"]

        # 3) mark_match_reaudit aparece en excepciones con código exacto
        d_re = mark_match_reaudit(mid_new, "No aparecieron anclas tras recarga", code="TIMEOUT_SOFASCORE")
        assert d_re is not None and d_re["estado_auditoria"] == "REAUDITAR"
        exc = get_exceptions()
        found = [f for f in exc["data_failures"] if f["id"] == mid_new]
        assert len(found) == 1 and found[0]["error_code"] == "TIMEOUT_SOFASCORE"

        # 4) /api/matches/{id}/reaudit devuelve HTTP 409 si FINALIZADO
        conn = get_conn()
        conn.execute("UPDATE matches SET estado_partido = 'FINALIZADO' WHERE id = ?", (mid_listo,))
        conn.commit()
        conn.close()
        try:
            asyncio.run(api_main.reaudit_match(mid_listo))
            assert False, "Debió lanzar HTTPException 409 para partido FINALIZADO"
        except HTTPException as ex:
            assert ex.status_code == 409
    finally:
        conn = get_conn()
        conn.execute("DELETE FROM audit_passes WHERE match_id IN (?, ?)", (mid_new, mid_listo))
        conn.execute("DELETE FROM matches WHERE id IN (?, ?)", (mid_new, mid_listo))
        conn.commit()
        conn.close()


def test_v18_altenar_url_migration_and_auth_pause():
    from database import _normalize_triunfobet_url
    from automation.cdp_browser import cdp_browser

    assert _normalize_triunfobet_url("https://www.triunfobet.com") == "https://triunfobet.com/altenar#/sport/66"
    assert _normalize_triunfobet_url("https://triunfobet.com/") == "https://triunfobet.com/altenar#/sport/66"
    assert _normalize_triunfobet_url("https://triunfobet.com/altenar#/sport/66") == "https://triunfobet.com/altenar#/sport/66"
    assert _normalize_triunfobet_url("") == "https://triunfobet.com/altenar#/sport/66"

    prev_state = cdp_browser.state
    try:
        cdp_browser.trigger_auth_pause("Test auth pause", url="https://www.sofascore.com/")
        assert cdp_browser.status()["state"] == "PAUSADO_AUTENTICACION"
        res = cdp_browser.resume()
        assert res["state"] == "IDLE"
    finally:
        cdp_browser.state = prev_state


def test_v19_english_ai_parser_and_category_map():
    from automation.sofascore_triunfobet import CATEGORY_BY_LEAGUE_TAG, _parse_ai_text

    assert set(CATEGORY_BY_LEAGUE_TAG.values()) == {1, 7, 12, 30, 31, 32, 44}
    sample_en = """
    Sofascore Pro
    AI match forecast
    Generated before kickoff
    Arsenal are expected to control possession and win comfortably against Ipswich at home.
    Full-time win probability
    68% 19% 13%
    Both teams to score
    No 62%
    Under 1.5 28%
    Over 2.5 54%
    Total yellow cards 3.5
    Total corners 10.5
    """
    parsed = _parse_ai_text(sample_en)
    assert parsed["found_ai"] is True
    assert parsed["prob_1x2"] == {"1": 0.68, "X": 0.19, "2": 0.13}
    assert parsed["btts_ia"] == {"pick": "No", "confianza": 0.62}
    assert parsed["goles_prob"]["over_2_5"] == 0.54
    assert parsed["estimados_ia"]["tarjetas_amarillas"] == 3.5
    assert parsed["estimados_ia"]["corners_totales"] == 10.5


def test_v191_american_odds_conversion():
    from automation.sofascore_triunfobet import american_to_decimal

    assert american_to_decimal("-175") == 1.57
    assert american_to_decimal("+320") == 4.2
    assert american_to_decimal("+466") == 5.66
    assert american_to_decimal("-155") == 1.65
    assert american_to_decimal("+120") == 2.2
    assert american_to_decimal("1.85") == 1.85
    assert american_to_decimal("--") is None


def test_v20_sofascore_odds_parser():
    from automation.sofascore_triunfobet import _extract_sofascore_all_odds

    payload = {
        "markets": [
            {
                "marketName": "Full time",
                "choices": [
                    {"name": "1", "fractionalValue": "4/7"},
                    {"name": "X", "fractionalValue": "16/5"},
                    {"name": "2", "fractionalValue": "19/4"},
                ],
            },
            {
                "marketName": "Double chance",
                "choices": [
                    {"name": "1X", "fractionalValue": "1/7"},
                    {"name": "12", "fractionalValue": "1/5"},
                    {"name": "X2", "fractionalValue": "5/4"},
                ],
            },
            {
                "marketName": "Both teams to score",
                "choices": [
                    {"name": "Yes", "fractionalValue": "4/5"},
                    {"name": "No", "fractionalValue": "1/1"},
                ],
            },
            {
                "marketName": "Match goals",
                "choiceGroup": "2.5",
                "choices": [
                    {"name": "Over", "fractionalValue": "4/6"},
                    {"name": "Under", "fractionalValue": "6/5"},
                ],
            },
        ]
    }
    parsed = _extract_sofascore_all_odds(payload)
    assert parsed["1x2"] == {"1": 1.57, "X": 4.2, "2": 5.75}
    assert parsed["doble_oportunidad"]["X2"] == 2.25
    assert parsed["btts"] == {"Si": 1.8, "No": 2.0}
    assert parsed["goles_ou"]["2.5"] == (1.67, 2.2)


def test_v21_six_gates_determinism():
    # C1: 1X2 incompleto u overround fuera de [1.01, 1.25] => REAUDITAR (nunca SIN PICK)
    m_c1 = _calidad_a_v21_input()
    m_c1.triunfobet.odds_1x2 = {"1": 1.42, "X": 4.90}
    r_c1 = auditar_partido(m_c1)
    assert r_c1["calidad"] == "REAUDITAR"
    assert r_c1["etiqueta_bloque_6"] == "REAUDITAR"
    m_c1b = _calidad_a_v21_input()
    m_c1b.triunfobet.odds_1x2 = {"1": 1.20, "X": 3.00, "2": 4.00}  # O = 1.4333
    assert auditar_partido(m_c1b)["calidad"] == "REAUDITAR"

    # C1 binario: BTTS con O_bin = 1/1.50 + 1/1.50 = 1.333 se purga
    m_bin = _calidad_a_v21_input()
    m_bin.triunfobet.btts = {"Si": 1.50, "No": 1.50}
    r_bin = auditar_partido(m_bin)
    keys = {r["key"] for r in r_bin["reporte_8_bloques"]["bloque_5_comparativa"]["filas"]}
    assert "BTTS_Si" not in keys and "BTTS_No" not in keys
    assert len(r_bin["motor_6_compuertas"]["mercados_purgados"]) == 2

    # C4 + C5: CALIDAD A · LA BUENA (P_est 72.44%, EV +2.86%, Score 76.22 >= 68.0, ΔP 5.9% <= 6.0%)
    r_a = auditar_partido(_calidad_a_v21_input())
    assert r_a["etiqueta_bloque_6"] == "CALIDAD A · LA BUENA"
    mp = r_a["mejor_pick"]
    assert mp["key"] == "1"
    assert abs(mp["p_est"] - 72.44) < 0.05
    assert abs(mp["ev_pct"] - 2.865) < 0.05
    assert abs(mp["score"] - 76.22) < 0.05
    assert abs(mp["ira"] - round(mp["ev_pct"] * mp["score"] / 100.0, 3)) < 0.002
    # v2.2.0 Sección 7: cero fórmulas matemáticas crudas en el resumen visible
    assert "ΔP_max" not in r_a["justificacion_logica"]
    assert "λ" not in r_a["justificacion_logica"]
    assert "overround" not in r_a["justificacion_logica"].lower()

    # Con lineups POSIBLES (+12 pts) el mismo pick sigue siendo consistente (nunca contradicción)
    m_b = _calidad_a_v21_input()
    m_b.alineaciones.estado = "POSIBLES"
    m_b.triunfobet.doble_oportunidad = {"1X": 1.10, "12": 1.25, "X2": 3.50}
    r_b = auditar_partido(m_b)
    assert r_b["motor_6_compuertas"]["c4_bono_lineups"] == 12.0
    assert r_b["calidad"] in ("CALIDAD A", "CALIDAD B")

    # C3: ΔP_max > 12% con POSIBLES => SIN PICK (sin elegible B7)
    m_c3 = _calidad_a_v21_input()
    m_c3.alineaciones.estado = "POSIBLES"
    m_c3.sofascore_ia.prob_1x2 = {"1": 0.55, "X": 0.25, "2": 0.20}
    r_c3 = auditar_partido(m_c3)
    assert r_c3["motor_6_compuertas"]["c3_nivel"] == "Incongruencia Grave"
    assert r_c3["calidad"] == "SIN PICK"

    # C6 Bloque 7: con P_est 1X2 >= 70% y DO disponible gana mayor P_est (DO 1X)
    m_b7 = _calidad_a_v21_input()
    m_b7.triunfobet.doble_oportunidad = {"1X": 1.10, "12": 1.25, "X2": 3.50}  # O_bin(1X vs 2) = 1.0144
    r_b7 = auditar_partido(m_b7)
    assert r_b7["reporte_8_bloques"]["bloque_7_escalera"]["pick_b7"].startswith("Doble Op. 1X — Cuota: 1.10")
    # DO 1.12 vs 9.50 => O_bin 0.998 < 1.01 => purgado por C1
    m_p = _calidad_a_v21_input()
    m_p.triunfobet.doble_oportunidad = {"1X": 1.12}
    assert "1X" not in {r["key"] for r in auditar_partido(m_p)["reporte_8_bloques"]["bloque_5_comparativa"]["filas"]}

    # C6 Bloque 8 (v2.2.0): totalmente libre sin piso 1.30 ni techo
    b8_a = r_a["reporte_8_bloques"]["bloque_8_superlibre"]
    assert b8_a["pick_b8"].startswith("1 (Gana Local) — Cuota: 1.42")
    m_h = _calidad_a_v21_input()
    m_h.triunfobet.odds_1x2 = {"1": 1.25, "X": 6.50, "2": 13.0}
    m_h.sofascore_ia.prob_1x2 = {"1": 0.84, "X": 0.11, "2": 0.05}
    b8_h = auditar_partido(m_h)["reporte_8_bloques"]["bloque_8_superlibre"]
    assert b8_h["pick_b8"].startswith("1 (Gana Local) — Cuota: 1.25")


def test_v22_master_acceptance_suite():
    from automation.sofascore_triunfobet import parse_referee_season_stats, validar_fecha_h2h
    from math_engine import calcular_overround_y_novig, generar_matriz_poisson, sanitizar_racha
    from pdf_exporter import PDF_BRAND_FOOTER, build_pdf_filename, generate_match_audit_pdf

    # TEST 1: Exportación PDF con estándar exacto y cero TriunfoBet
    fn = build_pdf_filename("sofa-12345", "2027-01-01")
    assert fn == "Auditor_Deportivo_Pro_SofaScore_PRO_sofa-12345_2027-01-01.pdf"
    init_db()
    m_pdf = _calidad_a_v21_input()
    m_pdf.match_id = "test-v22-pdf"
    detail = save_audit_pass(m_pdf, match_id="test-v22-pdf")
    try:
        pdf_bytes = generate_match_audit_pdf(detail)
        assert pdf_bytes.startswith(b"%PDF-1.4")
        pdf_text = pdf_bytes.decode("latin-1", "ignore")
        assert "triunfobet" not in pdf_text.lower()
        assert "Auditor Deportivo Pro - SofaScore PRO" in pdf_text
        assert "Inteligencia Local de Auditor" in pdf_text
        assert "λ" not in pdf_text and "ΔP" not in pdf_text
    finally:
        conn = get_conn()
        conn.execute("DELETE FROM audit_passes WHERE match_id = ?", ("test-v22-pdf",))
        conn.execute("DELETE FROM matches WHERE id = ?", ("test-v22-pdf",))
        conn.commit()
        conn.close()

    # TEST 2: Máquina de estados auto-cierre tras 3 pasadas sin cambios (ΔEV = 0.00%)
    mid_sm = "test-v22-statemachine"
    try:
        m_sm = _calidad_a_v21_input()
        m_sm.match_id = mid_sm
        m_sm.alineaciones.titulares_local = ["Raya", "Saliba", "Saka"]
        m_sm.alineaciones.titulares_visita = ["Alisson", "Van Dijk", "Salah"]
        d1 = save_audit_pass(m_sm, match_id=mid_sm)
        assert d1["estado_auditoria"] == "LISTO"
        d2 = save_audit_pass(m_sm, match_id=mid_sm)
        assert d2["estado_auditoria"] == "LISTO"
        d3 = save_audit_pass(m_sm, match_id=mid_sm)
        assert d3["estado_auditoria"] == "LISTO_PARA_SELLAR"
    finally:
        conn = get_conn()
        conn.execute("DELETE FROM audit_passes WHERE match_id = ?", (mid_sm,))
        conn.execute("DELETE FROM matches WHERE id = ?", (mid_sm,))
        conn.commit()
        conn.close()

    # TEST 4: Sanitización DOM en Leeds United vs. Everton
    assert sanitizar_racha("OV-2E-3D") == "0V-2E-3D"
    assert sanitizar_racha("(OV-2E-3D)") == "(0V-2E-3D)"
    assert sanitizar_racha("oV-1E-4D") == "0V-1E-4D"
    assert validar_fecha_h2h("2021-00-21") is None
    assert validar_fecha_h2h("2026-12-01") == "2026-12-01"
    ref_dom = "Farai Hallam — Torneo Actual: 4.4 amarillas, 0.2 penales, 12 partidos | Total Trayectoria: 3.7 amarillas, 0.0 penales"
    parsed_ref = parse_referee_season_stats(ref_dom, {"name": "Farai Hallam", "games": 100, "yellowCards": 370})
    assert parsed_ref["amarillas_promedio"] == 4.4
    assert parsed_ref["penales_promedio"] == 0.2

    # TEST 5: Poisson corregido (GF + GC)/2 + Regla Anti-Duplicación cuando faltan splits
    ov, nv1, nvx, nv2 = calcular_overround_y_novig(1.42, 4.90, 9.50)
    assert abs((nv1 + nvx + nv2) - 1.0) < 1e-9
    mat = generar_matriz_poisson(1.5, 1.4)
    assert abs((mat["p_local"] + mat["p_empate"] + mat["p_visita"]) - 1.0) < 0.01
    m_nosplit = _calidad_a_v21_input()
    m_nosplit.stats.split_sede.gf_local_casa = None
    r_nosplit = auditar_partido(m_nosplit)
    assert r_nosplit["poisson_split"] is None
    assert all(row["poisson_split"] is None for row in r_nosplit["reporte_8_bloques"]["bloque_5_comparativa"]["filas"])

    # TEST 6: Corrección Bono EV (EV >= +5% => +25 pts; EV < -2% => -15 pts)
    m_ev5 = _calidad_a_v21_input()
    m_ev5.sofascore_ia.prob_1x2 = {"1": 0.80, "X": 0.13, "2": 0.07}
    r_ev5 = auditar_partido(m_ev5)
    row1 = next(r for r in r_ev5["reporte_8_bloques"]["bloque_5_comparativa"]["filas"] if r["key"] == "1")
    assert row1["ev_pct"] >= 5.0
    assert row1["bono_ev"] == 25.0

    # TEST 7: Coherencia B6 ↔ B7 + Bloque 8 Alternativa Secundaria
    m_coh = _fulham_arsenal_input()
    r_coh = auditar_partido(m_coh)
    assert r_coh["reporte_8_bloques"]["bloque_7_escalera"]["cumplio_reglas_excel"] == "SÍ"
    assert r_coh["calidad"] in ("CALIDAD A", "CALIDAD B")

    # TEST 8: Transición POSIBLES -> CONFIRMADAS (Caso 1 y Caso 2)
    mid_tr1, mid_tr2 = "test-v22-tr-ok", "test-v22-tr-change"
    try:
        m_pos = _calidad_a_v21_input()
        m_pos.alineaciones.estado = "POSIBLES"
        m_pos.alineaciones.titulares_local = ["Raya", "Saliba", "Saka", "Rice"]
        m_pos.alineaciones.titulares_visita = ["Pickford", "Tarkowski"]
        save_audit_pass(m_pos, match_id=mid_tr1)
        m_conf_ok = m_pos.model_copy(deep=True)
        m_conf_ok.alineaciones.estado = "CONFIRMADAS"
        res_ok = save_audit_pass(m_conf_ok, match_id=mid_tr1)
        assert res_ok["report"]["reporte_8_bloques"]["bloque_6_veredicto"]["lineup_verdict_badge"] == "CONFIRMADO CON ONCE TITULAR"

        save_audit_pass(m_pos, match_id=mid_tr2)
        m_conf_bad = m_pos.model_copy(deep=True)
        m_conf_bad.alineaciones.estado = "CONFIRMADAS"
        m_conf_bad.alineaciones.titulares_local = ["Raya", "Saliba", "Trossard", "Rice"]  # falta Saka
        m_conf_bad.alineaciones.bajas_confirmadas = ["Saka"]
        res_bad = save_audit_pass(m_conf_bad, match_id=mid_tr2)
        assert res_bad["report"]["reporte_8_bloques"]["bloque_6_veredicto"]["lineup_verdict_badge"] == "CAMBIO_ONCE_TITULAR"
        assert res_bad["semaforo_calidad"] in ("CALIDAD B", "SIN PICK")
        assert "Saka" in res_bad["report"]["razon"]
    finally:
        conn = get_conn()
        conn.execute("DELETE FROM audit_passes WHERE match_id IN (?, ?)", (mid_tr1, mid_tr2))
        conn.execute("DELETE FROM matches WHERE id IN (?, ?)", (mid_tr1, mid_tr2))
        conn.commit()
        conn.close()

    # TEST 9: Pureza visual (cero fórmulas crudas en campos de texto visibles)
    r_vis = auditar_partido(_calidad_a_v21_input())["reporte_8_bloques"]
    visible_texts = [
        r_vis["bloque_6_veredicto"]["la_buena"],
        r_vis["bloque_6_veredicto"]["la_menos_mala"],
        r_vis["bloque_6_veredicto"]["dinero_real"],
        r_vis["bloque_6_veredicto"]["justificacion_logica"],
        r_vis["bloque_7_escalera"]["motivo_tecnico"],
        r_vis["bloque_8_superlibre"]["motivo"],
    ]
    for txt in visible_texts:
        assert "λ" not in txt and "ΔP" not in txt and "IRA =" not in txt and "LaTeX" not in txt
        assert len(txt) >= 50


def test_v221_golden_extraction_isolation():
    """Golden tests (Jornada 2 de Enero): extracción, sanitización, árbitro temporada actual, Córners IA y aislamiento."""
    from automation.sofascore_triunfobet import apply_sofascore_extraction
    from pdf_exporter import _pdf_safe_text, generate_match_audit_pdf

    # Base "contaminada" simulando arrastre previo de otro encuentro
    def _dirty_base(mid: str, fake_title: str) -> MatchInput:
        m = _calidad_a_v21_input()
        m.match_id = mid
        m.partido = fake_title
        m.equipo_local = "Fake Home"
        m.equipo_visita = "Fake Away"
        m.contexto.arbitro.nombre = "Carlos Muniz Munoz"
        m.contexto.arbitro.partidos_temporada = 471
        m.contexto.bajas_clave = [
            {"equipo": "Otro", "jugador": "Omoruyi", "rol": "defensa", "motivo": "Residual", "impacto_alto": True},
            {"equipo": "Otro", "jugador": "Felici", "rol": "ofensiva", "motivo": "Residual", "impacto_alto": True},
            {"equipo": "Otro", "jugador": "Tzimas", "rol": "ofensiva", "motivo": "Residual", "impacto_alto": True},
            {"equipo": "Otro", "jugador": "Luiz Felipe", "rol": "defensa", "motivo": "Residual", "impacto_alto": True},
            {"equipo": "Otro", "jugador": "Šeško", "rol": "ofensiva", "motivo": "Residual", "impacto_alto": True},
            {"equipo": "Otro", "jugador": "Baleba", "rol": "medio", "motivo": "Residual", "impacto_alto": True},
            {"equipo": "Otro", "jugador": "Ugarte", "rol": "medio", "motivo": "Residual", "impacto_alto": True},
        ]
        m.sofascore_ia.jugadores_clave_local = [{"nombre": "Verbruggen", "posicion": "G"}]
        m.sofascore_ia.jugadores_clave_visita = [{"nombre": "Maguire", "posicion": "D"}, {"nombre": "Shaw", "posicion": "D"}]
        return m

    # Caso 1: Cagliari vs. Genoa
    s1 = {
        "event": {
            "homeTeam": {"id": 2719, "name": "Cagliari"},
            "awayTeam": {"id": 2713, "name": "Genoa"},
            "referee": {"id": 901, "name": "Valerio Crezzini", "games": 76, "yellowCards": 310, "redCards": 14, "penalties": 19},
        },
        "refereeSeasonStats": {"statistics": {"games": 8, "yellowCards": 34, "redCards": 2, "penalties": 1}},
        "lineups": {"confirmed": False, "home": {"players": [], "missingPlayers": []}, "away": {"players": [], "missingPlayers": []}},
        "pregame": {"homeTeam": {"form": "OV-1E-4D", "position": 15, "matches": 18, "value": 18}, "awayTeam": {"form": ["L", "D", "W", "L", "D"], "position": 13, "matches": 18, "value": 20}},
        "h2h": {"events": []},
        "aiText": "AI match forecast\nProbabilidad de victoria\n35% 32% 33%\nTotal de tiros de esquina: 8\n",
        "odds": {
            "markets": [
                {"marketName": "Full time", "choices": [{"name": "1", "fractionalValue": "7/4"}, {"name": "X", "fractionalValue": "2/1"}, {"name": "2", "fractionalValue": "17/10"}]},
            ]
        },
    }
    m1, meta1 = apply_sofascore_extraction(_dirty_base("sofa-cagliari-genoa", "OLD FILE.pdf"), s1)
    assert m1.partido == "Cagliari vs. Genoa"
    assert m1.contexto.racha_local.ultimos_10 == "0V-1E-4D"
    assert m1.sofascore_ia.estimados_ia.corners_totales == 8
    assert m1.contexto.arbitro.nombre == "Valerio Crezzini"
    assert m1.contexto.arbitro.partidos_temporada == 8  # no 76
    bajas1 = {b.jugador for b in m1.contexto.bajas_clave}
    assert not bajas1.intersection({"Omoruyi", "Felici", "Tzimas", "Luiz Felipe", "Šeško", "Baleba", "Ugarte"})
    assert meta1["ai_found"] is True and meta1["odds_status"] == "OK"

    # Caso 2: Rayo Vallecano vs. Atlético Madrid (sin árbitro en ficha => N/D, sin bajas cruzadas, cuotas X @ 4.10 y BTTS Sí @ 1.70)
    s2 = {
        "event": {
            "homeTeam": {"id": 2818, "name": "Rayo Vallecano"},
            "awayTeam": {"id": 2836, "name": "Atlético Madrid"},
        },
        "lineups": {"confirmed": False, "home": {"players": [], "missingPlayers": []}, "away": {"players": [], "missingPlayers": []}},
        "pregame": {"homeTeam": {"form": "1V-2E-2D"}, "awayTeam": {"form": "4V-1E-0D"}},
        "h2h": {"events": []},
        "aiText": "AI match forecast\nFull-time win probability\n19% 25% 56%\nTotal corners\n13\n",
        "odds": {
            "markets": [
                {"marketName": "Full time", "choices": [{"name": "1", "fractionalValue": "4.80"}, {"name": "X", "fractionalValue": "4.10"}, {"name": "2", "fractionalValue": "1.65"}]},
                {"marketName": "Both teams to score", "choices": [{"name": "Yes", "fractionalValue": "1.70"}, {"name": "No", "fractionalValue": "2.10"}]},
            ]
        },
    }
    m2, meta2 = apply_sofascore_extraction(_dirty_base("sofa-rayo-atleti", "OLD"), s2)
    assert m2.partido == "Rayo Vallecano vs. Atlético Madrid"
    assert m2.sofascore_ia.estimados_ia.corners_totales == 13
    assert m2.contexto.arbitro.nombre == "N/D"
    assert m2.contexto.arbitro.partidos_temporada == 0
    assert m2.triunfobet.odds_1x2["X"] == 4.10
    assert m2.triunfobet.btts["Si"] == 1.70
    bajas2 = {b.jugador for b in m2.contexto.bajas_clave}
    assert "Luiz Felipe" not in bajas2 and not bajas2.intersection({"Omoruyi", "Felici", "Tzimas", "Šeško", "Baleba", "Ugarte"})
    assert meta2["ai_found"] is True and meta2["odds_status"] == "OK"

    # Caso 3: Brighton & Hove Albion vs. Manchester United (título fiel, Córners IA = 11, Paul Tierney 12 partidos, claves ofensivas)
    s3 = {
        "event": {
            "homeTeam": {"id": 30, "name": "Brighton & Hove Albion"},
            "awayTeam": {"id": 35, "name": "Manchester United"},
            "referee": {"id": 55, "name": "Paul Tierney", "games": 471, "yellowCards": 1650, "redCards": 60, "penalties": 110},
        },
        "refereeSeasonStats": {"statistics": {"games": 12, "yellowCards": 46, "redCards": 1, "penalties": 3}},
        "lineups": {
            "confirmed": False,
            "home": {
                "players": [
                    {"substitute": False, "player": {"id": 1, "name": "Verbruggen", "position": "G"}, "statistics": {"rating": 7.5}},
                    {"substitute": False, "player": {"id": 2, "name": "Groß", "position": "M"}, "statistics": {"goals": 4, "goalAssist": 6, "rating": 7.6}},
                    {"substitute": False, "player": {"id": 3, "name": "Kostoulas", "position": "F"}, "statistics": {"goals": 7, "goalAssist": 2, "rating": 7.3}},
                ],
                "missingPlayers": [],
            },
            "away": {
                "players": [
                    {"substitute": False, "player": {"id": 4, "name": "Maguire", "position": "D"}, "statistics": {"rating": 7.1}},
                    {"substitute": False, "player": {"id": 5, "name": "Shaw", "position": "D"}, "statistics": {"rating": 7.0}},
                    {"substitute": False, "player": {"id": 6, "name": "Bruno Fernandes", "position": "M"}, "statistics": {"goals": 6, "goalAssist": 8, "rating": 7.9}},
                    {"substitute": False, "player": {"id": 7, "name": "Mbeumo", "position": "F"}, "statistics": {"goals": 9, "goalAssist": 3, "rating": 7.7}},
                ],
                "missingPlayers": [],
            },
        },
        "pregame": {"homeTeam": {"form": "OV-2E-3D"}, "awayTeam": {"form": "3V-1E-1D"}},
        "h2h": {"events": []},
        "aiText": "AI match forecast\nFull-time win probability\n38% 26% 36%\nCórners IA: 11\n",
        "odds": {
            "markets": [
                {"marketName": "Full time", "choices": [{"name": "1", "fractionalValue": "2.40"}, {"name": "X", "fractionalValue": "3.50"}, {"name": "2", "fractionalValue": "2.75"}]},
                {"marketName": "Both teams to score", "choices": [{"name": "Yes", "fractionalValue": "1.60"}, {"name": "No", "fractionalValue": "2.25"}]},
            ]
        },
    }
    m3, meta3 = apply_sofascore_extraction(_dirty_base("sofa-bha-mun", "VS MANCHESTER CITY.pdf"), s3)
    assert m3.partido == "Brighton & Hove Albion vs. Manchester United"
    assert m3.contexto.racha_local.ultimos_10 == "0V-2E-3D"
    assert m3.sofascore_ia.estimados_ia.corners_totales == 11
    assert m3.contexto.arbitro.nombre == "Paul Tierney"
    assert m3.contexto.arbitro.partidos_temporada == 12  # no 471
    kl = {p["nombre"] for p in m3.sofascore_ia.jugadores_clave_local}
    kv = {p["nombre"] for p in m3.sofascore_ia.jugadores_clave_visita}
    assert {"Groß", "Kostoulas"}.issubset(kl) and "Verbruggen" not in kl
    assert {"Bruno Fernandes", "Mbeumo"}.issubset(kv) and "Maguire" not in kv and "Shaw" not in kv
    bajas3 = {b.jugador for b in m3.contexto.bajas_clave}
    assert not bajas3.intersection({"Šeško", "Baleba", "Ugarte", "Tzimas", "Omoruyi", "Felici", "Luiz Felipe"})
    assert meta3["ai_found"] is True and meta3["odds_status"] == "OK"

    # Limpieza LaTeX en PDF (los paréntesis se escapan como \( \) por sintaxis literal PDF 1.4)
    assert _pdf_safe_text(r"$\Delta P\_$ $(6\times6)$ $N/D$") == r"Diferencial P \(6x6\) N/D"
    rep2 = auditar_partido(m2)
    pdf2 = generate_match_audit_pdf({"partido": m2.partido, "liga": m2.liga, "match_date": "2027-01-02", "report": rep2}).decode("latin-1", "ignore")
    assert "Arbitro: N/D" in pdf2 and "Corners IA: 13" in pdf2 and "triunfobet" not in pdf2.lower()


def test_v222_visual_latex_and_closing_states():
    """Verifica limpieza LaTeX total, estados LISTO_PARA_SELLAR / SIN_CAMBIOS y cero TriunfoBet en 3 casos testigo."""
    from database import freeze_user_pick
    from pdf_exporter import _pdf_safe_text, generate_match_audit_pdf

    # 1) Limpieza LaTeX estricta ($$, $, \, \Delta, \_, \times)
    dirty_samples = [
        (r"$\Delta P\_$", "Diferencial P"),
        (r"$$(6\times6)$$", r"\(6x6\)"),
        (r"$N/D$", "N/D"),
        (r"Margen $N/D$ y matriz $(6\times6)$ con $\Delta P\_$ = 4.2%", "Margen N/D y matriz \\(6x6\\) con Diferencial P = 4.2%"),
    ]
    for raw_txt, expected in dirty_samples:
        cleaned = _pdf_safe_text(raw_txt)
        assert cleaned == expected
        assert "$" not in cleaned and r"\Delta" not in cleaned and r"\times" not in cleaned and r"\_" not in cleaned

    # 2) Transiciones de cierre en los 3 partidos testigo (Cagliari, Rayo, Brighton)
    cases = [
        ("test-v222-cagliari", "Cagliari vs. Genoa", "Cagliari", "Genoa", "Serie A", False),
        ("test-v222-rayo", "Rayo Vallecano vs. Atlético Madrid", "Rayo Vallecano", "Atlético Madrid", "LaLiga", True),
        ("test-v222-brighton", "Brighton & Hove Albion vs. Manchester United", "Brighton & Hove Albion", "Manchester United", "Premier League", False),
    ]
    try:
        for mid, title, h, a, liga, should_seal in cases:
            m = _calidad_a_v21_input()
            m.match_id = mid
            m.partido = title
            m.equipo_local = h
            m.equipo_visita = a
            m.liga = liga
            m.alineaciones.titulares_local = ["P1", "P2"]
            m.alineaciones.titulares_visita = ["P3", "P4"]

            d1 = save_audit_pass(m, match_id=mid)
            assert d1["estado_auditoria"] == "LISTO"
            if should_seal:
                freeze_user_pick(mid, f"{h} @ 1.42", 1.42, "Bloque 7 (Escalera)")
            d2 = save_audit_pass(m, match_id=mid)
            assert d2["estado_auditoria"] == "LISTO"
            d3 = save_audit_pass(m, match_id=mid)
            expected_state = "SIN_CAMBIOS" if should_seal else "LISTO_PARA_SELLAR"
            assert d3["estado_auditoria"] == expected_state

            pdf_text = generate_match_audit_pdf(d3).decode("latin-1", "ignore")
            assert expected_state in pdf_text
            assert "PENDIENTE_CIERRE" not in pdf_text
            assert "triunfobet" not in pdf_text.lower()
            assert r"\Delta" not in pdf_text and r"\times" not in pdf_text and r"\_" not in pdf_text
    finally:
        conn = get_conn()
        ids = [c[0] for c in cases]
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM audit_passes WHERE match_id IN ({placeholders})", ids)
        conn.execute(f"DELETE FROM matches WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()


def test_v223_bloque8_coherence_and_non_empty():
    """Bloque 8 (Superlibre): no queda vacío con señal real (Rayo vs. Atleti) y no contradice el guion (Brighton vs. Man Utd)."""
    # Caso Rayo Vallecano vs. Atlético Madrid (no debe quedar en SIN VALOR OPERATIVO)
    m_rayo = MatchInput(
        partido="Rayo Vallecano vs. Atlético Madrid",
        equipo_local="Rayo Vallecano",
        equipo_visita="Atlético Madrid",
        liga="LaLiga",
        league_tag="ESP-L1",
        fecha_hora="2027-01-02T15:00:00",
        sofascore_ia={
            "prob_1x2": {"1": 0.19, "X": 0.25, "2": 0.56},
            "btts_ia": {"pick": "Sí", "confianza": 0.54},
            "goles_prob": {"under_2_5": 0.56, "over_2_5": 0.44},
        },
        stats={
            "global_stats": {"gf_local": 0.9, "gc_local": 1.3, "gf_visita": 1.7, "gc_visita": 0.7},
            "split_sede": {},
        },
        triunfobet={
            "fuente": "SofaScore PRO",
            "1x2": {"1": 4.80, "X": 4.10, "2": 1.65},
            "doble_oportunidad": {"1X": 2.15, "12": 1.24, "X2": 1.17},
            "btts": {"Si": 1.70, "No": 2.10},
            "goles_ou": {"2.5": (2.05, 1.80), "3.5": (3.40, 1.32)},
        },
        alineaciones={"estado": "POSIBLES"},
    )
    r_rayo = auditar_partido(m_rayo)
    b6_r = r_rayo["reporte_8_bloques"]["bloque_6_veredicto"]
    b7_r = r_rayo["reporte_8_bloques"]["bloque_7_escalera"]
    b8_r = r_rayo["reporte_8_bloques"]["bloque_8_superlibre"]
    assert b8_r["pick_b8"] != "SIN VALOR OPERATIVO"
    assert len(b8_r["motivo"]) >= 60
    if b7_r["cumplio_reglas_excel"] == "SÍ":
        assert r_rayo["calidad"] in ("CALIDAD A", "CALIDAD B")
    # Nunca debe contradecir la ventaja clara del visitante con 1 / 1X
    assert b8_r["seleccion"]["key"] not in ("1", "1X")
    assert b6_r["la_buena"] and b6_r["la_menos_mala"]

    # Caso Brighton & Hove Albion vs. Manchester United (IA + Poisson favorecen goles/BTTS Sí => prohíbe BTTS - No @ 2.50)
    m_bha = MatchInput(
        partido="Brighton & Hove Albion vs. Manchester United",
        equipo_local="Brighton & Hove Albion",
        equipo_visita="Manchester United",
        liga="Premier League",
        league_tag="ENG-PL",
        fecha_hora="2027-01-02T12:30:00",
        sofascore_ia={
            "prob_1x2": {"1": 0.38, "X": 0.26, "2": 0.36},
            "btts_ia": {"pick": "Sí", "confianza": 0.64},
            "goles_prob": {"over_2_5": 0.60, "under_2_5": 0.40},
        },
        stats={
            "global_stats": {"gf_local": 1.8, "gc_local": 1.5, "gf_visita": 1.6, "gc_visita": 1.4},
            "split_sede": {},
        },
        triunfobet={
            "fuente": "SofaScore PRO",
            "1x2": {"1": 2.40, "X": 3.50, "2": 2.75},
            "btts": {"Si": 1.60, "No": 2.50},  # BTTS No inflado a 2.50 no debe contradecir la tesis de goles
            "goles_ou": {"1.5": (1.22, 4.10), "2.5": (1.72, 2.15)},
        },
        alineaciones={"estado": "POSIBLES"},
    )
    r_bha = auditar_partido(m_bha)
    b8_b = r_bha["reporte_8_bloques"]["bloque_8_superlibre"]
    assert b8_b["pick_b8"] != "SIN VALOR OPERATIVO"
    assert b8_b["seleccion"]["key"] not in ("BTTS_No", "Under_1.5", "Under_2.5")
    assert "BTTS — No" not in b8_b["pick_b8"]
