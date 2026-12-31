from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field


class ClimaInfo(BaseModel):
    temperatura_c: Optional[float] = None
    precipitacion_pct: Optional[float] = None
    viento_kmh: Optional[float] = None
    condicion: str = "Normal"
    adverso: bool = False


class BttsIA(BaseModel):
    pick: Literal["Sí", "No", "Si"] = "No"
    confianza: float = Field(default=0.5, ge=0.0, le=1.0)


class MarcadorProb(BaseModel):
    marcador: str
    probabilidad: float = Field(ge=0.0, le=1.0)


class EstimadosIA(BaseModel):
    tarjetas_amarillas: Optional[float] = None
    corners_totales: Optional[float] = None


class SofascoreIA(BaseModel):
    prob_1x2: Dict[str, float] = Field(
        default_factory=lambda: {"1": 0.34, "X": 0.33, "2": 0.33}
    )
    goles_prob: Dict[str, float] = Field(default_factory=dict)
    btts_ia: BttsIA = Field(default_factory=BttsIA)
    marcadores_top: List[MarcadorProb] = Field(default_factory=list)
    estimados_ia: EstimadosIA = Field(default_factory=EstimadosIA)
    resumen_ia: str = ""
    jugadores_clave_local: List[Dict[str, Any]] = Field(default_factory=list)
    jugadores_clave_visita: List[Dict[str, Any]] = Field(default_factory=list)


class EquipoTabla(BaseModel):
    posicion: int
    equipo: str
    pj: int
    dif: int
    pts: int


class RachaResumen(BaseModel):
    ultimos_10: str = "0V-0E-0D"
    gf: int = 0
    gc: int = 0
    detalle_ultimos_5: List[Literal["V", "E", "D", "W", "L"]] = Field(default_factory=list)
    nota: str = ""


class H2HEntry(BaseModel):
    fecha: str  # YYYY-MM-DD or DD/MM/YYYY
    anio: Optional[int] = None
    local: str
    visitante: str
    marcador: str
    descartado_por_antiguedad: bool = False


class BajaClave(BaseModel):
    equipo: str
    jugador: str
    rol: Literal["ofensiva", "contención", "portería", "defensa", "medio"] = "ofensiva"
    motivo: str = "Lesión"
    impacto_alto: bool = True


class ArbitroInfo(BaseModel):
    nombre: str = "Por confirmar"
    partidos_temporada: int = 0
    amarillas_promedio: float = 0.0
    rojas_promedio: float = 0.0
    penales_promedio: float = 0.0
    delta_amarillas: float = 0.0
    delta_rojas: float = 0.0
    delta_penales: float = 0.0
    historico_local: Dict[str, float] = Field(default_factory=dict)
    historico_visita: Dict[str, float] = Field(default_factory=dict)


class ContextoDeportivo(BaseModel):
    tabla: List[EquipoTabla] = Field(default_factory=list)
    racha_local: RachaResumen = Field(default_factory=RachaResumen)
    racha_visita: RachaResumen = Field(default_factory=RachaResumen)
    h2h: List[H2HEntry] = Field(default_factory=list)
    bajas_clave: List[BajaClave] = Field(default_factory=list)
    arbitro: ArbitroInfo = Field(default_factory=ArbitroInfo)
    nota_contexto: str = ""


class SeasonStatRow(BaseModel):
    metric: str
    local: float
    visita: float
    unit: str = ""


class StatsGlobal(BaseModel):
    gf_local: float
    gc_local: float
    gf_visita: float
    gc_visita: float
    corners_local: Optional[float] = None
    corners_visita: Optional[float] = None
    tarjetas_local: Optional[float] = None
    tarjetas_visita: Optional[float] = None
    comparativa: List[SeasonStatRow] = Field(default_factory=list)


class StatsSplitSede(BaseModel):
    gf_local_casa: Optional[float] = None
    gc_local_casa: Optional[float] = None
    gf_visita_fuera: Optional[float] = None
    gc_visita_fuera: Optional[float] = None


