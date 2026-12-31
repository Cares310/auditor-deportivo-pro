import React, { useState } from 'react';
import { Upload, X } from 'lucide-react';
import { api } from '../api';

interface ManualIngestModalProps {
  open: boolean;
  defaultDate: string;
  onClose: () => void;
  onCreated: (matchId: string) => void;
}

const DEFAULT_FORM = (date: string) => ({
  partido: 'Real Madrid vs. Barcelona',
  liga: 'LaLiga',
  league_tag: 'ESP-L1',
  fecha_hora: `${date}T15:00:00`,
  fuente: 'Triunfobet',
  prob1: '0.46',
  probX: '0.26',
  prob2: '0.28',
  bttsPick: 'Sí',
  bttsConf: '0.62',
  gfL: '2.1',
  gcL: '0.9',
  gfV: '2.0',
  gcV: '1.1',
  gfLCasa: '2.3',
  gcLCasa: '0.8',
  gfVFuera: '1.8',
  gcVFuera: '1.2',
  c1: '2.05',
  cX: '3.60',
  c2: '3.40',
  bttsSi: '1.62',
  bttsNo: '2.20',
  estadoAlineacion: 'POSIBLES',
});

export const ManualIngestModal: React.FC<ManualIngestModalProps> = ({
  open,
  defaultDate,
  onClose,
  onCreated,
}) => {
  const [tab, setTab] = useState<'form' | 'screenshots' | 'json'>('form');
  const [form, setForm] = useState(DEFAULT_FORM(defaultDate));
  const [jsonText, setJsonText] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (!open) return null;

  const submitForm = async () => {
    setError(null);
    setSubmitting(true);
    try {
      const payload = {
        partido: form.partido,
        liga: form.liga,
        league_tag: form.league_tag,
        fecha_hora: form.fecha_hora,
        sofascore_ia: {
          prob_1x2: {
            '1': Number(form.prob1),
            X: Number(form.probX),
            '2': Number(form.prob2),
          },
          btts_ia: { pick: form.bttsPick, confianza: Number(form.bttsConf) },
          goles_prob: { under_1_5: 0.2, under_2_5: 0.45, over_2_5: 0.55 },
        },
        stats: {
          global_stats: {
            gf_local: Number(form.gfL),
            gc_local: Number(form.gcL),
            gf_visita: Number(form.gfV),
            gc_visita: Number(form.gcV),
          },
          split_sede: {
            gf_local_casa: Number(form.gfLCasa),
            gc_local_casa: Number(form.gcLCasa),
            gf_visita_fuera: Number(form.gfVFuera),
            gc_visita_fuera: Number(form.gcVFuera),
          },
        },
        triunfobet: {
          fuente: form.fuente,
          '1x2': {
            '1': Number(form.c1),
            X: Number(form.cX),
            '2': Number(form.c2),
          },
          btts: { Si: Number(form.bttsSi), No: Number(form.bttsNo) },
        },
        alineaciones: { estado: form.estadoAlineacion },
      };
      const created = await api.createManualAudit(payload);
      onCreated(created.id);
      onClose();
    } catch (e: any) {
      setError(e.message || 'Error al crear la auditoría.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleParseScreenshots = async () => {
    if (!files.length) return;
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.parseScreenshots(files);
      setStatusMsg(res.message);
      setJsonText(JSON.stringify(res.extracted_json, null, 2));
      setTab('json');
    } catch (e: any) {
      setError(e.message || 'Error al procesar capturas.');
    } finally {
      setSubmitting(false);
    }
  };

  const submitJson = async () => {
    setError(null);
    setSubmitting(true);
    try {
      const parsed = JSON.parse(jsonText);
      const created = await api.createManualAudit(parsed);
      onCreated(created.id);
      onClose();
    } catch (e: any) {
      setError(e.message || 'JSON inválido o error de servidor.');
    } finally {
      setSubmitting(false);
    }
  };

  const field = (label: string, key: keyof typeof form) => (
    <label className="block">
      <span className="text-[10px] font-semibold text-slate-400 uppercase">{label}</span>
      <input
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        className="mt-1 w-full px-2.5 py-1.5 rounded-lg bg-[#0F141F] border border-[#2A354D] text-xs text-white focus:outline-none focus:border-[#2997FF] tabular-nums"
      />
    </label>
  );

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-[#243240] bg-[#16202A] shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#243240] bg-[#141D26]">
          <div>
            <h3 className="text-sm font-bold text-white">Nueva Auditoría (Capturas / Manual / JSON)</h3>
            <p className="text-[11px] text-slate-400">
              Ingesta híbrida PDF 1: 3 capturas (2 SofaScore Pro + 1 TriunfoBet) o entrada estructurada.
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-[#1B2232] text-slate-400 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-5 pt-3 flex gap-2 border-b border-[#242D42]">
          {[
            { id: 'form', label: 'Formulario rápido' },
            { id: 'screenshots', label: '3 Capturas (OCR/VLM)' },
            { id: 'json', label: 'JSON directo' },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id as any)}
              className={`px-3 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer ${
                tab === t.id
                  ? 'border-[#2DD4BF] text-[#2DD4BF]'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="p-5 max-h-[68vh] overflow-y-auto space-y-4">
          {error && (
            <div className="p-2.5 rounded-lg bg-rose-500/15 border border-rose-500/40 text-xs text-rose-200">
              {error}
            </div>
          )}
          {statusMsg && (
            <div className="p-2.5 rounded-lg bg-sky-500/15 border border-sky-500/40 text-xs text-sky-200">
              {statusMsg}
            </div>
          )}

          {tab === 'form' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="col-span-2">{field('Partido (Local vs. Visitante)', 'partido')}</div>
                {field('Liga', 'liga')}
                {field('Tag Liga', 'league_tag')}
                <div className="col-span-2">{field('Fecha y Hora ISO', 'fecha_hora')}</div>
                {field('Fuente Cuotas', 'fuente')}
                {field('Alineación', 'estadoAlineacion')}
              </div>

              <div className="pt-2 border-t border-[#242D42]">
                <div className="text-[11px] font-bold text-sky-300 mb-2">Probabilidades SofaScore IA</div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                  {field('Prob. 1', 'prob1')}
                  {field('Prob. X', 'probX')}
                  {field('Prob. 2', 'prob2')}
                  {field('BTTS Pick', 'bttsPick')}
                  {field('BTTS Conf.', 'bttsConf')}
                </div>
              </div>

              <div className="pt-2 border-t border-[#242D42]">
                <div className="text-[11px] font-bold text-emerald-300 mb-2">Cuotas Reales TriunfoBet</div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                  {field('Cuota 1', 'c1')}
                  {field('Cuota X', 'cX')}
                  {field('Cuota 2', 'c2')}
                  {field('BTTS Sí', 'bttsSi')}
                  {field('BTTS No', 'bttsNo')}
                </div>
              </div>

              <div className="pt-2 border-t border-[#242D42]">
                <div className="text-[11px] font-bold text-slate-300 mb-2">Medias Goles (Global y Sede)</div>
                <div className="grid grid-cols-4 gap-2.5">
                  {field('GF Local', 'gfL')}
                  {field('GC Local', 'gcL')}
                  {field('GF Visita', 'gfV')}
                  {field('GC Visita', 'gcV')}
                  {field('GF Local Casa', 'gfLCasa')}
                  {field('GC Local Casa', 'gcLCasa')}
                  {field('GF Visita Fuera', 'gfVFuera')}
                  {field('GC Visita Fuera', 'gcVFuera')}
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button onClick={onClose} className="px-4 py-2 rounded-lg bg-[#1B2232] text-xs font-semibold text-slate-300 cursor-pointer">
                  Cancelar
                </button>
                <button
                  disabled={submitting}
                  onClick={submitForm}
                  className="px-4 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer disabled:opacity-50 transition-colors"
                >
                  {submitting ? 'Calculando...' : 'Ejecutar Auditoría (8 Bloques)'}
                </button>
              </div>
            </div>
          )}

          {tab === 'screenshots' && (
            <div className="space-y-4">
              <label className="flex flex-col items-center justify-center border-2 border-dashed border-[#2E3A54] hover:border-[#2997FF] rounded-xl p-8 cursor-pointer transition-colors bg-[#0F141F]">
                <Upload className="w-8 h-8 text-[#2997FF] mb-2" />
                <span className="text-xs font-semibold text-slate-200">
                  Arrastra o selecciona hasta 3 capturas (PNG/JPG)
                </span>
                <span className="text-[11px] text-slate-500 mt-1">
                  2 de Análisis IA SofaScore Pro + 1 de cuotas reales TriunfoBet
                </span>
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  className="hidden"
                  onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 3))}
                />
              </label>

              {files.length > 0 && (
                <div className="space-y-1 text-xs text-slate-300">
                  {files.map((f, i) => (
                    <div key={i} className="px-3 py-1.5 rounded-lg bg-[#0F141F] border border-[#242D42]">
                      {i + 1}. {f.name} ({Math.round(f.size / 1024)} KB)
                    </div>
                  ))}
                </div>
              )}

              <div className="flex justify-end gap-2">
                <button
                  disabled={!files.length || submitting}
                  onClick={handleParseScreenshots}
                  className="px-4 py-2 rounded-lg bg-[#2997FF] hover:bg-[#1E88E5] text-xs font-bold text-white cursor-pointer disabled:opacity-40"
                >
                  {submitting ? 'Analizando capturas...' : 'Extraer datos a JSON'}
                </button>
              </div>
            </div>
          )}

          {tab === 'json' && (
            <div className="space-y-3">
              <textarea
                rows={14}
                value={jsonText}
                onChange={(e) => setJsonText(e.target.value)}
                placeholder='Pega aquí un objeto MatchInput JSON...'
                className="w-full rounded-xl bg-[#0F141F] border border-[#2A354D] p-3 text-xs font-mono text-slate-200 focus:outline-none focus:border-[#2997FF]"
              />
              <div className="flex justify-end gap-2">
                <button
                  disabled={!jsonText.trim() || submitting}
                  onClick={submitJson}
                  className="px-4 py-2 rounded-lg bg-[#2997FF] hover:bg-[#1E88E5] text-xs font-bold text-white cursor-pointer disabled:opacity-40"
                >
                  {submitting ? 'Auditando...' : 'Auditar JSON'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
