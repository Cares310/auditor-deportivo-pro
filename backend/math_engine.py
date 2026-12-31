from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, List, Optional, Tuple

from models import MatchInput


MARGIN_THRESHOLDS: Dict[str, Tuple[float, float]] = {
    # (clean_max, acceptable_max)
    "1x2": (0.055, 0.065),
    "btts_goles": (0.065, 0.0749),
    "corners_tarjetas": (0.089, 0.0949),
}


def calc_novig_dict(odds_dict: Dict[str, float]) -> Tuple[float, Dict[str, float], float]:
    """Calcula total implícita, overround y probabilidades sin margen (no-vig)."""
    valid = {k: float(v) for k, v in odds_dict.items() if v and float(v) > 1.0}
    if not valid:
        return 0.0, {}, 0.0
    imps = {k: 1.0 / v for k, v in valid.items()}
    total_imp = sum(imps.values())
    overround = total_imp - 1.0
    novig = {k: imp / total_imp for k, imp in imps.items()}
    return overround, novig, total_imp


def classify_margin(market_type: str, overround: float) -> str:
    """Clasifica el margen según los umbrales exactos de PDF 1 §3.1."""
    if overround <= 0:
        return "SIN_DATOS"
    clean_max, acceptable_max = MARGIN_THRESHOLDS.get(market_type, (0.065, 0.0749))
    if market_type == "corners_tarjetas":
        if overround <= clean_max:
            return "LIMPIO"
        if overround <= acceptable_max:
            return "ACEPTABLE"
        return "CRITICO"
    if overround < clean_max:
        return "LIMPIO"
    if overround <= acceptable_max:
        return "ACEPTABLE"
    return "CRITICO"


def poisson_pmf(lam: float, k: int) -> float:
    lam = max(0.001, float(lam))
    return math.exp(-lam) * (lam ** k) / math.factorial(k)


DIXON_COLES_RHO = -0.06


def _dixon_coles_tau(i: int, j: int, lam_l: float, lam_v: float, rho: float) -> float:
    """Factor de correlación Dixon-Coles para marcadores bajos (0-0, 1-0, 0-1, 1-1)."""
    if i == 0 and j == 0:
        return max(0.0, 1.0 - lam_l * lam_v * rho)
    if i == 0 and j == 1:
        return max(0.0, 1.0 + lam_l * rho)
    if i == 1 and j == 0:
        return max(0.0, 1.0 + lam_v * rho)
    if i == 1 and j == 1:
        return max(0.0, 1.0 - rho)
    return 1.0


def calc_kelly_stake(
    prob: Optional[float],
    cuota: Optional[float],
    bankroll: float = 100.0,
    kelly_fraction: float = 0.25,
    max_stake_pct: float = 3.0,
) -> Dict[str, Any]:
    """Calcula stake sugerido con Kelly Fraccional (ej. 1/4 Kelly con tope de % banca)."""
    if prob is None or cuota is None or cuota <= 1.0 or bankroll <= 0:
        return {"pct_banca": 0.0, "monto": 0.0, "edge": 0.0, "recomendado": False}
    b = float(cuota) - 1.0
    p = max(0.0, min(1.0, float(prob)))
    q = 1.0 - p
    full_kelly = (b * p - q) / b
    if full_kelly <= 0:
        return {"pct_banca": 0.0, "monto": 0.0, "edge": round(b * p - q, 4), "recomendado": False}
    frac = full_kelly * float(kelly_fraction) * 100.0
    capped_pct = min(frac, float(max_stake_pct))
    monto = round(float(bankroll) * (capped_pct / 100.0), 2)
    return {
        "pct_banca": round(capped_pct, 2),
        "monto": monto,
        "edge": round(b * p - q, 4),
        "recomendado": True,
    }


