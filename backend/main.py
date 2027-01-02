from __future__ import annotations

import datetime as dt
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from automation.browser_worker import browser_worker
from automation.cdp_browser import cdp_browser
from automation.connectors import fetch_agenda, run_serial_reaudit
from automation.sofascore_triunfobet import (
    fetch_settlement_stats_cdp,
    fetch_sofascore_calendar_cdp,
)
from pydantic import BaseModel

from database import (
    ack_change_badge,
    apply_radar_veto,
    freeze_user_pick,
    get_dashboard_analytics,
    get_exceptions,
    get_history_balance,
    get_match_detail,
    get_settings,
    init_db,
    list_available_dates,
    list_matches_by_date,
    resolve_match_entity,
    save_audit_pass,
    save_radar_signals,
    save_settings,
    seed_initial_data,
    settle_matches,
    update_match_odds,
)
from excel_exporter import export_date_excel
from pdf_exporter import build_pdf_filename, generate_match_audit_pdf
from live_data import LEAGUE_CATALOG, fetch_agenda_live, refresh_live_scores_for_date
from media_resolver import backfill_players_and_logos, fetch_proxied_image
from matcher import delete_alias, load_aliases, save_alias
from models import (
    AliasEntry,
    AliasResolveRequest,
    BatchAuditRequest,
    CalendarFetchRequest,
    MatchInput,
    SettlementRequest,
    UserPickSelection,
)
from news_radar import scan_match_radar
from paths import get_frontend_dist
from updater import APP_VERSION, apply_update, check_for_updates
from vision_parser import parse_screenshots


FRONTEND_DIST = get_frontend_dist()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield
    await browser_worker.close()


app = FastAPI(
    title="Auditor Deportivo Pro API",
    version=APP_VERSION,
    description="Motor determinista local de auditoría y análisis deportivo (100% SofaScore PRO).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "Auditor Deportivo Pro",
        "cold_start": True,
        "today": dt.date.today().isoformat(),
    }


@app.get("/api/dates")
def get_dates() -> Dict[str, Any]:
    return {"dates": list_available_dates(), "today": dt.date.today().isoformat()}


