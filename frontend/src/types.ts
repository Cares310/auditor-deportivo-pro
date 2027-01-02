export interface AvailablePick {
  label: string;
  cuota: number | null;
  ev: number | null;
  key: string;
}

export interface MatchSummaryItem {
  id: string;
  match_date: string;
  kickoff_iso: string;
  kickoff_hhmm: string;
  liga: string;
  league_tag: string;
  partido: string;
  equipo_local: string;
  equipo_visita: string;
  logo_local?: string | null;
  logo_visita?: string | null;
  logo_liga?: string | null;
  operator_match_name: string | null;
  estado_partido: 'PENDIENTE' | 'EN VIVO' | 'FINALIZADO';
  estado_auditoria: string;
  semaforo_calidad: 'CALIDAD A' | 'CALIDAD B' | 'SIN PICK' | 'REVISAR' | 'REAUDITAR' | 'PENDIENTE';
  estado_emparejamiento: 'MATCH_CONFIRMADO' | 'REVISAR_MATCH';
  emparejamiento_detalle: string | null;
  estado_alineacion: 'NO_DISPONIBLE' | 'POSIBLES' | 'CONFIRMADAS';
  cambio_detectado: boolean;
  cambio_motivo: string | null;
  pick_usuario: string | null;
  pick_cuota: number | null;
  pick_bloque: string | null;
  pick_nota: string | null;
  pick_congelado_at: string | null;
  cuota_inicial: number | null;
  cuota_actual: number | null;
  estado_liquidacion: 'PENDIENTE_CIERRE' | 'VERDE' | 'ROJO' | 'NULO';
  marcador_final: string | null;
  corners_finales: number | null;
  tarjetas_finales: number | null;
  available_picks: AvailablePick[];
  mejor_pick: ComparativaRow | null;
  mejor_ev: number | null;
  overround_1x2: number | null;
  updated_at: string;
}

export interface ComparativaRow {
  key: string;
  mercado: string;
  cuota_real: number;
  prob_ia: number | null;
  poisson_global: number | null;
  poisson_split: number | null;
  prob_novig: number | null;
  overround: number | null;
  margen_estado: string;
  ev_ia: number | null;
  clasificacion_escalera: string;
  tipo_mercado?: '1x2' | 'binario';
  total_imp?: number | null;
  p_est?: number;
  ev_pct?: number;
  score?: number;
  ira?: number;
  delta_p?: number;
  descalificado?: boolean;
}

export interface PoissonLayer {
  lambda_local: number;
  lambda_visita: number;
  dixon_coles_rho?: number;
  probs: Record<string, number>;
  matrix_6x6: number[][];
  matrix_labels: string[];
  top_scores: { marcador: string; probabilidad: number }[];
}

export interface PassDiff {
  is_baseline: boolean;
  critical_change: boolean;
  steam_move?: boolean;
  max_imp_move_pct?: number;
  summary: string;
  odds_deltas: Record<string, { anterior: number; actual: number; delta: number }>;
  novig_deltas: Record<string, number>;
  ev_delta: number | null;
  ev_anterior?: number | null;
  ev_actual?: number | null;
  lineup_changes: string[];
  verdict_change: string | null;
}

export interface AuditPassRecord {
  id: string;
  match_id: string;
  pass_number: number;
  created_at: string;
  label: string;
  estado_alineacion: string;
  calidad: string;
  mejor_pick_label: string | null;
  mejor_pick_cuota: number | null;
  mejor_ev: number | null;
  overround_1x2: number | null;
  novig_1x2: Record<string, number>;
  odds_1x2: Record<string, number>;
  diff: PassDiff;
  report: MatchReport;
}