def calcular_poisson(
    lam_local: float,
    lam_visita: float,
    max_goles: int = 8,
    rho: float = DIXON_COLES_RHO,
) -> Dict[str, Any]:
    """Calcula probabilidades exactas bivariadas con ajuste Dixon-Coles, matriz 6x6 (0..4, 5+) y top marcadores."""
    p_l = [poisson_pmf(lam_local, i) for i in range(max_goles + 1)]
    p_v = [poisson_pmf(lam_visita, j) for j in range(max_goles + 1)]

    # Calcular matriz ajustada por Dixon-Coles y renormalizar
    raw_grid: List[Tuple[int, int, float]] = []
    total_mass = 0.0
    for i in range(max_goles + 1):
        for j in range(max_goles + 1):
            prob = p_l[i] * p_v[j] * _dixon_coles_tau(i, j, lam_local, lam_visita, rho)
            raw_grid.append((i, j, prob))
            total_mass += prob
    norm = total_mass if total_mass > 0 else 1.0

    p1 = px = p2 = btts_si = p_00 = p_10 = p_01 = 0.0
    p_total = [0.0] * (2 * max_goles + 1)
    matrix_6x6 = [[0.0 for _ in range(6)] for _ in range(6)]
    score_probs: List[Tuple[str, float]] = []

    for i, j, raw_prob in raw_grid:
        prob = raw_prob / norm
        p_total[i + j] += prob
        score_probs.append((f"{i}-{j}", prob))

        ri = i if i < 5 else 5
        rj = j if j < 5 else 5
        matrix_6x6[ri][rj] += prob

        if i > j:
            p1 += prob
        elif i == j:
            px += prob
        else:
            p2 += prob

        if i >= 1 and j >= 1:
            btts_si += prob
        if i == 0 and j == 0:
            p_00 = prob
        elif i == 1 and j == 0:
            p_10 = prob
        elif i == 0 and j == 1:
            p_01 = prob

    over_15 = 1.0 - (p_00 + p_10 + p_01)
    over_25 = 1.0 - sum(p_total[:3])
    over_35 = 1.0 - sum(p_total[:4])
    under_45 = sum(p_total[:5])

    score_probs.sort(key=lambda x: x[1], reverse=True)
    top_scores = [
        {"marcador": sc, "probabilidad": round(pr, 4)} for sc, pr in score_probs[:6]
    ]

    return {
        "lambda_local": round(lam_local, 3),
        "lambda_visita": round(lam_visita, 3),
        "dixon_coles_rho": rho,
        "probs": {
            "1": round(p1, 4),
            "X": round(px, 4),
            "2": round(p2, 4),
            "1X": round(p1 + px, 4),
            "12": round(p1 + p2, 4),
            "X2": round(px + p2, 4),
            "BTTS_Si": round(btts_si, 4),
            "BTTS_No": round(1.0 - btts_si, 4),
            "Over_1.5": round(over_15, 4),
            "Under_1.5": round(1.0 - over_15, 4),
            "Over_2.5": round(over_25, 4),
            "Under_2.5": round(1.0 - over_25, 4),
            "Over_3.5": round(over_35, 4),
            "Under_3.5": round(1.0 - over_35, 4),
            "Under_4.5": round(under_45, 4),
            "Over_4.5": round(1.0 - under_45, 4),
        },
        "matrix_6x6": [[round(v, 4) for v in row] for row in matrix_6x6],
        "matrix_labels": ["0", "1", "2", "3", "4", "5+"],
        "top_scores": top_scores,
    }


def _extract_year(date_str: str) -> Optional[int]:
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            d = dt.datetime.strptime(date_str[:10], fmt)
            return d.year
        except ValueError:
            continue
    digits = [tok for tok in date_str.replace("/", "-").split("-") if tok.isdigit() and len(tok) == 4]
    if digits:
        return int(digits[0])
    return None


def _filter_h2h(h2h_list: List[Dict[str, Any]], reference_year: int) -> Tuple[List[Dict[str, Any]], int]:
    """Descarta/marca partidos H2H con más de 5 años de antigüedad (PDF 1 Bloque 2)."""
    filtered = []
    discarded_count = 0
    for item in h2h_list:
        yr = item.get("anio") or _extract_year(item.get("fecha", ""))
        is_old = yr is not None and (reference_year - yr) > 5
        if is_old:
            discarded_count += 1
        filtered.append({**item, "anio": yr, "descartado_por_antiguedad": is_old})
    return filtered, discarded_count


