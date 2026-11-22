"""Transporte hacia Make: compactación del lote, envío del webhook y restauración desde Google Sheets.

Por qué se compacta: los toques son muchos (asistencia, marcas de indicadores…) y cada fila enviada a Make
consume operaciones. Antes de enviar, los eventos «de estado» de un mismo turno / evaluación se agrupan en
una sola fila; al restaurar se vuelven a expandir.
"""
from __future__ import annotations

import hashlib
import io
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from .config import AJUSTES, ahora
from .eventos import COLUMNAS, Evento, EventStore

COMPACTOS = {"asistencia_turno", "sin_novedad_turno", "evaluacion_marcas", "conductual_turno", "amo_turno", "rpd_turno"}
INMEDIATOS = {"evaluacion_final", "incidente"}
MAX_CHARS_CELDA = 40_000   # Google Sheets rechaza celdas de más de 50 000 caracteres; dejamos margen
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="eaet-envio")
_lock = threading.Lock()
_ultimo_auto = {"t": 0.0}
_extra_fn = {"fn": None}   # lo fija la app: arma fila y alerta de un evento inmediato


# ── compactar / expandir ─────────────────────────────────────────────────────────────────
def _item(r) -> dict:
    return {"event_id": r.event_id, "ts": r.ts, "tipo": r.tipo, "clave": r.clave, "fecha": r.fecha, "grupo": r.grupo,
            "turno": None if pd.isna(r.turno) else int(r.turno), "estudiante_id": r.estudiante_id, "modulo": r.modulo,
            "instructor": r.instructor, "payload": r.p}


def _fila_compacta(tipo: str, items: list[dict], fecha=None, grupo=None, turno=None, modulo=None, est=None) -> Evento:
    ids = sorted(i["event_id"] for i in items)
    eid = hashlib.sha1("|".join(ids).encode()).hexdigest()[:24]
    return Evento(tipo=tipo, payload={"items": items}, fecha=fecha, grupo=grupo, turno=turno, modulo=modulo,
                  estudiante_id=est, instructor=items[-1].get("instructor"), event_id=eid,
                  ts=max(i["ts"] for i in items))


def _trocear(items: list[dict], max_chars: int = MAX_CHARS_CELDA) -> list[list[dict]]:
    """Reparte los items en trozos cuyo JSON no supere el límite de una celda de Google Sheets."""
    trozos: list[list[dict]] = []
    actual: list[dict] = []
    largo = 0
    for it in items:
        n = len(json.dumps(it, ensure_ascii=False, separators=(",", ":"))) + 1
        if actual and largo + n > max_chars:
            trozos.append(actual)
            actual, largo = [], 0
        actual.append(it)
        largo += n
    if actual:
        trozos.append(actual)
    return trozos


def compactar(df: pd.DataFrame) -> tuple[list[Evento], list[str]]:
    """df = eventos sin enviar (sin filtrar por anulaciones: se envían todos para conservar el historial).
    Devuelve (filas a enviar, ids de eventos incluidos)."""
    filas: list[Evento] = []
    ids = list(df["event_id"])
    resto = []
    grupos: dict[tuple, list[dict]] = {}
    for r in df.itertuples(index=False):
        clave = r.clave or ""
        if r.tipo == "asistencia":
            grupos.setdefault(("asistencia_turno", r.fecha, r.grupo), []).append(_item(r))
        elif r.tipo == "sin_novedad":
            grupos.setdefault(("sin_novedad_turno", r.fecha, r.grupo), []).append(_item(r))
        elif r.tipo == "conductual":
            grupos.setdefault(("conductual_turno", r.fecha, r.grupo), []).append(_item(r))
        elif r.tipo == "amo":
            grupos.setdefault(("amo_turno", r.fecha, r.grupo), []).append(_item(r))
        elif r.tipo in ("focos", "retro", "reflexion", "ficha_reco"):
            grupos.setdefault(("rpd_turno", r.fecha, r.grupo), []).append(_item(r))
        elif r.tipo in ("marca", "eval_comentarios"):
            eid = r.p.get("eval_id", clave)
            grupos.setdefault(("evaluacion_marcas", eid, r.estudiante_id), []).append(_item(r))
        else:
            resto.append(r)
    for (tipo, a, b), items in grupos.items():
        # se conserva solo la última versión de cada clave (el historial completo queda en el equipo)
        ult: dict[str, dict] = {}
        for it in sorted(items, key=lambda x: x["ts"]):
            ult[it["clave"] or it["event_id"]] = it
        items = list(ult.values())
        for trozo in _trocear(items):
            if tipo == "evaluacion_marcas":
                it0 = trozo[0]
                filas.append(_fila_compacta(tipo, trozo, fecha=it0["fecha"], grupo=it0["grupo"], turno=it0["turno"],
                                            modulo=it0["modulo"], est=it0["estudiante_id"]))
            else:
                filas.append(_fila_compacta(tipo, trozo, fecha=a, grupo=b))
    for r in resto:
        filas.append(Evento.de_fila({**{k: getattr(r, k) for k in COLUMNAS if k != "payload"}, "payload": r.p}))
    return sorted(filas, key=lambda e: e.ts), ids