@app.get("/api/matches")
def get_matches(date: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    target_date = date or dt.date.today().isoformat()
    matches = list_matches_by_date(target_date)
    pending = sum(1 for m in matches if m["estado_auditoria"] == "PENDIENTE")
    cached = len(matches) - pending
    return {
        "date": target_date,
        "matches": matches,
        "summary": {
            "total": len(matches),
            "pendientes": pending,
            "en_cache": cached,
            "calidad_a": sum(1 for m in matches if m["semaforo_calidad"] == "CALIDAD A"),
            "calidad_b": sum(1 for m in matches if m["semaforo_calidad"] == "CALIDAD B"),
            "sin_pick": sum(1 for m in matches if m["semaforo_calidad"] == "SIN PICK"),
            "cambios": sum(1 for m in matches if m["cambio_detectado"]),
            "pendientes_cierre": sum(
                1
                for m in matches
                if m["estado_partido"] == "FINALIZADO"
                and m.get("pick_usuario")
                and m["estado_liquidacion"] == "PENDIENTE_CIERRE"
            ),
        },
        "empty_message": "Sin eventos para las ligas seleccionadas" if not matches else None,
    }


@app.get("/api/matches/{match_id}")
async def get_match(match_id: str) -> Dict[str, Any]:
    detail = get_match_detail(match_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    snap = (detail.get("report") or {}).get("input_snapshot") or {}
    ia = snap.get("sofascore_ia") or {}
    pl = ia.get("jugadores_clave_local") or []
    pa = ia.get("jugadores_clave_visita") or []
    need_bf = (
        not detail.get("logo_local")
        or not detail.get("logo_visita")
        or not pl
        or not pa
        or any(not p.get("foto") for p in pl)
        or any(not p.get("foto") for p in pa)
    )
    if need_bf:
        try:
            import httpx

            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                ll, lv, npl, npa = await backfill_players_and_logos(
                    client,
                    detail["equipo_local"],
                    detail["equipo_visita"],
                    detail.get("logo_local"),
                    detail.get("logo_visita"),
                    list(pl),
                    list(pa),
                )
            detail["logo_local"] = ll
            detail["logo_visita"] = lv
            ia["jugadores_clave_local"] = npl
            ia["jugadores_clave_visita"] = npa
        except Exception:
            pass
    return detail


@app.post("/api/matches/manual")
def create_manual_audit(payload: MatchInput) -> Dict[str, Any]:
    detail = save_audit_pass(payload, match_id=payload.match_id, pass_label=payload.pass_label)
    return detail


@app.post("/api/matches/parse-screenshots")
async def parse_screenshots_endpoint(files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Debes subir al menos una captura (máx. 3).")
    loaded = []
    for f in files[:3]:
        content = await f.read()
        loaded.append(
            {
                "filename": f.filename or "captura.png",
                "content_type": f.content_type or "image/png",
                "content": content,
            }
        )
    return await parse_screenshots(loaded)


@app.post("/api/matches/{match_id}/reaudit")
async def reaudit_match(match_id: str) -> Dict[str, Any]:
    existing = get_match_detail(match_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    if existing["estado_partido"] in ("EN VIVO", "FINALIZADO"):
        raise HTTPException(
            status_code=409,
            detail=f"El partido ya está {existing['estado_partido']}; re-auditoría pre-partido deshabilitada.",
        )
    updated = await run_serial_reaudit(match_id, reason_tag="Re-auditoría")
    if not updated:
        raise HTTPException(status_code=500, detail="No se pudo re-auditar el partido.")
    if isinstance(updated, dict) and updated.get("__auth_pause"):
        diag = updated.get("cdp_diagnostic") or {}
        raise HTTPException(
            status_code=401,
            detail=f"PAUSADO_AUTENTICACION: {diag.get('triunfobet_detail') or 'Inicia sesión en SofaScore PRO en la ventana aislada.'}",
        )
    if isinstance(updated, dict) and updated.get("__antibot"):
        diag = updated.get("cdp_diagnostic") or {}
        raise HTTPException(
            status_code=423,
            detail=f"PAUSADO_ANTIBOT: {diag.get('triunfobet_detail') or 'Reto detectado en la ventana aislada.'}",
        )
    return updated


@app.post("/api/matches/{match_id}/pick")
def select_user_pick(match_id: str, payload: UserPickSelection) -> Dict[str, Any]:
    ok, msg, detail = freeze_user_pick(
        match_id=match_id,
        pick_label=payload.pick_label,
        cuota_seleccionada=payload.cuota_seleccionada,
        bloque_origen=payload.bloque_origen,
        nota=payload.nota,
    )
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"message": msg, "match": detail}


@app.post("/api/matches/{match_id}/ack-change")
def acknowledge_change(match_id: str) -> Dict[str, Any]:
    detail = ack_change_badge(match_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    return detail


@app.post("/api/matches/{match_id}/resolve-match")
def resolve_match(match_id: str, payload: AliasResolveRequest) -> Dict[str, Any]:
    existing = get_match_detail(match_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    save_alias(payload.operator_name, payload.sofascore_name)
    detail = resolve_match_entity(
        match_id,
        status="MATCH_CONFIRMADO",
        detail=f"Enlazado manualmente ('{payload.operator_name}' ↔ '{payload.sofascore_name}') y guardado en aliases.json.",
    )
    return detail  # type: ignore[return-value]


class RadarVetoRequest(BaseModel):
    veto_tipo: str = "bajas"
    motivo: str = "Señal alta detectada por el Radar de Noticias (24–48h)."


@app.post("/api/matches/{match_id}/radar")
async def scan_radar_endpoint(match_id: str) -> Dict[str, Any]:
    existing = get_match_detail(match_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    signals = await scan_match_radar(existing["equipo_local"], existing["equipo_visita"])
    updated = save_radar_signals(match_id, signals)
    return updated  # type: ignore[return-value]


@app.post("/api/matches/{match_id}/apply-radar-veto")
def apply_radar_veto_endpoint(match_id: str, payload: RadarVetoRequest) -> Dict[str, Any]:
    ok, msg, detail = apply_radar_veto(
        match_id=match_id,
        veto_tipo=payload.veto_tipo,
        motivo=payload.motivo,
    )
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"message": msg, "match": detail}


@app.post("/api/actions/calendar")
async def calendar_action(payload: CalendarFetchRequest) -> Dict[str, Any]:
    settings = get_settings()
    active_leagues = payload.leagues or settings.get("active_leagues")
    mode = settings.get("data_source_mode", "espn_fast")
    cdp_alive = await cdp_browser.is_alive()
    if payload.use_browser or mode == "cdp_sofascore_triunfobet" or cdp_alive:
        res = await fetch_sofascore_calendar_cdp(payload.date, active_leagues)
        if res.get("status") == "CDP_FALLBACK":
            fallback = await fetch_agenda_live(payload.date, active_leagues)
            fallback["message"] = f"[CDP: {res.get('message')}] " + fallback["message"]
            res = fallback
    else:
        res = await fetch_agenda_live(payload.date, active_leagues)
    matches = list_matches_by_date(payload.date)
    return {**res, "matches_count": len(matches)}


@app.post("/api/actions/audit-all")
async def audit_all_action(payload: BatchAuditRequest) -> Dict[str, Any]:
    matches = sorted(
        list_matches_by_date(payload.date),
        key=lambda x: str(x.get("kickoff_iso") or ""),
    )
    targets = []
    skipped = 0
    for m in matches:
        if payload.match_ids and m["id"] not in payload.match_ids:
            continue
        if m["estado_partido"] in ("EN VIVO", "FINALIZADO"):
            skipped += 1
            continue
        if not payload.force_reaudit and m["estado_auditoria"] in ("LISTO", "LISTO_PARA_SELLAR", "SIN_CAMBIOS"):
            skipped += 1
            continue
        targets.append(m["id"])

    audited = []
    diagnostics: List[Dict[str, Any]] = []
    paused_antibot = False
    paused_auth = False
    for idx, mid in enumerate(targets):
        if cdp_browser.state == "PAUSADO_ANTIBOT":
            paused_antibot = True
            break
        if cdp_browser.state == "PAUSADO_AUTENTICACION":
            paused_auth = True
            break
        updated = await run_serial_reaudit(
            mid,
            reason_tag="Lote Serial",
            apply_jitter=(idx > 0),
            total_events=len(targets),
        )
        if isinstance(updated, dict) and updated.get("__auth_pause"):
            paused_auth = True
            diagnostics.append({"match_id": mid, **(updated.get("cdp_diagnostic") or {})})
            break
        if isinstance(updated, dict) and updated.get("__antibot"):
            paused_antibot = True
            diagnostics.append({"match_id": mid, **(updated.get("cdp_diagnostic") or {})})
            break
        if updated:
            audited.append(mid)
            if updated.get("cdp_diagnostic"):
                diagnostics.append({"match_id": mid, **updated["cdp_diagnostic"]})

    tb_ok = sum(1 for d in diagnostics if d.get("triunfobet_status") == "OK")
    ai_ok = sum(1 for d in diagnostics if d.get("sofascore_ai_found"))
    extra = ""
    if diagnostics:
        extra = f" | SofaScore PRO: {ai_ok} con IA Pro, {tb_ok} con cuotas válidas."
        if tb_ok == 0:
            first_msg = next((d.get("triunfobet_detail") for d in diagnostics if d.get("triunfobet_detail")), "")
            if first_msg:
                extra += f" Nota: {first_msg}"

    if paused_auth:
        return {
            "date": payload.date,
            "audited_count": len(audited),
            "skipped_count": skipped,
            "audited_ids": audited,
            "paused_antibot": False,
            "paused_auth": True,
            "diagnostics": diagnostics,
            "message": f"PAUSADO_AUTENTICACION tras {len(audited)} partido(s). Inicia sesión en SofaScore PRO en la ventana aislada y reanuda.{extra}",
        }

    if paused_antibot:
        return {
            "date": payload.date,
            "audited_count": len(audited),
            "skipped_count": skipped,
            "audited_ids": audited,
            "paused_antibot": True,
            "diagnostics": diagnostics,
            "message": f"PAUSADO_ANTIBOT tras {len(audited)} partido(s). Resuelve el reto en la ventana aislada y reanuda.{extra}",
        }

    return {
        "date": payload.date,
        "audited_count": len(audited),
        "skipped_count": skipped,
        "audited_ids": audited,
        "paused_antibot": False,
        "diagnostics": diagnostics,
        "message": f"Lote serial completado: {len(audited)} auditado(s), {skipped} omitido(s) en caché/en vivo.{extra}",
    }


@app.post("/api/actions/settle")
async def settle_action(
    payload: Optional[SettlementRequest] = None,
    date: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    target_date = date or dt.date.today().isoformat()
    settings = get_settings()
    use_cdp = (settings.get("data_source_mode") == "cdp_sofascore_triunfobet") or (
        await cdp_browser.is_alive()
    )
    if use_cdp:
        cdp_res = await fetch_settlement_stats_cdp(target_date)
        if not cdp_res.get("ok") and not cdp_res.get("antibot"):
            await refresh_live_scores_for_date(target_date)
    else:
        await refresh_live_scores_for_date(target_date)
    req = payload or SettlementRequest()
    return settle_matches(
        date=target_date,
        match_id=req.match_id,
        override_result=req.resultado_override,
        marcador_final=req.marcador_final,
        corners_finales=req.corners_finales,
        tarjetas_finales=req.tarjetas_finales,
    )


@app.get("/api/system/status")
def system_status() -> Dict[str, Any]:
    return cdp_browser.status()


@app.post("/api/system/resume")
def system_resume() -> Dict[str, Any]:
    return cdp_browser.resume()


@app.get("/api/export/excel")
def export_excel(date: Optional[str] = Query(default=None)) -> Response:
    target_date = date or dt.date.today().isoformat()
    xlsx_bytes = export_date_excel(target_date)
    filename = f"Auditor_Deportivo_{target_date}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/aliases")
def get_aliases() -> Dict[str, str]:
    return load_aliases()


@app.post("/api/aliases")
def add_alias(entry: AliasEntry) -> Dict[str, str]:
    return save_alias(entry.alias, entry.canonical)


@app.delete("/api/aliases/{alias_key}")
def remove_alias(alias_key: str) -> Dict[str, str]:
    return delete_alias(alias_key)


@app.get("/api/dashboard/analytics")
def dashboard_analytics(days: int = Query(default=30, ge=1, le=365)) -> Dict[str, Any]:
    return get_dashboard_analytics(days=days)


@app.get("/api/history/balance")
def history_balance(date: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    target = date or dt.date.today().isoformat()
    return get_history_balance(target)


@app.get("/api/matches/{match_id}/export-pdf")
def export_match_pdf(match_id: str) -> Response:
    detail = get_match_detail(match_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    pdf_bytes = generate_match_audit_pdf(detail)
    filename = build_pdf_filename(match_id, str(detail.get("match_date") or ""))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/exceptions")
def exceptions_list() -> Dict[str, Any]:
    return get_exceptions()


@app.get("/api/settings")
def read_settings() -> Dict[str, Any]:
    return get_settings()


@app.put("/api/settings")
def update_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    return save_settings(payload)


@app.get("/api/system/sessions")
async def system_sessions() -> Dict[str, Any]:
    return await cdp_browser.check_sessions(triunfobet_url="https://www.sofascore.com/")


@app.post("/api/system/open-browser")
async def open_browser_manual() -> Dict[str, Any]:
    res = await cdp_browser.open_visible_session(["https://www.sofascore.com/"])
    if res.get("ok"):
        save_settings({"data_source_mode": "cdp_sofascore_triunfobet"})
        res["data_source_mode"] = "cdp_sofascore_triunfobet"
        res["message"] = (
            "Ventana aislada abierta en SofaScore PRO y modo 100% SofaScore PRO activado. "
            "Cuando termines de iniciar sesión, pulsa 'Calendario / Agenda'."
        )
    return res


@app.get("/api/media/proxy")
async def media_proxy(url: str = Query(...)) -> Response:
    content, ctype = await fetch_proxied_image(url)
    if not content:
        raise HTTPException(status_code=404, detail="Imagen no disponible o dominio no permitido.")
    return Response(
        content=content,
        media_type=ctype,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/leagues")
def get_leagues_catalog() -> Dict[str, Any]:
    return {"leagues": LEAGUE_CATALOG}


@app.post("/api/matches/{match_id}/odds")
def update_odds_endpoint(match_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    ok, msg, detail = update_match_odds(match_id, payload)
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"message": msg, "match": detail}


@app.get("/api/updater/check")
async def updater_check() -> Dict[str, Any]:
    repo_url = str(get_settings().get("update_repo_url") or "")
    return await check_for_updates(repo_url=repo_url)


@app.post("/api/updater/apply")
async def updater_apply(payload: Dict[str, Any]) -> Dict[str, Any]:
    url = str(payload.get("download_url") or "").strip()
    return await apply_update(url)


@app.post("/api/actions/seed-demo")
def seed_demo_endpoint() -> Dict[str, Any]:
    seed_initial_data()
    return {"ok": True, "message": "Datos de ejemplo cargados (si la base estaba vacía)."}


# Serve built frontend in desktop/production mode
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Endpoint no encontrado.")
        target = FRONTEND_DIST / full_path
        if target.exists() and target.is_file():
            return FileResponse(str(target))
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        raise HTTPException(status_code=404, detail="Frontend no compilado aún.")
