# Auditor Deportivo Pro (SofaScore IA + TriunfoBet)

Aplicación de escritorio para Windows diseñada como copiloto de auditoría deportiva determinista. **El sistema calcula, audita y califica; el usuario decide y sellas.** En ningún caso realiza apuestas ni interactúa con cuentas transaccionales.

---

## Descarga rápida (Windows — Portable, sin instalar nada)

1. Ve a la sección [**Releases**](https://github.com/Cares310/auditor-deportivo-pro/releases/latest) de este repositorio.
2. Descarga **`AuditorDeportivoPro.exe`**.
3. Haz doble clic — **no requiere Python, Node.js ni librerías externas**. Crea automáticamente su carpeta `datos_auditor/` junto al ejecutable (base SQLite local y `aliases.json`) y abre la interfaz en modo ventana de escritorio (Edge/Chrome).

---

## Características principales

- **Motor Matemático Determinista (`backend/math_engine.py`):**
  - Overround y probabilidades sin margen (**No-Vig**) con umbrales exactos por mercado (`1X2`, `BTTS/Goles`, `Córners/Tarjetas`).
  - **Valor Esperado (EV)** frente a proyecciones SofaScore IA.
  - **Doble Capa Poisson Bivariado** (matriz exacta `0..8 × 0..8` y mapa de calor `6×6` en UI: Capa 1 Global y Capa 2 Splits Sede).
  - Filtro **H2H < 5 años**, validación aritmética de suma IA, regla de veto **Bet Builder** y etiquetado `CALIDAD A / B / SIN PICK / REVISAR`.
  - **Reporte Unificado de 8 Bloques** (B1 Legibilidad → B6 Veredicto consolidado → B7 Escalera/Prueba 7 días → B8 Superlibre).
- **Radar de Noticias / Señales (24–48h) (`backend/news_radar.py`):**
  - Consulta feeds RSS públicos (español/inglés) para ambos equipos buscando bajas de última hora, rotaciones, crisis de vestuario o clima extremo.
  - Clasifica en `SEÑAL ALTA / SEÑAL MEDIA / RUIDO` y actúa **exclusivamente como filtro de veto en Bloque 2** (no altera Poisson ni No-Vig).
- **Emparejamiento en 4 etapas (`backend/matcher.py`):** Normalización sintáctica + `aliases.json` persistente + similitud Levenshtein `≥88%` + cola manual `REVISAR_MATCH`.
- **UX de Dos Niveles (Tema oscuro petróleo/esmeralda):**
  - **Panel Principal:** Barra lateral, buscador, 5 tarjetas KPI (con anillo SVG de calidad), barras de desglose, alertas, cronograma, gráfico Donut de semáforo y Tabla Maestra.
  - **Ficha Individual:** Cabecera estilo SofaScore, los 8 Bloques Unificados, mapa Poisson Global/Sede, Radar 24–48h, congelación de pick y panel horizontal de **Diff por Pasadas**.
- **Liquidación y Exportación Excel (`openpyxl`):** Estados `VERDE / ROJO / NULO / PENDIENTE_CIERRE` y descarga `.xlsx` multi-hoja (`Bloque 7 - Escalera`, `Bloque 8 - Superlibre`, `Resumen Jornada`).

---

## Ejecutar desde el código fuente

Haz doble clic en **`Instalar_y_Abrir.bat`** — creará `backend\.venv`, instalará las dependencias faltantes automáticamente y lanzará la aplicación.

## Configuración opcional

- **OCR/VLM sobre 3 capturas:** Define la variable de entorno `GEMINI_API_KEY` antes de abrir la app para extracción automática desde 2 capturas SofaScore + 1 captura TriunfoBet. Sin clave, carga una plantilla JSON editable.
- **Playwright (Chromium aislado):** Disponible desde código fuente ejecutando `backend\.venv\Scripts\playwright.exe install chromium`.

## Pruebas automáticas

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v tests/test_engine.py
```

---
Desarrollado por **MaxiV Studio**.