def expandir(ev: Evento) -> list[Evento]:
    """Inverso de compactar: una fila compacta → eventos granulares (ids deterministas)."""
    if ev.tipo not in COMPACTOS:
        return [ev]
    out = []
    for it in ev.payload.get("items", []):
        out.append(Evento(tipo=it["tipo"], payload=it["payload"], clave=it.get("clave"), fecha=it.get("fecha"),
                          grupo=it.get("grupo"), turno=it.get("turno"), estudiante_id=it.get("estudiante_id"),
                          modulo=it.get("modulo"), instructor=it.get("instructor"), event_id=it["event_id"],
                          ts=it["ts"]))
    return out


def restaurar_desde_csv(store: EventStore, contenido: str | bytes) -> dict:
    """Carga un CSV con las columnas de la pestaña `eventos` (descargado o publicado desde Google Sheets)."""
    if isinstance(contenido, bytes):
        contenido = contenido.decode("utf-8-sig")
    df = pd.read_csv(io.StringIO(contenido), dtype=str, keep_default_na=False)
    falt = {"event_id", "ts", "tipo"} - set(df.columns)
    if falt:
        raise ValueError(f"El CSV no tiene las columnas {sorted(falt)}")
    evs: list[Evento] = []
    for f in df.to_dict("records"):
        if not f.get("event_id"):
            continue
        evs.extend(expandir(Evento.de_fila(f)))
    # un «reinicio» (paso de prueba a real) invalida todo lo anterior salvo las cuentas
    corte = max((e.ts for e in evs if e.tipo == "reinicio"), default=None)
    if corte:
        evs = [e for e in evs if e.tipo in ("usuario", "reinicio") or e.ts > corte]
    n = store.agregar_muchos(evs, enviado=True, origen="restaurado")
    return {"filas": len(df), "eventos_nuevos": n}


def restaurar_desde_url(store: EventStore, url: str, timeout: int = 20) -> dict:
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return restaurar_desde_csv(store, r.content)


# ── webhook ───────────────────────────────────────────────────────────────────────────
EVENTOS_COLS = [c if c != "payload" else "payload_json" for c in COLUMNAS]


def _matriz(filas: list[dict], cols: list[str]) -> str:
    """Lista de dicts → texto JSON de una matriz (lista de listas) en el orden de `cols`, lista para la API de Sheets."""
    return json.dumps([["" if f.get(c) is None else f.get(c) for c in cols] for f in filas],
                      ensure_ascii=False, separators=(",", ":"))


def para_sheets(payload: dict) -> dict:
    """Formato de cable hacia Make: agrega matrices JSON (`v_eventos`, `v_evaluaciones`, `v_incidentes`, `v_hoja_vida`)
    que Make pasa tal cual a la API de Google Sheets (`values:append`) con UNA sola llamada por pestaña, y quita los
    arreglos `lote` / `hoja_vida` / `evento` / `fila` (serían duplicados y encarecen el envío). Las matrices vacías
    no se incluyen."""
    p = dict(payload)
    lote = p.pop("lote", None)
    evento = p.pop("evento", None)
    if lote is None and evento:
        lote = [evento]
    if lote:
        p["v_eventos"] = _matriz(lote, EVENTOS_COLS)
    hv = p.pop("hoja_vida", None)
    if hv:
        p["v_hoja_vida"] = _matriz(hv, list(hv[0].keys()))
    fila = p.pop("fila", None)
    if fila and p.get("tipo") == "evaluacion_final":
        p["v_evaluaciones"] = _matriz([fila], list(fila.keys()))
    if fila and p.get("tipo") == "incidente":
        p["v_incidentes"] = _matriz([fila], list(fila.keys()))
    return p