def _evaluate_bet_builder(tb_odds: Dict[str, Any]) -> Dict[str, Any]:
    legs = tb_odds.get("bet_builder_legs") or []
    bb_real = tb_odds.get("bet_builder_cuota_real")
    if not legs or len(legs) < 2 or not bb_real:
        return {
            "activo": False,
            "cuota_teorica": None,
            "cuota_real": bb_real,
            "recorte_pct": 0.0,
            "veto": False,
            "detalle": "Sin Bet Builder configurado.",
        }
    product = 1.0
    for leg in legs[:2]:
        product *= float(leg.get("cuota", 1.0))
    haircut = (product - float(bb_real)) / product if product > 0 else 0.0
    veto = haircut > 0.15 or float(bb_real) < 1.65
    detalle = (
        f"VETO AUTOMÁTICO: recorte BB de {haircut*100:.1f}% o cuota real {bb_real:.2f} < 1.65 (teórica {product:.2f})."
        if veto
        else f"Bet Builder aceptable: cuota real {bb_real:.2f} vs teórica {product:.2f} (ajuste {haircut*100:.1f}%)."
    )
    return {
        "activo": True,
        "legs": legs[:2],
        "cuota_teorica": round(product, 3),
        "cuota_real": round(float(bb_real), 3),
        "recorte_pct": round(haircut * 100, 2),
        "veto": veto,
        "detalle": detalle,
    }


def _calc_ev(prob: Optional[float], cuota: Optional[float]) -> Optional[float]:
    if prob is None or cuota is None or cuota <= 1.0:
        return None
    return round((float(prob) * float(cuota)) - 1.0, 4)


