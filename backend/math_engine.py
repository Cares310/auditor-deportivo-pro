from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from models import MatchInput


def sanitizar_racha(texto_racha: str) -> str:
    """Corrige glifo OCR 'O'/'o' por '0' en rachas tipo 'OV-2E-3D' -> '0V-2E-3D'."""
    if not texto_racha:
        return "0V-0E-0D"
    limpio = re.sub(r"(?i)\b[oO](?=[VED])", "0", texto_racha.strip())
    limpio = re.sub(r"[\(\[\-][oO](?=[VED])", lambda m: m.group(0)[0] + "0", limpio)
    return limpio


def calcular_overround_y_novig(o1: float, ox: float, o2: float) -> Tuple[float, float, float, float]:
    """Implementación canónica: Overround comercial y probabilidades justas (No-Vig) de 1X2."""
    p_raw1 = 1.0 / o1
    p_rawx = 1.0 / ox
    p_raw2 = 1.0 / o2
    overround = p_raw1 + p_rawx + p_raw2
    return overround, p_raw1 / overround, p_rawx / overround, p_raw2 / overround


def generar_matriz_poisson(lambda_l: float, lambda_v: float, max_goles: int = 7) -> Dict[str, float]:
    """Implementación canónica: matriz 1X2 y totales U/O 2.5 y 3.5 con λ = (GF + GC) / 2."""
    p_local = p_empate = p_visita = p_u25 = p_u35 = 0.0
    for i in range(max_goles + 1):
        p_i = poisson_pmf(lambda_l, i)
        for j in range(max_goles + 1):
            p_j = poisson_pmf(lambda_v, j)
            p_marcador = p_i * p_j
            if i > j:
                p_local += p_marcador
            elif i == j:
                p_empate += p_marcador
            else:
                p_visita += p_marcador
            total_goles = i + j
            if total_goles < 2.5:
                p_u25 += p_marcador
            if total_goles < 3.5:
                p_u35 += p_marcador
    return {
        "p_local": p_local,
        "p_empate": p_empate,
        "p_visita": p_visita,
        "p_u25": p_u25,
        "p_o25": 1.0 - p_u25,
        "p_u35": p_u35,
        "p_o35": 1.0 - p_u35,
    }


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