def publicar(payload: dict, timeout: float = 12.0) -> tuple[bool, str]:
    """POST JSON al webhook de Make. Devuelve (ok, detalle). Sin URL configurada = modo local (no falla)."""
    url = AJUSTES.webhook_url
    if not url:
        return False, "sin WEBHOOK_URL (modo local)"
    cuerpo = {"clave": AJUSTES.webhook_clave, "enviado_en": ahora().isoformat(timespec="seconds"), **para_sheets(payload)}
    try:
        r = requests.post(url, json=cuerpo, timeout=timeout)
        ok = 200 <= r.status_code < 300
        return ok, f"HTTP {r.status_code}"
    except requests.RequestException as e:
        return False, f"{type(e).__name__}: {e}"[:200]


def enviar_inmediato(store: EventStore, ev: Evento, extra: dict | None = None, asincrono: bool = True) -> None:
    """Evaluación final / incidente: se envían al instante (respaldo fuera del equipo)."""
    def tarea():
        ok, _ = publicar({"tipo": ev.tipo, "evento": ev.a_fila(), **(extra or {})})
        if ok:
            store.marcar_enviados([ev.event_id])
    if asincrono:
        _pool.submit(tarea)
    else:
        tarea()


def fijar_constructor_extra(fn) -> None:
    """Registra la función (evento → campos extra) usada para reenviar evaluaciones e incidentes pendientes."""
    _extra_fn["fn"] = fn


def reenviar_pendientes_inmediatos(store: EventStore) -> int:
    """Reintenta los eventos inmediatos que no alcanzaron a salir (sin red), con el mismo formato del envío original."""
    df = store.sin_enviar()
    df = df[df["tipo"].isin(INMEDIATOS)]
    n = 0
    for r in df.itertuples(index=False):
        ev = Evento.de_fila({**{k: getattr(r, k) for k in COLUMNAS if k != "payload"}, "payload": r.p})
        extra = _extra_fn["fn"](ev) if _extra_fn["fn"] else {}
        ok, _ = publicar({"tipo": ev.tipo, "evento": ev.a_fila(), **extra})
        if ok:
            store.marcar_enviados([ev.event_id])
            n += 1
    return n


def enviar_lote(store: EventStore, *, tipo: str, extra: dict, max_filas: int = 800) -> tuple[bool, str, int]:
    """Cierre de turno o respaldo: compacta lo pendiente y lo envía (normalmente en UNA llamada).
    Si hay más de `max_filas`, el resto va en llamadas adicionales de tipo «respaldo»; los eventos se marcan
    como enviados solo cuando TODAS las llamadas fueron aceptadas."""
    with _lock:
        if AJUSTES.webhook_url:
            reenviar_pendientes_inmediatos(store)        # evaluaciones/incidentes viajan por su propia ruta (fila + alerta)
        pend = store.sin_enviar()
        pend = pend[~pend["tipo"].isin(INMEDIATOS)]
        filas, ids = compactar(pend)
        lote = [f.a_fila() for f in filas]
        trozos = [lote[i:i + max_filas] for i in range(0, len(lote), max_filas)] or [[]]
        for k, tr in enumerate(trozos):
            if k == 0:
                ok, det = publicar({"tipo": tipo, "lote": tr, **extra})
            else:
                ok, det = publicar({"tipo": "respaldo", "lote": tr, "instructor": extra.get("instructor", "")})
            if not ok:
                return False, det, len(lote)
        store.marcar_enviados(ids)
        return True, det, len(lote)


def reenviar_todo(store: EventStore, instructor: str) -> tuple[bool, str, int]:
    """Recuperación ante una falla en Make: marca todo como pendiente y reenvía el historial completo.
    Puede duplicar filas en Google Sheets (la restauración ignora los repetidos por event_id)."""
    with _lock:
        store.marcar_todos_sin_enviar()
    return enviar_lote(store, tipo="respaldo", extra={"instructor": instructor, "recuperacion": "SI"})


def respaldo_automatico(store: EventStore, minutos: int, instructor: str, asincrono: bool = True) -> bool:
    """Red de seguridad contra reinicios de la app: si pasaron `minutos` desde el último respaldo y hay eventos
    pendientes, los envía en segundo plano (el cierre de turno enviará solo lo que falte). Devuelve True si lanzó uno."""
    if minutos <= 0 or not AJUSTES.webhook_url:
        return False
    ahora_t = time.monotonic()
    if _ultimo_auto["t"] and ahora_t - _ultimo_auto["t"] < minutos * 60:
        return False
    _ultimo_auto["t"] = ahora_t
    if store.contar()["sin_enviar"] == 0:
        return False
    tarea = lambda: enviar_lote(store, tipo="respaldo", extra={"instructor": instructor, "automatico": "SI"})  # noqa: E731
    if asincrono:
        _pool.submit(tarea)
    else:
        tarea()
    return True