export interface MatchReport {
  partido: string;
  calidad: string;
  razon: string;
  mejor_pick: ComparativaRow | null;
  mejor_ev: number | null;
  overround_1x2: number;
  overround_btts: number;
  novig_1x2: Record<string, number>;
  poisson_global: Record<string, number>;
  poisson_split: Record<string, number> | null;
  available_picks: AvailablePick[];
  input_snapshot: any;
  reporte_8_bloques: {
    bloque_1_legibilidad: {
      titulo: string;
      partido: string;
      liga: string;
      league_tag: string;
      fecha_hora: string;
      fuente_cuotas: string;
      fuente_autenticada: boolean;
      cuotas_1x2_completas: boolean;
      clima: {
        temperatura_c?: number;
        precipitacion_pct?: number;
        viento_kmh?: number;
        condicion: string;
        adverso: boolean;
      };
      estado_alineacion: string;
    };
    bloque_2_contexto: {
      titulo: string;
      tabla: { posicion: number; equipo: string; pj: number; dif: number; pts: number }[];
      racha_local: { ultimos_10: string; gf: number; gc: number; detalle_ultimos_5: string[]; nota?: string };
      racha_visita: { ultimos_10: string; gf: number; gc: number; detalle_ultimos_5: string[]; nota?: string };
      h2h: { fecha: string; anio?: number; local: string; visitante: string; marcador: string; descartado_por_antiguedad: boolean }[];
      h2h_descartados_5y: number;
      bajas_clave: { equipo: string; jugador: string; rol: string; motivo: string; impacto_alto: boolean }[];
      bajas_criticas_en_favorito: boolean;
      arbitro: {
        nombre: string;
        partidos_temporada: number;
        amarillas_promedio: number;
        rojas_promedio: number;
        penales_promedio: number;
        delta_amarillas: number;
        delta_rojas: number;
        delta_penales: number;
        historico_local?: Record<string, number>;
        historico_visita?: Record<string, number>;
      };
      nota_contexto?: string;
    };
    bloque_3_coherencia: {
      titulo: string;
      suma_prob_ia_1x2: number;
      alerta_ia: boolean;
      divergencia_modelos: boolean;
      alertas: string[];
      estimados_ia: { tarjetas_amarillas?: number; corners_totales?: number };
    };
    bloque_4_margenes: {
      titulo: string;
      '1x2': { overround: number; total_imp: number; clasificacion: string; novig: Record<string, number>; cuotas: Record<string, number> };
      doble_oportunidad: { overround: number; novig: Record<string, number>; cuotas: Record<string, number> };
      btts: { overround: number; clasificacion: string; novig: Record<string, number>; cuotas: Record<string, number> };
      goles_ou: Record<string, { overround: number; clasificacion: string; novig: Record<string, number>; cuotas: Record<string, number> }>;
      corners_ou: Record<string, { overround: number; clasificacion: string; novig: Record<string, number>; cuotas: Record<string, number> }>;
      tarjetas_ou: Record<string, { overround: number; clasificacion: string; novig: Record<string, number>; cuotas: Record<string, number> }>;
    };
    bloque_5_comparativa: {
      titulo: string;
      filas: ComparativaRow[];
      poisson_global: PoissonLayer;
      poisson_split: PoissonLayer | null;
      season_comparison: { metric: string; local: number; visita: number; unit?: string }[];
    };
    bloque_6_veredicto: {
      titulo: string;
      la_buena: string;
      la_menos_mala: string;
      dinero_real?: string;
      lineup_verdict_badge?: string;
      bankroll_prueba: string;
      etiqueta_auditoria: string;
      etiqueta_bloque_6?: string;
      justificacion_logica?: string;
      motor_6_compuertas?: {
        version: string;
        c1_integridad_ok: boolean;
        overround_1x2: number;
        mercados_purgados: string[];
        c2_lineups: string;
        c3_delta_p: Record<string, number>;
        c3_delta_p_max: number;
        c3_nivel: string;
        c3_bono_coherencia: number;
        c4_bono_lineups: number;
        c5_veredicto: string;
        api_externa: boolean;
      };
      razon: string;
      bet_builder: {
        activo: boolean;
        cuota_teorica: number | null;
        cuota_real: number | null;
        recorte_pct: number;
        veto: boolean;
        detalle: string;
      };
      stake_kelly_sugerido?: {
        pct_banca: number;
        monto: number;
        edge: number;
        recomendado: boolean;
      };
    };
    bloque_7_escalera: {
      titulo: string;
      piso_cuota: number;
      techo_cuota_unitaria?: number;
      rango_combinado: string;
      max_selecciones: number;
      max_bet_builders: number;
      decision: string;
      pick_b7?: string;
      motivo_tecnico?: string;
      seleccion?: { label: string; cuota: number; key: string } | null;
      cuota_referencia: number | null;
      veto_bet_builder: boolean;
      cumplio_reglas_excel: string;
    };
    bloque_8_superlibre: {
      titulo: string;
      decision: string;
      pick_b8?: string;
      ira?: number | null;
      heredado_bloque_7?: boolean;
      es_alternativa_secundaria?: boolean;
      seleccion?: { label: string; cuota: number; key: string } | null;
      motivo: string;
      alternativa_secundaria: string | null;
      tipo_excel: string;
    };
  };
}

export interface RadarSignalItem {
  equipo: string;
  titulo: string;
  fuente: string;
  link: string;
  fecha: string;
  severidad: 'SEÑAL ALTA' | 'SEÑAL MEDIA' | 'RUIDO';
  categoria: string;
  fuente_confiable: boolean;
  tier_label: string;
}

export interface RadarSignalsPayload {
  scanned_at: string;
  window_hours: number;
  counts: { alta: number; media: number; ruido: number };
  sugerir_veto: boolean;
  veto_tipo: 'bajas' | 'clima' | null;
  motivo_veto: string;
  items: RadarSignalItem[];
  error?: string;
  warnings?: string[];
}

export interface CdpDiagnostic {
  ok?: boolean;
  mode?: string;
  sofascore_status?: string;
  sofascore_ai_found?: boolean;
  triunfobet_status?: string;
  triunfobet_detail?: string;
  antibot?: boolean;
}

