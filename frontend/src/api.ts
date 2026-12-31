import {
  AppSettings,
  DashboardAnalytics,
  DaySummaryResponse,
  ExceptionsResponse,
  HistoryBalanceResponse,
  LeagueCatalogItem,
  MatchDetail,
  OddsUpdatePayload,
  SessionCheckResponse,
  SystemStatus,
  UpdateInfo,
} from './types';

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: init?.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    let errMsg = `Error HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) errMsg = data.detail;
    } catch {
      // ignore
    }
    throw new Error(errMsg);
  }
  return res.json();
}

export const api = {
  getDates: () => request<{ dates: string[]; today: string }>('/dates'),
  getMatches: (date: string) => request<DaySummaryResponse>(`/matches?date=${encodeURIComponent(date)}`),
  getMatchDetail: (id: string) => request<MatchDetail>(`/matches/${encodeURIComponent(id)}`),
  createManualAudit: (payload: unknown) =>
    request<MatchDetail>('/matches/manual', { method: 'POST', body: JSON.stringify(payload) }),
  parseScreenshots: (files: File[]) => {
    const fd = new FormData();
    files.slice(0, 3).forEach((f) => fd.append('files', f));
    return request<{ mode: string; message: string; extracted_json: any; files_received: string[] }>(
      '/matches/parse-screenshots',
      { method: 'POST', body: fd }
    );
  },
  reauditMatch: (id: string) => request<MatchDetail>(`/matches/${encodeURIComponent(id)}/reaudit`, { method: 'POST' }),
  freezePick: (id: string, payload: { pick_label: string; cuota_seleccionada: number | null; bloque_origen: string; nota?: string }) =>
    request<{ message: string; match: MatchDetail }>(`/matches/${encodeURIComponent(id)}/pick`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  ackChange: (id: string) => request<MatchDetail>(`/matches/${encodeURIComponent(id)}/ack-change`, { method: 'POST' }),
  resolveMatch: (id: string, payload: { sofascore_name: string; operator_name: string; league_tag?: string }) =>
    request<MatchDetail>(`/matches/${encodeURIComponent(id)}/resolve-match`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  scanRadar: (id: string) =>
    request<MatchDetail>(`/matches/${encodeURIComponent(id)}/radar`, { method: 'POST' }),
  applyRadarVeto: (id: string, payload: { veto_tipo: string; motivo: string }) =>
    request<{ message: string; match: MatchDetail }>(`/matches/${encodeURIComponent(id)}/apply-radar-veto`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  fetchCalendar: (date: string, use_browser = false) =>
    request<{ status: string; message: string; matches_count: number }>('/actions/calendar', {
      method: 'POST',
      body: JSON.stringify({ date, use_browser }),
    }),
  auditAll: (date: string, force_reaudit: boolean) =>
    request<{ audited_count: number; skipped_count: number; message: string }>('/actions/audit-all', {
      method: 'POST',
      body: JSON.stringify({ date, force_reaudit }),
    }),
  settle: (date: string) =>
    request<{ settled_count: number; items: any[] }>(`/actions/settle?date=${encodeURIComponent(date)}`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),
  getSystemStatus: () => request<SystemStatus>('/system/status'),
  checkSessions: () => request<SessionCheckResponse>('/system/sessions'),
  resumeSystem: () => request<SystemStatus>('/system/resume', { method: 'POST' }),
  getAliases: () => request<Record<string, string>>('/aliases'),
  addAlias: (canonical: string, alias: string) =>
    request<Record<string, string>>('/aliases', {
      method: 'POST',
      body: JSON.stringify({ canonical, alias }),
    }),
  deleteAlias: (aliasKey: string) =>
    request<Record<string, string>>(`/aliases/${encodeURIComponent(aliasKey)}`, {
      method: 'DELETE',
    }),
  getAnalytics: (days = 30) =>
    request<DashboardAnalytics>(`/dashboard/analytics?days=${days}`),
  getHistoryBalance: (date: string) =>
    request<HistoryBalanceResponse>(`/history/balance?date=${encodeURIComponent(date)}`),
  getExceptions: () => request<ExceptionsResponse>('/exceptions'),
  getSettings: () => request<AppSettings>('/settings'),
  saveSettings: (payload: AppSettings) =>
    request<AppSettings>('/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  openBrowser: () =>
    request<{ ok: boolean; message: string; data_source_mode?: string }>('/system/open-browser', { method: 'POST' }),
  getLeagues: () => request<{ leagues: LeagueCatalogItem[] }>('/leagues'),
  updateMatchOdds: (id: string, payload: OddsUpdatePayload) =>
    request<{ message: string; match: MatchDetail }>(`/matches/${encodeURIComponent(id)}/odds`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  checkUpdate: () => request<UpdateInfo>('/updater/check'),
  applyUpdate: (download_url: string) =>
    request<{ ok: boolean; restarting?: boolean; message: string; path?: string }>('/updater/apply', {
      method: 'POST',
      body: JSON.stringify({ download_url }),
    }),
  excelDownloadUrl: (date: string) => `${API_BASE}/export/excel?date=${encodeURIComponent(date)}`,
};