class StatsInput(BaseModel):
    global_stats: StatsGlobal
    split_sede: StatsSplitSede = Field(default_factory=StatsSplitSede)


class TriunfobetOdds(BaseModel):
    fuente: str = "Triunfobet"  # "Triunfobet" | "SofaScore" | "Winamax"
    odds_1x2: Dict[str, float] = Field(default_factory=dict, alias="1x2")
    doble_oportunidad: Dict[str, float] = Field(default_factory=dict)
    btts: Dict[str, float] = Field(default_factory=dict)
    goles_ou: Dict[str, Tuple[float, float]] = Field(default_factory=dict)
    corners_ou: Dict[str, Tuple[float, float]] = Field(default_factory=dict)
    tarjetas_ou: Dict[str, Tuple[float, float]] = Field(default_factory=dict)
    bet_builder_legs: List[Dict[str, Any]] = Field(default_factory=list)
    bet_builder_cuota_real: Optional[float] = None

    model_config = {"populate_by_name": True}


class LineupSnapshot(BaseModel):
    estado: Literal["NO_DISPONIBLE", "POSIBLES", "CONFIRMADAS"] = "NO_DISPONIBLE"
    titulares_local: List[str] = Field(default_factory=list)
    titulares_visita: List[str] = Field(default_factory=list)
    jugadores_clave_confirmados: List[str] = Field(default_factory=list)
    bajas_confirmadas: List[str] = Field(default_factory=list)


class MatchInput(BaseModel):
    match_id: Optional[str] = None
    partido: str
    equipo_local: Optional[str] = None
    equipo_visita: Optional[str] = None
    logo_local: Optional[str] = None
    logo_visita: Optional[str] = None
    logo_liga: Optional[str] = None
    team_id_local: Optional[str] = None
    team_id_visita: Optional[str] = None
    operator_match_name: Optional[str] = None
    liga: str = "Premier League"
    league_tag: str = "ENG-PL"
    fecha_hora: str  # ISO 8601
    estado_partido: Literal["PENDIENTE", "EN VIVO", "FINALIZADO"] = "PENDIENTE"
    clima: ClimaInfo = Field(default_factory=ClimaInfo)
    sofascore_ia: SofascoreIA
    contexto: ContextoDeportivo = Field(default_factory=ContextoDeportivo)
    stats: StatsInput
    triunfobet: TriunfobetOdds
    alineaciones: LineupSnapshot = Field(default_factory=LineupSnapshot)
    bajas_criticas_en_favorito: bool = False
    clima_adverso: bool = False
    marcador_final: Optional[str] = None
    corners_finales: Optional[int] = None
    tarjetas_finales: Optional[int] = None
    bankroll_prueba_min: float = 3.50
    bankroll_prueba_max: float = 4.00
    pass_label: Optional[str] = None


class UserPickSelection(BaseModel):
    pick_label: str
    cuota_seleccionada: Optional[float] = None
    bloque_origen: Literal["Bloque 7 (Escalera)", "Bloque 8 (Superlibre)", "Observación"] = "Bloque 7 (Escalera)"
    nota: str = ""


class SettlementRequest(BaseModel):
    match_id: Optional[str] = None
    resultado_override: Optional[Literal["VERDE", "ROJO", "NULO", "PENDIENTE_CIERRE"]] = None
    marcador_final: Optional[str] = None
    corners_finales: Optional[int] = None
    tarjetas_finales: Optional[int] = None


class AliasResolveRequest(BaseModel):
    sofascore_name: str
    operator_name: str
    league_tag: Optional[str] = None


class BatchAuditRequest(BaseModel):
    date: str
    force_reaudit: bool = False
    match_ids: Optional[List[str]] = None


class CalendarFetchRequest(BaseModel):
    date: str
    leagues: Optional[List[str]] = None
    use_browser: bool = False


class AliasEntry(BaseModel):
    canonical: str
    alias: str