def auditar_partido(m: MatchInput) -> Dict[str, Any]:
    """Ejecuta el motor matemático determinista y produce el reporte unificado de 8 bloques."""
    data = m.model_dump(by_alias=False)
    ia = m.sofascore_ia
    tb = m.triunfobet
    gs = m.stats.global_stats
    sp = m.stats.split_sede

    # 1. Validación de integridad IA & Cuotas
    suma_ia = sum(ia.prob_1x2.values())
    alerta_ia = abs(suma_ia - 1.0) > 0.015

    cuotas_1x2 = tb.odds_1x2 or {}
    cuotas_1x2_completa = all(k in cuotas_1x2 and cuotas_1x2[k] > 1.0 for k in ("1", "X", "2"))

    ov_1x2, nv_1x2, imp_1x2 = calc_novig_dict(cuotas_1x2)
    ov_doble, nv_doble, imp_doble = calc_novig_dict(tb.doble_oportunidad)
    ov_btts, nv_btts, imp_btts = calc_novig_dict(tb.btts)

    # Sanity check de overround PDF 2 §6.3
    alerta_overround_anomalo = False
    if cuotas_1x2_completa and (imp_1x2 < 1.01 or imp_1x2 > 1.25):
        alerta_overround_anomalo = True

    goles_margins: Dict[str, Dict[str, Any]] = {}
    for line, pair in (tb.goles_ou or {}).items():
        ov_l, nv_l, imp_l = calc_novig_dict({"Over": pair[0], "Under": pair[1]})
        goles_margins[line] = {
            "overround": round(ov_l, 4),
            "clasificacion": classify_margin("btts_goles", ov_l),
            "novig": {k: round(v, 4) for k, v in nv_l.items()},
            "cuotas": {"Over": pair[0], "Under": pair[1]},
            "total_imp": round(imp_l, 4),
        }

    corners_margins: Dict[str, Dict[str, Any]] = {}
    for line, pair in (tb.corners_ou or {}).items():
        ov_c, nv_c, imp_c = calc_novig_dict({"Over": pair[0], "Under": pair[1]})
        corners_margins[line] = {
            "overround": round(ov_c, 4),
            "clasificacion": classify_margin("corners_tarjetas", ov_c),
            "novig": {k: round(v, 4) for k, v in nv_c.items()},
            "cuotas": {"Over": pair[0], "Under": pair[1]},
        }

    tarjetas_margins: Dict[str, Dict[str, Any]] = {}
    for line, pair in (tb.tarjetas_ou or {}).items():
        ov_t, nv_t, imp_t = calc_novig_dict({"Over": pair[0], "Under": pair[1]})
        tarjetas_margins[line] = {
            "overround": round(ov_t, 4),
            "clasificacion": classify_margin("corners_tarjetas", ov_t),
            "novig": {k: round(v, 4) for k, v in nv_t.items()},
            "cuotas": {"Over": pair[0], "Under": pair[1]},
        }

    # 2. Doble capa Poisson Bivariado
    lam_l_glob = (gs.gf_local + gs.gc_visita) / 2.0
    lam_v_glob = (gs.gf_visita + gs.gc_local) / 2.0
    poisson_glob = calcular_poisson(lam_l_glob, lam_v_glob)

    has_splits = all(
        v is not None
        for v in (sp.gf_local_casa, sp.gc_local_casa, sp.gf_visita_fuera, sp.gc_visita_fuera)
    )
    if has_splits:
        lam_l_sp = (float(sp.gf_local_casa) + float(sp.gc_visita_fuera)) / 2.0
        lam_v_sp = (float(sp.gf_visita_fuera) + float(sp.gc_local_casa)) / 2.0
        poisson_split = calcular_poisson(lam_l_sp, lam_v_sp)
    else:
        poisson_split = None

    p_glob = poisson_glob["probs"]
    p_sp = poisson_split["probs"] if poisson_split else p_glob

    # 3. Normalizar probabilidad BTTS IA
    btts_pick_is_si = ia.btts_ia.pick.lower().startswith("s")
    prob_ia_btts_si = ia.btts_ia.confianza if btts_pick_is_si else (1.0 - ia.btts_ia.confianza)
    prob_ia_btts_no = 1.0 - prob_ia_btts_si

    # 4. Tabla comparativa completa (Bloque 5)
    comparativa_rows: List[Dict[str, Any]] = []

    def _add_row(
        key: str,
        mercado: str,
        cuota: Optional[float],
        prob_ia: Optional[float],
        pg: Optional[float],
        ps: Optional[float],
        nv: Optional[float],
        ov: Optional[float],
        mkt_type: str,
    ) -> None:
        if cuota is None or cuota <= 1.0:
            return
        ev_ia = _calc_ev(prob_ia, cuota)
        if 1.25 <= cuota <= 1.60:
            esc = "RANGO ÓPTIMO"
        elif 1.10 <= cuota < 1.25:
            esc = "PISO (COMBINAR)"
        elif cuota > 1.60:
            esc = "LIBRE / SOBRE RANGO"
        else:
            esc = "BAJO PISO (<1.10)"
        comparativa_rows.append(
            {
                "key": key,
                "mercado": mercado,
                "cuota_real": round(float(cuota), 2),
                "prob_ia": round(float(prob_ia), 4) if prob_ia is not None else None,
                "poisson_global": round(float(pg), 4) if pg is not None else None,
                "poisson_split": round(float(ps), 4) if ps is not None else None,
                "prob_novig": round(float(nv), 4) if nv is not None else None,
                "overround": round(float(ov), 4) if ov is not None else None,
                "margen_estado": classify_margin(mkt_type, ov) if ov else "SIN_DATOS",
                "ev_ia": ev_ia,
                "clasificacion_escalera": esc,
            }
        )

    _add_row("1", "1 (Gana Local)", cuotas_1x2.get("1"), ia.prob_1x2.get("1"), p_glob["1"], p_sp["1"], nv_1x2.get("1"), ov_1x2, "1x2")
    _add_row("X", "X (Empate)", cuotas_1x2.get("X"), ia.prob_1x2.get("X"), p_glob["X"], p_sp["X"], nv_1x2.get("X"), ov_1x2, "1x2")
    _add_row("2", "2 (Gana Visitante)", cuotas_1x2.get("2"), ia.prob_1x2.get("2"), p_glob["2"], p_sp["2"], nv_1x2.get("2"), ov_1x2, "1x2")

    if tb.doble_oportunidad:
        p1x_ia = ia.prob_1x2.get("1", 0) + ia.prob_1x2.get("X", 0)
        p12_ia = ia.prob_1x2.get("1", 0) + ia.prob_1x2.get("2", 0)
        px2_ia = ia.prob_1x2.get("X", 0) + ia.prob_1x2.get("2", 0)
        _add_row("1X", "Doble Op. 1X", tb.doble_oportunidad.get("1X"), p1x_ia, p_glob["1X"], p_sp["1X"], nv_doble.get("1X"), ov_1x2, "1x2")
        _add_row("12", "Doble Op. 12", tb.doble_oportunidad.get("12"), p12_ia, p_glob["12"], p_sp["12"], nv_doble.get("12"), ov_1x2, "1x2")
        _add_row("X2", "Doble Op. X2", tb.doble_oportunidad.get("X2"), px2_ia, p_glob["X2"], p_sp["X2"], nv_doble.get("X2"), ov_1x2, "1x2")

    if tb.btts:
        si_odds = tb.btts.get("Si") or tb.btts.get("Sí")
        no_odds = tb.btts.get("No")
        nv_si = nv_btts.get("Si") or nv_btts.get("Sí")
        _add_row("BTTS_Si", "BTTS — Sí", si_odds, prob_ia_btts_si, p_glob["BTTS_Si"], p_sp["BTTS_Si"], nv_si, ov_btts, "btts_goles")
        _add_row("BTTS_No", "BTTS — No", no_odds, prob_ia_btts_no, p_glob["BTTS_No"], p_sp["BTTS_No"], nv_btts.get("No"), ov_btts, "btts_goles")

    goles_ia = ia.goles_prob or {}
    for line, info in sorted(goles_margins.items(), key=lambda x: float(x[0])):
        o_cuota = info["cuotas"]["Over"]
        u_cuota = info["cuotas"]["Under"]
        o_key_ia = f"over_{line.replace('.', '_')}"
        u_key_ia = f"under_{line.replace('.', '_')}"
        o_ia = goles_ia.get(o_key_ia)
        if o_ia is None and u_key_ia in goles_ia:
            o_ia = 1.0 - goles_ia[u_key_ia]
        u_ia = goles_ia.get(u_key_ia)
        if u_ia is None and o_key_ia in goles_ia:
            u_ia = 1.0 - goles_ia[o_key_ia]
        _add_row(
            f"Over_{line}", f"Más de {line} goles", o_cuota, o_ia,
            p_glob.get(f"Over_{line}"), p_sp.get(f"Over_{line}"),
            info["novig"].get("Over"), info["overround"], "btts_goles"
        )
        _add_row(
            f"Under_{line}", f"Menos de {line} goles", u_cuota, u_ia,
            p_glob.get(f"Under_{line}"), p_sp.get(f"Under_{line}"),
            info["novig"].get("Under"), info["overround"], "btts_goles"
        )

    for line, info in sorted(corners_margins.items(), key=lambda x: float(x[0])):
        _add_row(f"Corners_Over_{line}", f"Córners Más de {line}", info["cuotas"]["Over"], None, None, None, info["novig"].get("Over"), info["overround"], "corners_tarjetas")
        _add_row(f"Corners_Under_{line}", f"Córners Menos de {line}", info["cuotas"]["Under"], None, None, None, info["novig"].get("Under"), info["overround"], "corners_tarjetas")

    for line, info in sorted(tarjetas_margins.items(), key=lambda x: float(x[0])):
        _add_row(f"Tarjetas_Over_{line}", f"Tarjetas Más de {line}", info["cuotas"]["Over"], None, None, None, info["novig"].get("Over"), info["overround"], "corners_tarjetas")
        _add_row(f"Tarjetas_Under_{line}", f"Tarjetas Menos de {line}", info["cuotas"]["Under"], None, None, None, info["novig"].get("Under"), info["overround"], "corners_tarjetas")

    # 5. Selección del mejor pick (siguiendo PDF 1 §6 Python prototype + mercados principales)
    candidate_keys = {"1", "X", "2", "BTTS_Si", "BTTS_No", "Over_2.5", "Under_2.5", "Over_1.5", "Under_3.5"}
    ev_candidates = [
        r for r in comparativa_rows if r["key"] in candidate_keys and r["ev_ia"] is not None
    ]
    core_candidates = [
        r for r in comparativa_rows if r["key"] in {"1", "2", "BTTS_Si", "BTTS_No"} and r["ev_ia"] is not None
    ]
    pool = core_candidates if core_candidates else ev_candidates
    mejor_pick = max(pool, key=lambda r: r["ev_ia"]) if pool else None

    # Evaluar Bet Builder
    bb_info = _evaluate_bet_builder(tb.model_dump())

    # 6. Reglas de Etiquetado de Calidad (PDF 1 §5 + PDF 2 §6.3)
    bajas_criticas = m.bajas_criticas_en_favorito
    clima_adverso = m.clima_adverso or m.clima.adverso
    fuente_valida = tb.fuente.strip().lower() in ("sofascore pro", "sofascore odds", "sofascore", "triunfobet")

    divergencia_modelos = False
    if mejor_pick:
        pg_val = mejor_pick["poisson_global"]
        ps_val = mejor_pick["poisson_split"]
        pia_val = mejor_pick["prob_ia"]
        if pg_val is not None and ps_val is not None and abs(pg_val - ps_val) > 0.14:
            divergencia_modelos = True
        if pia_val is not None and pg_val is not None and abs(pia_val - pg_val) > 0.18:
            divergencia_modelos = True

    if not cuotas_1x2_completa or alerta_overround_anomalo:
        calidad = "REVISAR"
        razon = "Cuotas 1X2 incompletas o overround fuera del rango razonable (1.01–1.25)."
    elif not fuente_valida or alerta_ia:
        calidad = "SIN PICK"
        razon = (
            f"Fuente de cuotas no verificada ({tb.fuente})."
            if not fuente_valida
            else f"Inconsistencia aritmética en probabilidades IA (suma = {suma_ia:.3f})."
        )
    elif mejor_pick is None:
        calidad = "REVISAR"
        razon = "No se encontraron mercados con cuota y proyección IA para calcular EV."
    else:
        ev_val = float(mejor_pick["ev_ia"])
        ov_mkt = float(mejor_pick["overround"] or 0.0)
        p_g_val = float(mejor_pick["poisson_global"] or 0.0)
        p_s_val = float(mejor_pick["poisson_split"] or 0.0)

        if (
            ev_val > 0.0
            and ov_mkt < 0.065
            and not bajas_criticas
            and p_g_val >= 0.50
            and p_s_val >= 0.50
            and not clima_adverso
        ):
            calidad = "CALIDAD A"
            razon = (
                f"Convergencia sólida en {mejor_pick['mercado']}: EV+ ({ev_val*100:+.2f}%), "
                f"margen limpio ({ov_mkt*100:.2f}%), Poisson global/sede ≥ 50% y sin bajas críticas."
            )
        elif ev_val >= -0.08 and ov_mkt < 0.080:
            motivos = []
            if ev_val <= 0:
                motivos.append(f"EV negativo controlado ({ev_val*100:+.2f}%)")
            if ov_mkt >= 0.065:
                motivos.append(f"margen cargado ({ov_mkt*100:.2f}%)")
            if bajas_criticas:
                motivos.append("bajas críticas en el favorito")
            if clima_adverso:
                motivos.append("clima adverso")
            if divergencia_modelos or p_g_val < 0.50 or p_s_val < 0.50:
                motivos.append("divergencia leve entre Poisson/IA o cuota")
            calidad = "CALIDAD B"
            razon = "Concesión operativa: " + ", ".join(motivos or ["ajuste intermedio de modelo"]) + "."
        else:
            calidad = "SIN PICK"
            razon = f"EV muy negativo ({ev_val*100:+.2f}%) o margen excesivo ({ov_mkt*100:.2f}%)."

    # H2H filtering (<5 years)
    ref_year = _extract_year(m.fecha_hora) or dt.date.today().year
    h2h_filtered, h2h_discarded = _filter_h2h([h.model_dump() for h in m.contexto.h2h], ref_year)

    # Alternativa secundaria para Bloque 8
    secondary_candidates = [
        r for r in comparativa_rows
        if r["ev_ia"] is not None and (mejor_pick is None or r["key"] != mejor_pick["key"])
    ]
    secondary_pick = max(secondary_candidates, key=lambda r: r["ev_ia"]) if secondary_candidates else None

    # Bloque 7 — Escalera / Prueba 7 días
    if mejor_pick:
        cuota_mp = mejor_pick["cuota_real"]
        cumple_rango = 1.25 <= cuota_mp <= 1.60
        if bb_info["activo"] and bb_info["veto"]:
            b7_decision = f"NO SELLAR BB (VETO) — Alternativa simple: {mejor_pick['mercado']} @ {cuota_mp:.2f}"
            cumplio_reglas = "NO"
        elif calidad == "CALIDAD A" and cumple_rango:
            b7_decision = f"SELLAR SIMPLE — {mejor_pick['mercado']} @ {cuota_mp:.2f}"
            cumplio_reglas = "SÍ"
        elif calidad == "CALIDAD A":
            b7_decision = f"SELLAR CON AJUSTE — {mejor_pick['mercado']} @ {cuota_mp:.2f} (fuera de 1.25–1.60)"
            cumplio_reglas = "NO"
        elif calidad == "CALIDAD B":
            b7_decision = f"NO SELLAR (o concesión manual) — {mejor_pick['mercado']} @ {cuota_mp:.2f}"
            cumplio_reglas = "N/A"
        else:
            b7_decision = "NO SELLAR"
            cumplio_reglas = "N/A"
    else:
        cuota_mp = None
        b7_decision = "NO SELLAR"
        cumplio_reglas = "N/A"

    # Bloque 8 — Superlibre
    if mejor_pick and calidad in ("CALIDAD A", "CALIDAD B") and float(mejor_pick["ev_ia"]) > -0.03:
        b8_decision = f"SELLAR — {mejor_pick['mercado']} @ {mejor_pick['cuota_real']:.2f}"
        b8_motivo = (
            f"Etiqueta {calidad} con EV {mejor_pick['ev_ia']*100:+.2f}% y respaldo en modelos. "
            + (
                f"Alternativa secundaria: {secondary_pick['mercado']} @ {secondary_pick['cuota_real']:.2f}."
                if secondary_pick
                else ""
            )
        )
    else:
        b8_decision = "PASAR"
        b8_motivo = "Sin convergencia analítica suficiente para operar en modo Superlibre."

    # Available picks for Nivel 1 selector
    available_picks: List[Dict[str, Any]] = []
    if calidad != "SIN PICK":
        for row in sorted(
            comparativa_rows,
            key=lambda x: (x["ev_ia"] if x["ev_ia"] is not None else -9.0),
            reverse=True,
        ):
            if row["key"] in {"1", "X", "2", "1X", "X2", "BTTS_Si", "BTTS_No", "Over_1.5", "Over_2.5", "Under_3.5", "Under_4.5"} or row["key"].startswith(("Corners_Over_", "Tarjetas_Over_")):
                available_picks.append(
                    {
                        "label": f"{row['mercado']} @ {row['cuota_real']:.2f}",
                        "cuota": row["cuota_real"],
                        "ev": row["ev_ia"],
                        "key": row["key"],
                    }
                )
    available_picks.append({"label": "No Sellado / Observación", "cuota": None, "ev": None, "key": "OBS"})

    # Check coherence alerts (Bloque 3)
    coherencia_alertas: List[str] = []
    if alerta_ia:
        coherencia_alertas.append(f"Suma de probabilidades IA 1X2 = {suma_ia*100:.1f}% (desvío > 1.5%).")
    if alerta_overround_anomalo:
        coherencia_alertas.append(f"Suma implícita 1X2 anómala = {imp_1x2:.4f} (fuera de 1.01–1.25).")
    if not fuente_valida:
        coherencia_alertas.append(f"Cuotas provenientes de '{tb.fuente}', no verificadas en SofaScore PRO.")
    if divergencia_modelos:
        coherencia_alertas.append("Divergencia detectada entre Poisson Global, Poisson Sede y/o SofaScore IA.")
    if bb_info["activo"] and bb_info["veto"]:
        coherencia_alertas.append(bb_info["detalle"])
    if not coherencia_alertas:
        coherencia_alertas.append("Sin incoherencias aritméticas ni divergencias críticas entre IA, No-Vig y Poisson.")

    # Unified 8-Block Contract
    reporte_8_bloques = {
        "bloque_1_legibilidad": {
            "titulo": "Bloque 1 — Verificación de Legibilidad y Completitud",
            "partido": m.partido,
            "liga": m.liga,
            "league_tag": m.league_tag,
            "fecha_hora": m.fecha_hora,
            "fuente_cuotas": tb.fuente,
            "fuente_autenticada": fuente_valida,
            "cuotas_1x2_completas": cuotas_1x2_completa,
            "clima": m.clima.model_dump(),
            "estado_alineacion": m.alineaciones.estado,
        },
        "bloque_2_contexto": {
            "titulo": "Bloque 2 — Contexto Deportivo (Filtro de Veto)",
            "tabla": [t.model_dump() for t in m.contexto.tabla],
            "racha_local": m.contexto.racha_local.model_dump(),
            "racha_visita": m.contexto.racha_visita.model_dump(),
            "h2h": h2h_filtered,
            "h2h_descartados_5y": h2h_discarded,
            "bajas_clave": [b.model_dump() for b in m.contexto.bajas_clave],
            "bajas_criticas_en_favorito": bajas_criticas,
            "arbitro": m.contexto.arbitro.model_dump(),
            "nota_contexto": m.contexto.nota_contexto,
        },
        "bloque_3_coherencia": {
            "titulo": "Bloque 3 — Auditoría Interna y Cruce de Coherencia",
            "suma_prob_ia_1x2": round(suma_ia, 4),
            "alerta_ia": alerta_ia,
            "divergencia_modelos": divergencia_modelos,
            "alertas": coherencia_alertas,
            "estimados_ia": ia.estimados_ia.model_dump(),
        },
        "bloque_4_margenes": {
            "titulo": "Bloque 4 — Procesamiento Matemático de Cuotas y Márgenes",
            "1x2": {
                "overround": round(ov_1x2, 4),
                "total_imp": round(imp_1x2, 4),
                "clasificacion": classify_margin("1x2", ov_1x2),
                "novig": {k: round(v, 4) for k, v in nv_1x2.items()},
                "cuotas": cuotas_1x2,
            },
            "doble_oportunidad": {
                "overround": round(ov_doble, 4),
                "novig": {k: round(v, 4) for k, v in nv_doble.items()},
                "cuotas": tb.doble_oportunidad,
            },
            "btts": {
                "overround": round(ov_btts, 4),
                "clasificacion": classify_margin("btts_goles", ov_btts),
                "novig": {k: round(v, 4) for k, v in nv_btts.items()},
                "cuotas": tb.btts,
            },
            "goles_ou": goles_margins,
            "corners_ou": corners_margins,
            "tarjetas_ou": tarjetas_margins,
        },
        "bloque_5_comparativa": {
            "titulo": "Bloque 5 — Tabla Comparativa Completa y Doble Capa Poisson",
            "filas": comparativa_rows,
            "poisson_global": poisson_glob,
            "poisson_split": poisson_split,
            "season_comparison": [s.model_dump() for s in gs.comparativa],
        },
        "bloque_6_veredicto": {
            "titulo": "Bloque 6 — Veredicto Final (Consolidado)",
            "la_buena": (
                f"{mejor_pick['mercado']} @ {mejor_pick['cuota_real']:.2f} "
                f"(EV {mejor_pick['ev_ia']*100:+.2f}%, margen {(mejor_pick['overround'] or 0)*100:.2f}%)"
                if mejor_pick and calidad == "CALIDAD A"
                else "Sin pick CALIDAD A sin concesión."
            ),
            "la_menos_mala": (
                f"{mejor_pick['mercado']} @ {mejor_pick['cuota_real']:.2f} (Concesión controlada)"
                if mejor_pick and calidad == "CALIDAD B"
                else (bb_info["detalle"] if bb_info["activo"] else "No se requiere concesión de escalera.")
            ),
            "bankroll_prueba": f"${m.bankroll_prueba_min:.2f}–${m.bankroll_prueba_max:.2f}",
            "etiqueta_auditoria": calidad,
            "razon": razon,
            "bet_builder": bb_info,
            "stake_kelly_sugerido": calc_kelly_stake(
                mejor_pick["prob_ia"] if mejor_pick else None,
                mejor_pick["cuota_real"] if mejor_pick else None,
                bankroll=100.0,
                kelly_fraction=0.25,
                max_stake_pct=3.0,
            ),
        },
        "bloque_7_escalera": {
            "titulo": "Bloque 7 — Criterio de Firma (Escalera / Prueba 7 días)",
            "piso_cuota": 1.10,
            "rango_combinado": "1.25 – 1.60",
            "max_selecciones": 2,
            "max_bet_builders": 1,
            "decision": b7_decision,
            "cuota_referencia": round(cuota_mp, 2) if cuota_mp else None,
            "veto_bet_builder": bb_info["veto"],
            "cumplio_reglas_excel": cumplio_reglas,
        },
        "bloque_8_superlibre": {
            "titulo": "Bloque 8 — Criterio Superlibre (Sin Reglas ni Escalera)",
            "decision": b8_decision,
            "motivo": b8_motivo,
            "alternativa_secundaria": (
                f"{secondary_pick['mercado']} @ {secondary_pick['cuota_real']:.2f}"
                if secondary_pick
                else None
            ),
            "tipo_excel": "Libre / No-Escalera",
        },
    }

    return {
        "partido": m.partido,
        "calidad": calidad,
        "razon": razon,
        "mejor_pick": mejor_pick,
        "mejor_ev": mejor_pick["ev_ia"] if mejor_pick else None,
        "overround_1x2": round(ov_1x2, 4),
        "overround_btts": round(ov_btts, 4),
        "novig_1x2": {k: round(v, 4) for k, v in nv_1x2.items()},
        "poisson_global": p_glob,
        "poisson_split": p_sp if poisson_split else None,
        "reporte_8_bloques": reporte_8_bloques,
        "available_picks": available_picks,
        "input_snapshot": data,
    }