# v2.1.0 · Motor Lógico Determinista Local (6 Compuertas)
O_1X2_MIN, O_1X2_MAX = 1.0100, 1.2500
BIN_O_MIN, BIN_O_MAX = 1.0100, 1.2000
B7_LOW_VARIANCE_KEYS = {"1X", "X2", "12", "Over_1.5", "Under_3.5"}
B7_PRECEDENCE = {"1X": 0, "X2": 0, "12": 0, "Over_1.5": 1, "Under_3.5": 2, "1": 3, "X": 3, "2": 3}
B8_LIQUIDITY = {"1": 0, "X": 0, "2": 0, "1X": 1, "X2": 1, "12": 1, "Over_2.5": 2, "Under_2.5": 2, "BTTS_Si": 3, "BTTS_No": 3}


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
    # Regla anti-duplicación silenciosa (Sección 4): si no hay splits reales, usar None (UI/PDF muestran "N/D (usando Global)").
    p_sp: Optional[Dict[str, float]] = poisson_split["probs"] if poisson_split else None

    # 3. Normalizar probabilidad BTTS IA
    btts_pick_is_si = ia.btts_ia.pick.lower().startswith("s")
    prob_ia_btts_si = ia.btts_ia.confianza if btts_pick_is_si else (1.0 - ia.btts_ia.confianza)
    prob_ia_btts_no = 1.0 - prob_ia_btts_si

    # 4. Tabla comparativa completa (Bloque 5)
    # v2.1.0 · Compuerta 1 (binarios): 1.0100 <= O_bin <= 1.2000, si no se purga el mercado.
    comparativa_rows: List[Dict[str, Any]] = []
    mercados_purgados: List[str] = []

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
        is_1x2 = key in ("1", "X", "2")
        imp_mkt = (float(ov) + 1.0) if ov is not None else None
        if not is_1x2:
            if imp_mkt is None or not (BIN_O_MIN <= imp_mkt <= BIN_O_MAX):
                mercados_purgados.append(
                    f"{mercado} (O_bin={imp_mkt:.4f})" if imp_mkt is not None else f"{mercado} (sin par binario)"
                )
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
                "tipo_mercado": "1x2" if is_1x2 else "binario",
                "total_imp": round(imp_mkt, 4) if imp_mkt is not None else None,
            }
        )

    def _ps(key_name: str) -> Optional[float]:
        return p_sp.get(key_name) if p_sp is not None else None

    _add_row("1", "1 (Gana Local)", cuotas_1x2.get("1"), ia.prob_1x2.get("1"), p_glob["1"], _ps("1"), nv_1x2.get("1"), ov_1x2, "1x2")
    _add_row("X", "X (Empate)", cuotas_1x2.get("X"), ia.prob_1x2.get("X"), p_glob["X"], _ps("X"), nv_1x2.get("X"), ov_1x2, "1x2")
    _add_row("2", "2 (Gana Visitante)", cuotas_1x2.get("2"), ia.prob_1x2.get("2"), p_glob["2"], _ps("2"), nv_1x2.get("2"), ov_1x2, "1x2")

    if tb.doble_oportunidad:
        p1x_ia = ia.prob_1x2.get("1", 0) + ia.prob_1x2.get("X", 0)
        p12_ia = ia.prob_1x2.get("1", 0) + ia.prob_1x2.get("2", 0)
        px2_ia = ia.prob_1x2.get("X", 0) + ia.prob_1x2.get("2", 0)
        # DO se valida como mercado binario contra su complemento 1X2 (1X↔2, 12↔X, X2↔1)
        for do_key, opp_key, do_ia in (("1X", "2", p1x_ia), ("12", "X", p12_ia), ("X2", "1", px2_ia)):
            c_do = tb.doble_oportunidad.get(do_key)
            c_opp = cuotas_1x2.get(opp_key)
            if c_do and c_opp and float(c_do) > 1.0 and float(c_opp) > 1.0:
                ov_pair, nv_pair, _ = calc_novig_dict({"DO": float(c_do), "OPP": float(c_opp)})
                nv_do: Optional[float] = nv_pair.get("DO")
                ov_do: Optional[float] = ov_pair
            else:
                nv_do, ov_do = None, None
            _add_row(do_key, f"Doble Op. {do_key}", c_do, do_ia, p_glob[do_key], _ps(do_key), nv_do, ov_do, "1x2")

    if tb.btts:
        si_odds = tb.btts.get("Si") or tb.btts.get("Sí")
        no_odds = tb.btts.get("No")
        nv_si = nv_btts.get("Si") or nv_btts.get("Sí")
        _add_row("BTTS_Si", "BTTS — Sí", si_odds, prob_ia_btts_si, p_glob["BTTS_Si"], _ps("BTTS_Si"), nv_si, ov_btts, "btts_goles")
        _add_row("BTTS_No", "BTTS — No", no_odds, prob_ia_btts_no, p_glob["BTTS_No"], _ps("BTTS_No"), nv_btts.get("No"), ov_btts, "btts_goles")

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
            p_glob.get(f"Over_{line}"), _ps(f"Over_{line}"),
            info["novig"].get("Over"), info["overround"], "btts_goles"
        )
        _add_row(
            f"Under_{line}", f"Menos de {line} goles", u_cuota, u_ia,
            p_glob.get(f"Under_{line}"), _ps(f"Under_{line}"),
            info["novig"].get("Under"), info["overround"], "btts_goles"
        )

    for line, info in sorted(corners_margins.items(), key=lambda x: float(x[0])):
        _add_row(f"Corners_Over_{line}", f"Córners Más de {line}", info["cuotas"]["Over"], None, None, None, info["novig"].get("Over"), info["overround"], "corners_tarjetas")
        _add_row(f"Corners_Under_{line}", f"Córners Menos de {line}", info["cuotas"]["Under"], None, None, None, info["novig"].get("Under"), info["overround"], "corners_tarjetas")

    for line, info in sorted(tarjetas_margins.items(), key=lambda x: float(x[0])):
        _add_row(f"Tarjetas_Over_{line}", f"Tarjetas Más de {line}", info["cuotas"]["Over"], None, None, None, info["novig"].get("Over"), info["overround"], "corners_tarjetas")
        _add_row(f"Tarjetas_Under_{line}", f"Tarjetas Menos de {line}", info["cuotas"]["Under"], None, None, None, info["novig"].get("Under"), info["overround"], "corners_tarjetas")

    # ===================== v2.1.0 · MOTOR LÓGICO DETERMINISTA LOCAL (6 COMPUERTAS) =====================
    # C1 — Integridad 1X2: 3 cuotas > 1.0 y 1.0100 <= O <= 1.2500, si no => REAUDITAR (nunca SIN PICK)
    c1_ok = bool(cuotas_1x2_completa and O_1X2_MIN <= imp_1x2 <= O_1X2_MAX)

    # C2 — Estado de Lineups
    L = str(m.alineaciones.estado or "").strip().upper()
    if L not in ("CONFIRMADAS", "POSIBLES", "NO_DISPONIBLE"):
        L = "NO_DISPONIBLE"

    # C3 — Detector de incongruencias ΔP (IA PRO vs No-Vig 1X2)
    deltas: Dict[str, float] = {}
    if c1_ok:
        for i in ("1", "X", "2"):
            pia = ia.prob_1x2.get(i)
            if pia is not None and i in nv_1x2:
                deltas[i] = round(abs(float(pia) * 100.0 - nv_1x2[i] * 100.0), 3)
    delta_p_max = max(deltas.values()) if deltas else 0.0
    if delta_p_max <= 6.0:
        nivel_coherencia, bono_coherencia = "Sin Incongruencia", 10.0
    elif delta_p_max <= 12.0:
        nivel_coherencia, bono_coherencia = "Divergencia Moderada", -10.0
    else:
        nivel_coherencia, bono_coherencia = "Incongruencia Grave", -25.0

    # C4 — P_est, EV, Score (0..100) e IRA por mercado (calibración definitiva v2.2.0 · Sección 5)
    bono_lineups = 15.0 if L == "CONFIRMADAS" else (12.0 if L == "POSIBLES" else 5.0)
    for row in comparativa_rows:
        c_m = float(row["cuota_real"])
        nv_row = row["prob_novig"]
        p_novig_pct = float(nv_row) * 100.0 if nv_row is not None else (100.0 / c_m)
        pia_row = row["prob_ia"]
        if pia_row is not None:
            w_nv, w_ia = (0.50, 0.50) if L == "CONFIRMADAS" else (0.60, 0.40)
            p_est = w_nv * p_novig_pct + w_ia * float(pia_row) * 100.0
            delta_row = abs(float(pia_row) * 100.0 - p_novig_pct)
        else:
            p_est = p_novig_pct
            delta_row = 0.0
        ev_pct = ((p_est / 100.0) * c_m - 1.0) * 100.0
        # Escala definitiva Bono EV (Sección 5): corrige error tipográfico previo (+5 → +25) y penaliza EV < -2%
        if ev_pct >= 5.0:
            bono_ev = 25.0
        elif ev_pct >= 2.0:
            bono_ev = 15.0
        elif ev_pct >= 0.0:
            bono_ev = 8.0
        elif ev_pct >= -2.0:
            bono_ev = 0.0
        else:
            bono_ev = -15.0
        imp_row = row.get("total_imp") or 0.0
        if row["tipo_mercado"] == "1x2":
            pen_ov = 8.0 if 1.1200 < imp_row <= 1.2500 else 0.0
        else:
            pen_ov = 8.0 if 1.0800 < imp_row <= 1.2000 else 0.0
        score = max(0.0, min(100.0, p_est * 0.50 + bono_ev + bono_lineups + bono_coherencia - pen_ov))
        row["p_est"] = round(p_est, 3)
        row["ev_pct"] = round(ev_pct, 3)
        row["score"] = round(score, 2)
        row["ira"] = round(ev_pct * (score / 100.0), 3)
        row["delta_p"] = round(delta_row, 3)
        row["bono_ev"] = bono_ev
        row["descalificado"] = c_m < 1.10

    # Evaluar Bet Builder
    bb_info = _evaluate_bet_builder(tb.model_dump())

    bajas_criticas = m.bajas_criticas_en_favorito
    clima_adverso = m.clima_adverso or m.clima.adverso
    fuente_valida = tb.fuente.strip().lower() in ("sofascore pro", "sofascore odds", "sofascore", "triunfobet")

    # Matriz definitiva Bloque 6 (Sección 5 — deroga umbrales v2.1.0)
    def _qualifies_a(r: Dict[str, Any]) -> bool:
        return (
            r["cuota_real"] >= 1.10
            and r["ev_pct"] >= 1.5
            and r["score"] >= 68.0
            and delta_p_max <= 6.0
            and imp_1x2 <= 1.0800
            and not bajas_criticas
            and not clima_adverso
        )

    def _qualifies_b(r: Dict[str, Any]) -> bool:
        return (
            r["cuota_real"] >= 1.10
            and r["ev_pct"] >= -3.0
            and r["score"] >= 52.0
            and delta_p_max <= 12.0
            and imp_1x2 <= 1.1000
            and not (delta_p_max > 12.0 and L != "CONFIRMADAS")
        )

    main_keys = {"1", "X", "2", "1X", "X2", "12", "BTTS_Si", "BTTS_No", "Over_1.5", "Over_2.5", "Under_2.5", "Under_3.5"}
    pick_pool = [r for r in comparativa_rows if r["key"] in main_keys and not r["descalificado"]]
    mejor_pick = (
        max(pick_pool, key=lambda r: (_qualifies_a(r), _qualifies_b(r), r["score"], r["ev_pct"], r["p_est"]))
        if (pick_pool and c1_ok)
        else None
    )

    divergencia_modelos = False
    if mejor_pick:
        pg_val = mejor_pick["poisson_global"]
        ps_val = mejor_pick["poisson_split"]
        pia_val = mejor_pick["prob_ia"]
        if pg_val is not None and ps_val is not None and abs(pg_val - ps_val) > 0.14:
            divergencia_modelos = True
        if pia_val is not None and pg_val is not None and abs(pia_val - pg_val) > 0.18:
            divergencia_modelos = True

    # C6 — Selección independiente de Bloques 7 y 8 (se evalúa antes del sello final para respetar coherencia B6 ↔ B7)
    operable = c1_ok and fuente_valida and not alerta_ia
    b7_winner: Optional[Dict[str, Any]] = None
    b8_winner: Optional[Dict[str, Any]] = None
    b8_heredado = False
    b8_alternativa_secundaria = False
    b8_pool: List[Dict[str, Any]] = []
    if operable:
        # Bloque 7 (Escalera): unitarias 1.10–1.60; baja varianza o 1X2 con probabilidad >= 70%
        b7_pool = [
            r for r in comparativa_rows
            if not r["descalificado"]
            and 1.10 <= r["cuota_real"] <= 1.60
            and delta_p_max <= 12.0
            and r["delta_p"] <= 12.0
            and (
                r["key"] in B7_LOW_VARIANCE_KEYS
                or (r["key"] in ("1", "X", "2") and r["p_est"] >= 70.0)
            )
        ]
        if b7_pool:
            b7_winner = sorted(
                b7_pool,
                key=lambda r: (-r["p_est"], -r["score"], r["delta_p"], B7_PRECEDENCE.get(r["key"], 9)),
            )[0]

        # Bloque 8 (Superlibre): totalmente libre, coherente con la tesis del reporte y sin vacíos injustificados
        valid_b8 = [r for r in comparativa_rows if r["cuota_real"] > 1.0]
        favors_btts_si = (prob_ia_btts_si >= 0.55) or (p_glob["BTTS_Si"] >= 0.56)
        favors_over_goals = (p_glob["Over_2.5"] >= 0.55) or (float(goles_ia.get("over_2_5") or 0.0) >= 0.55)
        favors_under_goals = (p_glob["Under_2.5"] >= 0.58) or (float(goles_ia.get("under_2_5") or 0.0) >= 0.58)
        favors_btts_no = (prob_ia_btts_no >= 0.58) and (p_glob["BTTS_No"] >= 0.56)
        ia_p1 = float(ia.prob_1x2.get("1") or 0.0)
        ia_p2 = float(ia.prob_1x2.get("2") or 0.0)
        strong_away = ia_p2 >= 0.50 and p_glob["2"] >= 0.48
        strong_home = ia_p1 >= 0.50 and p_glob["1"] >= 0.48

        def _contradicts_thesis(r: Dict[str, Any]) -> bool:
            k = r["key"]
            if k == "BTTS_No" and (favors_btts_si or favors_over_goals):
                return True
            if k == "BTTS_Si" and (favors_btts_no and favors_under_goals):
                return True
            if k in ("Under_1.5", "Under_2.5") and (favors_over_goals and favors_btts_si):
                return True
            if k in ("Over_2.5", "Over_3.5") and (favors_under_goals and favors_btts_no):
                return True
            if k in ("1", "1X") and strong_away:
                return True
            if k in ("2", "X2") and strong_home:
                return True
            return False

        coherent_b8 = [r for r in valid_b8 if not _contradicts_thesis(r)]
        b8_contra_trend = False

        # Tier 1: +EV y coherente con la tesis
        b8_primary = sorted(
            [r for r in coherent_b8 if r["ev_pct"] >= 0.0],
            key=lambda r: (-r["ira"], -r["p_est"], B8_LIQUIDITY.get(r["key"], 9)),
        )
        if b8_primary:
            b8_pool = b8_primary
            b8_winner = b8_primary[0]
        else:
            # Tier 2: contingencia de riesgo moderado y coherente (EV >= -2.5% y Score >= 55.0)
            b8_cont = sorted(
                [r for r in coherent_b8 if r["ev_pct"] >= -2.5 and r["score"] >= 55.0],
                key=lambda r: (-r["score"], -r["ev_pct"], -r["p_est"], B8_LIQUIDITY.get(r["key"], 9)),
            )
            if b8_cont:
                b8_pool = b8_cont
                b8_winner = b8_cont[0]
                b8_alternativa_secundaria = True
            else:
                # Tier 3: rescate por convicción estadística (evita SIN VALOR OPERATIVO vacío cuando hay señal real)
                b8_main_keys = {"1", "2", "1X", "X2", "BTTS_Si", "BTTS_No", "Over_1.5", "Over_2.5", "Under_2.5", "Under_3.5"}
                b8_rescue = sorted(
                    [
                        r for r in coherent_b8
                        if r["key"] in b8_main_keys
                        and r["cuota_real"] >= 1.15
                        and r["ev_pct"] >= -5.5
                        and (r["p_est"] >= 55.0 or (r["poisson_global"] or 0.0) >= 0.55)
                    ],
                    key=lambda r: (-r["ev_pct"], -r["score"], -r["p_est"], B8_LIQUIDITY.get(r["key"], 9)),
                )
                if b8_rescue:
                    b8_pool = b8_rescue
                    b8_winner = b8_rescue[0]
                    b8_alternativa_secundaria = True
                elif b7_winner is not None and not _contradicts_thesis(b7_winner):
                    b8_pool = [b7_winner]
                    b8_winner = b7_winner
                    b8_heredado = True
                    b8_alternativa_secundaria = True
                else:
                    # Último recurso contra-tendencia: solo con ventaja cuantitativa explícita muy fuerte
                    b8_ct = sorted(
                        [r for r in valid_b8 if r["ev_pct"] >= 5.0 and r["score"] >= 65.0],
                        key=lambda r: (-r["ira"], -r["ev_pct"], -r["p_est"]),
                    )
                    if b8_ct:
                        b8_pool = b8_ct
                        b8_winner = b8_ct[0]
                        b8_contra_trend = True

    # C5 — Bloque 6: Veredicto consolidado excluyente + coherencia obligatoria B6 ↔ B7
    if not c1_ok:
        calidad = "REAUDITAR"
        etiqueta_b6 = "REAUDITAR"
        razon = (
            "Las cuotas principales 1X2 están incompletas o presentan valores inconsistentes. "
            "Se recomienda re-auditar el partido en SofaScore PRO para obtener una lectura confiable."
        )
    elif not fuente_valida or alerta_ia:
        calidad = "SIN PICK"
        etiqueta_b6 = "SIN PICK"
        razon = (
            "La fuente de cuotas registrada no corresponde a una lectura válida de SofaScore PRO. "
            "Actualice los datos antes de tomar una decisión operativa."
            if not fuente_valida
            else "Las probabilidades reportadas por el módulo de análisis presentan un desajuste en su suma total. "
                 "Conviene aguardar una nueva lectura verificada."
        )
    elif mejor_pick is not None and _qualifies_a(mejor_pick):
        calidad = "CALIDAD A"
        etiqueta_b6 = "CALIDAD A · LA BUENA"
        razon = (
            f"Alta convergencia entre la lectura estadística y el mercado en {mejor_pick['mercado']} a cuota "
            f"{mejor_pick['cuota_real']:.2f}. El valor proyectado se mantiene favorable con márgenes controlados "
            "y sin bajas críticas reportadas."
        )
    elif mejor_pick is not None and _qualifies_b(mejor_pick):
        calidad = "CALIDAD B"
        etiqueta_b6 = "CALIDAD B · LA MENOS MALA"
        razon = (
            f"Concesión controlada en {mejor_pick['mercado']} a cuota {mejor_pick['cuota_real']:.2f}. "
            "Existe respaldo estadístico suficiente para gestionar capital con cautela mediante cobertura de riesgo."
        )
    elif b7_winner is not None:
        # Regla de consistencia Sección 5: si Bloque 7 sella un pick, Bloque 6 debe ser al menos CALIDAD B · LA MENOS MALA
        calidad = "CALIDAD B"
        etiqueta_b6 = "CALIDAD B · LA MENOS MALA"
        mejor_pick = b7_winner
        razon = (
            f"Se respalda una cobertura conservadora en {b7_winner['mercado']} a cuota {b7_winner['cuota_real']:.2f} "
            "aprobada por el filtro de escalera. El partido se califica como Calidad B para evitar contradicciones "
            "entre la evaluación global y la selección de cobertura."
        )
    else:
        calidad = "SIN PICK"
        etiqueta_b6 = "SIN PICK"
        if delta_p_max > 12.0 and L != "CONFIRMADAS":
            razon = (
                "Existe una discrepancia pronunciada entre el análisis de SofaScore PRO y la valoración de las cuotas "
                "mientras las alineaciones aún no están confirmadas. Se sugiere esperar al once titular oficial."
            )
        elif mejor_pick is None:
            razon = (
                "No se encontraron mercados principales elegibles con cuota igual o superior a 1.10 tras depurar "
                "los márgenes del encuentro. Se recomienda pasar de este partido."
            )
        else:
            razon = (
                f"Ningún mercado alcanza el mínimo de consistencia requerido para operar con seguridad. "
                f"La opción más cercana ({mejor_pick['mercado']} a cuota {mejor_pick['cuota_real']:.2f}) no compensa "
                "el margen actual ni la dispersión proyectada."
            )

    best_score = float(mejor_pick["score"]) if mejor_pick else 0.0
    lineup_desc = (
        "confirmadas en acta oficial"
        if L == "CONFIRMADAS"
        else ("proyectadas por SofaScore PRO" if L == "POSIBLES" else "aún no disponibles")
    )
    justificacion_logica = (
        f"La lectura conjunta muestra {nivel_coherencia.lower()} entre el modelo predictivo de SofaScore PRO "
        f"y las cuotas de referencia del encuentro. Con alineaciones {lineup_desc} y margen del mercado principal "
        f"en {ov_1x2*100:.1f}%, la consistencia global se ubica en {best_score:.0f} puntos sobre 100."
    )
    motor_6_compuertas = {
        "version": "2.2.0",
        "c1_integridad_ok": c1_ok,
        "overround_1x2": round(imp_1x2, 4),
        "mercados_purgados": mercados_purgados,
        "c2_lineups": L,
        "c3_delta_p": deltas,
        "c3_delta_p_max": round(delta_p_max, 3),
        "c3_nivel": nivel_coherencia,
        "c3_bono_coherencia": bono_coherencia,
        "c4_bono_lineups": bono_lineups,
        "c5_veredicto": etiqueta_b6,
        "api_externa": False,
    }

    # H2H filtering (<5 years)
    ref_year = _extract_year(m.fecha_hora) or dt.date.today().year
    h2h_filtered, h2h_discarded = _filter_h2h([h.model_dump() for h in m.contexto.h2h], ref_year)

    # Bloque 7 — Escalera (redacción ejecutiva sin fórmulas crudas)
    if b7_winner:
        cuota_mp: Optional[float] = b7_winner["cuota_real"]
        pick_b7 = f"{b7_winner['mercado']} — Cuota: {b7_winner['cuota_real']:.2f}"
        if bb_info["activo"] and bb_info["veto"]:
            b7_decision = f"NO SELLAR COMBINADA (VETO) — Alternativa simple: {pick_b7}"
            cumplio_reglas = "NO"
            b7_motivo = (
                "La combinada creada presenta un recorte de cuota excesivo respecto al producto teórico. "
                f"Se sugiere mantener únicamente la selección simple {b7_winner['mercado']} a cuota {b7_winner['cuota_real']:.2f}, "
                "que sí respeta la estructura conservadora de la escalera."
            )
        else:
            tipo_esc = "SELLAR SIMPLE" if 1.25 <= float(cuota_mp) <= 1.60 else "SELLAR EN COMBINADA"
            b7_decision = f"{tipo_esc} — {pick_b7}"
            cumplio_reglas = "SÍ"
            alt_b7 = next((r for r in comparativa_rows if r["key"] != b7_winner["key"] and r["key"] in ("Under_2.5", "Over_2.5", "1", "2")), None)
            alt_txt = (
                f"Supera a la alternativa directa ({alt_b7['mercado']} a cuota {alt_b7['cuota_real']:.2f}), "
                "que ofrece una dispersión de riesgo mayor frente al objetivo de resguardo."
                if alt_b7
                else "Presenta menor varianza que los mercados directos de resultado y mayor solidez defensiva."
            )
            b7_motivo = (
                f"La cuota {b7_winner['cuota_real']:.2f} se encuentra dentro del rango unitario autorizado (1.10 a 1.60) "
                f"y proyecta un respaldo combinado del {b7_winner['p_est']:.1f}%. {alt_txt}"
            )
    else:
        cuota_mp = None
        pick_b7 = "REAUDITAR" if not c1_ok else "SIN SELECCIÓN ELEGIBLE"
        b7_decision = "REAUDITAR" if not c1_ok else "NO SELLAR"
        cumplio_reglas = "N/A"
        b7_motivo = (
            "Se requiere una nueva lectura de cuotas en SofaScore PRO antes de evaluar la escalera."
            if not c1_ok
            else "Ningún mercado de baja varianza cumple simultáneamente el rango de 1.10 a 1.60 y la convergencia requerida."
        )

    # Bloque 8 — Superlibre (redacción ejecutiva + contingencia Alternativa Secundaria)
    b8_contra_trend = locals().get("b8_contra_trend", False)
    secondary_pick = next((r for r in b8_pool if b8_winner is None or r["key"] != b8_winner["key"]), None)
    if b8_winner:
        top_sc = poisson_glob.get("top_scores") or []
        sc_txt = " o ".join(s["marcador"] for s in top_sc[:2]) if top_sc else "marcadores cerrados"
        goles_esp = lam_l_glob + lam_v_glob
        if b8_contra_trend:
            pick_b8 = f"{b8_winner['mercado']} (Contra-tendencia justificada) — Cuota: {b8_winner['cuota_real']:.2f}"
            b8_decision = f"SELLAR — {pick_b8}"
            b8_motivo = (
                f"Aunque el guion base apuntaba a otra línea, {b8_winner['mercado']} a cuota {b8_winner['cuota_real']:.2f} "
                f"muestra una ineficiencia cuantitativa muy marcada (ventaja estimada del {b8_winner['ev_pct']:+.1f}%). "
                f"Con {goles_esp:.1f} goles esperados y marcadores probables como {sc_txt}, se documenta como opción contra-tendencia."
            )
        elif b8_alternativa_secundaria:
            pick_b8 = f"{b8_winner['mercado']} (Alternativa Secundaria · Riesgo Moderado) — Cuota: {b8_winner['cuota_real']:.2f}"
            b8_decision = f"SELLAR — {pick_b8}"
            b8_motivo = (
                f"Sin una ventaja neta elevada en el mercado abierto, se prioriza la línea coherente de mayor convicción "
                f"({b8_winner['mercado']} a cuota {b8_winner['cuota_real']:.2f}, respaldo combinado del {b8_winner['p_est']:.1f}%). "
                f"Los {goles_esp:.1f} goles esperados y la proyección hacia {sc_txt} sostienen el guion del encuentro."
            )
        else:
            pick_b8 = f"{b8_winner['mercado']} — Cuota: {b8_winner['cuota_real']:.2f}"
            b8_decision = f"SELLAR — {pick_b8}"
            b8_motivo = (
                f"{b8_winner['mercado']} lidera el análisis libre por su equilibrio entre rendimiento esperado y solidez "
                f"estadística (probabilidad combinada del {b8_winner['p_est']:.1f}%). "
                f"Los {goles_esp:.1f} goles esperados y los marcadores más frecuentes ({sc_txt}) respaldan esta colocación sin techo de cuota."
            )
    else:
        pick_b8 = "SIN VALOR OPERATIVO"
        b8_decision = "REAUDITAR" if not c1_ok else "SIN VALOR OPERATIVO"
        b8_motivo = (
            "Las cuotas base no pasaron el control de integridad; se requiere re-auditar el encuentro."
            if not c1_ok
            else "Ninguna opción disponible alcanza el umbral mínimo de ventaja ni la cota de contingencia de riesgo moderado. "
                 "Conviene reservar el capital para un partido con mayor claridad estadística."
        )

    # Redacción humana de Bloque 6 (La buena, La menos mala, Dinero real)
    home_lbl = m.equipo_local or m.partido.split(" vs")[0].strip()
    away_lbl = m.equipo_visita or (m.partido.split(" vs")[1].lstrip(". ").strip() if " vs" in m.partido else "Visita")
    if mejor_pick and calidad == "CALIDAD A":
        b6_la_buena = (
            f"{mejor_pick['mercado']} a cuota {mejor_pick['cuota_real']:.2f}. "
            f"La probabilidad proyectada por el modelo combinado alcanza un {mejor_pick['p_est']:.1f}%, "
            f"superando la valoración implícita del mercado con un margen favorable de {mejor_pick['ev_pct']:+.1f}%."
        )
    elif mejor_pick and b7_winner and b7_winner["key"] != mejor_pick["key"]:
        b6_la_buena = (
            f"{b7_winner['mercado']} a cuota {b7_winner['cuota_real']:.2f}. "
            f"Probabilidad combinada del {b7_winner['p_est']:.1f}% con respaldo consistente en el rendimiento "
            f"reciente de {home_lbl} frente a {away_lbl}."
        )
    else:
        b6_la_buena = (
            "Sin selección principal de Calidad A en esta jornada. "
            "Los precios actuales no ofrecen un margen neto suficiente para una entrada directa sin concesiones."
        )

    b6_la_menos_mala = (
        f"{b7_winner['mercado']} a cuota {b7_winner['cuota_real']:.2f}. "
        f"Alternativa conservadora de resguardo de capital respaldada por una probabilidad estimada del "
        f"{b7_winner['p_est']:.1f}% para encuentros de esta densidad táctica."
        if b7_winner
        else (bb_info["detalle"] if bb_info["activo"] else "No se identifica una cobertura de escalera que justifique arriesgar capital en este encuentro.")
    )

    if calidad == "CALIDAD A" and mejor_pick:
        dinero_real = (
            f"Conviene priorizar la entrada simple en {mejor_pick['mercado']} a cuota {mejor_pick['cuota_real']:.2f}, "
            "evitando forzar combinadas que recorten el valor neto obtenido en la lectura pre-partido."
        )
    elif b7_winner:
        dinero_real = (
            f"La ventaja práctica se consolida protegiendo el capital mediante {b7_winner['mercado']} "
            f"a cuota {b7_winner['cuota_real']:.2f}. Evita la exposición innecesaria a resultados secos frente a un rival competitivo."
        )
    else:
        dinero_real = (
            "La recomendación prudente para dinero real es pasar de este encuentro y esperar confirmaciones oficiales "
            "o una mejor oportunidad en la cartelera."
        )

    # Available picks for Nivel 1 selector
    available_picks: List[Dict[str, Any]] = []
    if calidad not in ("SIN PICK", "REAUDITAR"):
        for row in sorted(
            comparativa_rows,
            key=lambda x: x.get("ev_pct", -900.0),
            reverse=True,
        ):
            if row["key"] in {"1", "X", "2", "1X", "X2", "BTTS_Si", "BTTS_No", "Over_1.5", "Over_2.5", "Under_3.5", "Under_4.5"} or row["key"].startswith(("Corners_Over_", "Tarjetas_Over_")):
                available_picks.append(
                    {
                        "label": f"{row['mercado']} @ {row['cuota_real']:.2f}",
                        "cuota": row["cuota_real"],
                        "ev": round(row["ev_pct"] / 100.0, 4),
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
    if c1_ok and delta_p_max > 6.0:
        coherencia_alertas.append(f"C3: {nivel_coherencia} — ΔP_max IA vs No-Vig = {delta_p_max:.1f}%.")
    for purg in mercados_purgados:
        coherencia_alertas.append(f"C1: mercado purgado por O_bin fuera de [1.0100, 1.2000]: {purg}.")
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
            "racha_local": {**m.contexto.racha_local.model_dump(), "ultimos_10": sanitizar_racha(m.contexto.racha_local.ultimos_10)},
            "racha_visita": {**m.contexto.racha_visita.model_dump(), "ultimos_10": sanitizar_racha(m.contexto.racha_visita.ultimos_10)},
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
            "la_buena": b6_la_buena,
            "la_menos_mala": b6_la_menos_mala,
            "dinero_real": dinero_real,
            "etiqueta_bloque_6": etiqueta_b6,
            "justificacion_logica": justificacion_logica,
            "motor_6_compuertas": motor_6_compuertas,
            "bankroll_prueba": f"${m.bankroll_prueba_min:.2f}–${m.bankroll_prueba_max:.2f}",
            "etiqueta_auditoria": calidad,
            "razon": razon,
            "bet_builder": bb_info,
            "stake_kelly_sugerido": calc_kelly_stake(
                (mejor_pick["p_est"] / 100.0) if (mejor_pick and calidad in ("CALIDAD A", "CALIDAD B")) else None,
                mejor_pick["cuota_real"] if mejor_pick else None,
                bankroll=100.0,
                kelly_fraction=0.25,
                max_stake_pct=3.0,
            ),
        },
        "bloque_7_escalera": {
            "titulo": "Bloque 7 — Escalera (Piso 1.10 · Tope 1.60 unitaria)",
            "piso_cuota": 1.10,
            "techo_cuota_unitaria": 1.60,
            "rango_combinado": "Sin límite en combinadas",
            "max_selecciones": 2,
            "max_bet_builders": 1,
            "decision": b7_decision,
            "pick_b7": pick_b7,
            "motivo_tecnico": b7_motivo,
            "seleccion": (
                {"label": f"{b7_winner['mercado']} @ {b7_winner['cuota_real']:.2f}", "cuota": b7_winner["cuota_real"], "key": b7_winner["key"]}
                if b7_winner
                else None
            ),
            "cuota_referencia": round(cuota_mp, 2) if cuota_mp else None,
            "veto_bet_builder": bb_info["veto"],
            "cumplio_reglas_excel": cumplio_reglas,
        },
        "bloque_8_superlibre": {
            "titulo": "Bloque 8 — Superlibre (Cuota Totalmente Libre)",
            "decision": b8_decision,
            "pick_b8": pick_b8,
            "ira": b8_winner["ira"] if b8_winner else None,
            "heredado_bloque_7": b8_heredado,
            "es_alternativa_secundaria": b8_alternativa_secundaria,
            "seleccion": (
                {"label": f"{b8_winner['mercado']} @ {b8_winner['cuota_real']:.2f}", "cuota": b8_winner["cuota_real"], "key": b8_winner["key"]}
                if b8_winner
                else None
            ),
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
        "mejor_ev": round(mejor_pick["ev_pct"] / 100.0, 4) if mejor_pick else None,
        "etiqueta_bloque_6": etiqueta_b6,
        "justificacion_logica": justificacion_logica,
        "motor_6_compuertas": motor_6_compuertas,
        "overround_1x2": round(ov_1x2, 4),
        "overround_btts": round(ov_btts, 4),
        "novig_1x2": {k: round(v, 4) for k, v in nv_1x2.items()},
        "poisson_global": p_glob,
        "poisson_split": p_sp if poisson_split else None,
        "reporte_8_bloques": reporte_8_bloques,
        "available_picks": available_picks,
        "input_snapshot": data,
    }