export interface MatchDetail extends MatchSummaryItem {
  report: MatchReport;
  passes: AuditPassRecord[];
  radar_signals?: RadarSignalsPayload | null;
  cdp_diagnostic?: CdpDiagnostic;
}

export interface DaySummaryResponse {
  date: string;
  matches: MatchSummaryItem[];
  summary: {
    total: number;
    pendientes: number;
    en_cache: number;
    calidad_a: number;
    calidad_b: number;
    sin_pick: number;
    cambios: number;
    pendientes_cierre: number;
  };
  empty_message: string | null;
}

export interface SystemStatus {
  state: 'IDLE' | 'RUNNING' | 'PAUSADO_ANTIBOT' | 'PAUSADO_AUTENTICACION' | 'ERROR';
  pause_reason: string | null;
  processed_count: number;
  last_ram_mb: number;
  playwright_installed: boolean;
  profile_has_session?: boolean;
  cdp_port?: number;
  last_log: string;
}

export interface SessionCheckResponse {
  cdp_alive: boolean;
  profile_has_data: boolean;
  sofascore_logged_in: boolean | null;
  sofascore_pro_verified?: boolean;
  sofascore_user: string | null;
  triunfobet_url: string;
  active_tabs: string[];
  profile_dir: string;
}

export interface StrategyStats {
  total: number;
  won: number;
  lost: number;
  settled: number;
  hit_rate_pct: number;
  net_units: number;
  yield_pct: number;
  active_streak: number;
  rules_compliance_pct?: number;
  recommended?: number;
  executed?: number;
}

export interface DashboardAnalytics {
  days: number;
  today: string;
  carry_over: {
    prev_pending_settle: number;
    exceptions_count: number;
  };
  latest_day: {
    total: number;
    sealed: number;
    verde: number;
    rojo: number;
    nulo: number;
    pendiente: number;
    hit_rate_pct: number;
  };
  escalera: StrategyStats;
  superlibre: StrategyStats;
  semaforos_cmp: { calidad: string; total: number; won: number; lost: number; hit_rate_pct: number }[];
  trend: { date: string; total: number; verde: number; rojo: number; hit_rate_pct: number }[];
  top_leagues: { league_tag: string; matches: number; won: number; lost: number; hit_rate_pct: number | null; avg_ev_pct: number }[];
  bottom_leagues: { league_tag: string; matches: number; won: number; lost: number; hit_rate_pct: number | null; avg_ev_pct: number }[];
}

export interface HistoryBalanceResponse {
  date: string;
  readonly: boolean;
  balance: {
    total_matches: number;
    total_picks: number;
    units_staked: number;
    units_returned: number;
    net_units: number;
    roi_pct: number;
    verde: number;
    rojo: number;
    nulo: number;
    pendiente_cierre: number;
    avg_clv_pct?: number;
    stop_loss_u?: number;
    stop_loss_triggered?: boolean;
  };
  escalera: { total: number; verde: number; rojo: number; hit_rate_pct: number; net_units: number; yield_pct: number };
  superlibre: { total: number; verde: number; rojo: number; hit_rate_pct: number; net_units: number; yield_pct: number };
  calibracion_mercados?: { mercado: string; total: number; verde: number; rojo: number; net_units: number; hit_rate_pct: number }[];
  matches: MatchSummaryItem[];
  tsv_text: string;
}

export interface ExceptionsResponse {
  total: number;
  name_conflicts: MatchSummaryItem[];
  data_failures: {
    id: string;
    partido: string;
    league_tag: string;
    error_code: string;
    detalle: string;
    updated_at: string;
  }[];
}

export interface AppSettings {
  active_leagues: string[];
  odds_drift_threshold: number;
  jitter_min_s: number;
  jitter_max_s: number;
  recycle_every_matches: number;
  update_repo_url?: string;
  bankroll_total?: number;
  kelly_fraction?: number;
  max_stake_pct?: number;
  daily_stop_loss_u?: number;
  gemini_api_key?: string;
  data_source_mode?: 'espn_fast' | 'cdp_sofascore_triunfobet';
  triunfobet_url?: string;
}

export interface LeagueCatalogItem {
  tag: string;
  country: string;
  name: string;
  espn_slug: string;
}

export interface UpdateInfo {
  ok: boolean;
  current_version: string;
  latest_version: string;
  tag_name?: string;
  has_update: boolean;
  repo_url: string;
  release_url: string;
  download_url: string | null;
  asset_name: string | null;
  asset_size_mb?: number | null;
  release_notes: string;
  error?: string;
}

export interface OddsUpdatePayload {
  fuente?: string;
  odds_1x2?: Record<string, number>;
  btts?: Record<string, number>;
  goles_ou?: Record<string, [number, number]>;
  bet_builder_cuota_real?: number | null;
}
