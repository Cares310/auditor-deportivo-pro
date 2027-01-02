/**
 * Sanitiza texto visible en UI eliminando cualquier secuencia LaTeX cruda o residual
 * ("$", "$$", "\", "\Delta", "\_", "\times") y preservando montos monetarios como "$3.50".
 */
export function sanitizeDisplayText(text?: string | null): string {
  if (!text) return '';
  let s = String(text);
  s = s.replace(/\$\$([^$]*)\$\$/g, '$1');
  s = s.replace(/\\Delta\s*P\\_/g, 'ΔP');
  s = s.replace(/\\Delta\s*/g, 'Δ');
  s = s.replace(/\\times/g, 'x');
  s = s.replace(/\\_/g, '_');
  // Eliminar delimitadores $...$ de expresiones no monetarias
  s = s.replace(/\$([^$]+)\$/g, '$1');
  s = s.replace(/\$(?!\d)/g, '');
  s = s.replace(/\\+/g, '');
  s = s.replace(/\s{2,}/g, ' ').trim();
  return s;
}
