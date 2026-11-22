"""Acciones de dominio: cada toque del instructor se traduce en un evento y se persiste al instante."""
from __future__ import annotations

from datetime import date

from . import transporte
from .config import AJUSTES, ahora
from .eventos import Evento, EventStore


class Contexto:
    """Une las piezas compartidas. En Streamlit se crea una vez (cache_resource)."""

    def __init__(self, plan, ins, store: EventStore):
        self.plan, self.ins, self.store = plan, ins, store


def _base(fecha: date | str, grupo: str, n: int | None, est: str | None, modulo: str | None, instructor: str) -> dict:
    return dict(fecha=str(fecha), grupo=str(grupo), turno=n, estudiante_id=est, modulo=modulo, instructor=instructor)


def registrar_asistencia(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, estado: str | None, instructor: str) -> None:
    ev = Evento("asistencia", {"estado": estado, "hora": ahora().strftime("%H:%M")},
                clave=f"asist|{fecha}|{est_id}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_marca(ctx: Contexto, *, eval_id, indicador, nivel, fecha, grupo, n, est_id, modulo, instructor) -> None:
    ev = Evento("marca", {"eval_id": eval_id, "indicador": indicador, "nivel": nivel},
                clave=f"marca|{eval_id}|{indicador}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_comentarios(ctx: Contexto, *, eval_id, chips, texto, fecha, grupo, n, est_id, modulo, instructor,
                          rama=None) -> None:
    ev = Evento("eval_comentarios", {"eval_id": eval_id, "chips": list(chips), "texto": texto or "", "rama": rama},
                clave=f"evcom|{eval_id}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def _nombre(ctx: Contexto, est_id: str | None) -> str:
    try:
        return ctx.plan.estudiante(est_id)["nombre"]
    except Exception:  # noqa: BLE001
        return str(est_id or "")


def _extra_evaluacion(ctx: Contexto, ev: Evento, nombre: str | None = None) -> dict:
    """Campos planos para la fila de Google Sheets «evaluaciones» (se reconstruyen desde el evento)."""
    p = ev.payload
    return {"fila": {"fecha": str(ev.fecha), "grupo": ev.grupo, "estudiante_id": ev.estudiante_id,
                     "nombre": nombre or _nombre(ctx, ev.estudiante_id), "modulo": ev.modulo, "eval_id": p["eval_id"],
                     "nota": p["nota"], "pct": None if p["pct"] is None else round(p["pct"] * 100, 1),
                     "aprobado": "SI" if p["aprobado"] else "NO", "criticos_en_cero": ",".join(p["criticos_en_cero"]),
                     "comentarios": "; ".join(list(p["chips"]) + ([p["texto"]] if p["texto"] else [])),
                     "instructor": ev.instructor}}


def _extra_incidente(ctx: Contexto, ev: Evento, nombre: str | None = None) -> dict:
    """Fila de «incidentes» + datos de la alerta inmediata por correo (si la gravedad lo exige)."""
    p, nombre = ev.payload, (nombre or _nombre(ctx, ev.estudiante_id))
    cfg = ctx.ins.conductual
    orden = {g: i for i, g in enumerate(cfg["gravedades"])}
    alerta = orden.get(p["gravedad"], 0) >= orden.get(cfg["alerta_inmediata_desde"], 1)
    extra = {"fila": {"fecha": str(ev.fecha), "grupo": ev.grupo, "estudiante_id": ev.estudiante_id, "nombre": nombre,
                      "modulo": ev.modulo, "tipo_incidente": p["texto"], "gravedad": p["gravedad"],
                      "descripcion": p.get("descripcion") or "", "instructor": ev.instructor},
             "alerta": "SI" if alerta else "NO"}
    if alerta:
        extra["alerta_asunto"] = f"[EAET] Incidente {p['gravedad'].upper()} · {nombre} · {ev.fecha}"
        extra["alerta_html"] = (f"<p><b>{nombre}</b> (Grupo {ev.grupo}) · {ev.fecha}</p>"
                                f"<p>Incidente <b>{p['gravedad']}</b>: {p['texto']}</p>"
                                f"<p>{p.get('descripcion') or ''}</p><p>Registrado por {ev.instructor}.</p>")
        extra["destinatarios"] = AJUSTES.correos_cierre
    return extra


def constructor_extra(ctx: Contexto):
    """Función que, dado un evento inmediato (evaluación / incidente), devuelve lo que Make necesita para
    escribir su fila y enviar la alerta. Permite reenviar pendientes con el mismo formato que el envío original."""
    def construir(ev: Evento) -> dict:
        if ev.tipo == "evaluacion_final":
            return _extra_evaluacion(ctx, ev)
        if ev.tipo == "incidente":
            return _extra_incidente(ctx, ev)
        return {}
    return construir


def finalizar_evaluacion(ctx: Contexto, *, eval_id, resultado: dict, marcas: dict, rama, chips, texto, resumen,
                         fecha, grupo, n, est_id, modulo, instructor, nombre: str) -> Evento:
    payload = {**{k: resultado[k] for k in ("puntos", "maximo", "pct", "nota", "nota_sin_tope", "aprobado",
                                              "criticos_en_cero", "criticos_alerta", "situacionales_pendientes",
                                              "por_competencia")},
               "eval_id": eval_id, "marcas": marcas, "rama": rama, "chips": list(chips), "texto": texto or "",
               "resumen": resumen}
    ev = Evento("evaluacion_final", payload, clave=f"evfinal|{eval_id}",
                **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)
    transporte.enviar_inmediato(ctx.store, ev, extra=_extra_evaluacion(ctx, ev, nombre))
    return ev


def registrar_conductual(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, conducta_id, nivel, chips, texto,
                         instructor, origen="manual") -> None:
    ev = Evento("conductual", {"conducta_id": conducta_id, "nivel": nivel, "chips": list(chips), "texto": texto or "",
                               "origen": origen},
                clave=f"cond|{fecha}|{est_id}|{conducta_id}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def confirmar_sin_novedad(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, instructor, valor=True) -> None:
    if valor:
        ev = Evento("sin_novedad", {}, clave=f"sinnov|{fecha}|{est_id}", **_base(fecha, grupo, n, est_id, modulo, instructor))
        ctx.store.agregar(ev)
    else:
        quitar(ctx, clave=f"sinnov|{fecha}|{est_id}")


def quitar(ctx: Contexto, *, clave: str) -> None:
    """Deshace un evento de estado: lo anula (queda en el historial)."""
    df = ctx.store.dataframe()
    cand = df[(df["clave"] == clave) & (df["tipo"] != "anulacion")]
    for eid in cand["event_id"]:
        ctx.store.agregar(Evento("anulacion", {"anula": eid, "motivo": "deshacer"}))


def registrar_observacion(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, categoria, chips, texto, instructor) -> None:
    ev = Evento("observacion", {"categoria": categoria, "chips": list(chips), "texto": texto or ""},
                **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_felicitacion(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, cat_id, texto, descripcion, instructor) -> None:
    ev = Evento("felicitacion", {"cat_id": cat_id, "texto": texto, "descripcion": descripcion or ""},
                **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_incidente(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, nombre, cat_id, texto, gravedad,
                        descripcion, conducta_id, instructor) -> Evento:
    """Registra el incidente (Hoja de Vida), marca la conducta asociada en «No logrado» y envía la alerta si corresponde."""
    ev = Evento("incidente", {"cat_id": cat_id, "texto": texto, "gravedad": gravedad, "descripcion": descripcion or "",
                              "conducta_id": conducta_id},
                **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)
    if conducta_id:
        registrar_conductual(ctx, fecha=fecha, grupo=grupo, n=n, est_id=est_id, modulo=modulo, conducta_id=conducta_id,
                             nivel="NL", chips=[], texto=f"Incidente: {texto}", instructor=instructor, origen="incidente")
    transporte.enviar_inmediato(ctx.store, ev, extra=_extra_incidente(ctx, ev, nombre))
    return ev


def registrar_nota_manual(ctx: Contexto, *, est_id, componente: str, valor: float, instructor) -> None:
    ev = Evento("nota_manual", {"componente": componente, "valor": float(valor)},
                clave=f"notamanual|{est_id}|{componente}", estudiante_id=est_id, instructor=instructor)
    ctx.store.agregar(ev)


# ── Manual EAET: AMO, tres focos, retroalimentación 1·1·1, reflexión, ficha de avance y bitácora ─────────────────────
def registrar_amo(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, amo_id: str, estado: str | None, puesto: str = "",
                  instructor: str) -> None:
    """Marca R/S/O/NP de una AMO en un turno (último vale). `estado=None` limpia la marca."""
    ev = Evento("amo", {"amo": amo_id, "estado": estado, "puesto": puesto},
                clave=f"amo|{est_id}|{modulo}|T{n}|{amo_id}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_focos(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, indicadores: list[str], instructor) -> None:
    ev = Evento("focos", {"indicadores": list(indicadores)}, clave=f"focos|{est_id}|{modulo}|T{n}",
                **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_retro(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, fortaleza: str, mejora: str, compromiso: str,
                    chips: list[str], previo: str = "", instructor) -> None:
    """Retroalimentación 1·1·1: una fortaleza, un aspecto a mejorar y un compromiso para el próximo turno."""
    ev = Evento("retro", {"fortaleza": fortaleza.strip(), "mejora": mejora.strip(), "compromiso": compromiso.strip(),
                          "chips": list(chips),
                          "previo": previo},
                clave=f"retro|{est_id}|{modulo}|T{n}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_reflexion(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, bien: str, costo: str, distinto: str,
                        amo_sin_dominar: list[str], apoyo: str, confianza: int | None, instructor) -> None:
    """Reflexión del estudiante al cierre del turno (Anexo F): no lleva nota."""
    ev = Evento("reflexion", {"bien": bien.strip(), "costo": costo.strip(), "distinto": distinto.strip(),
                              "amo_sin_dominar": list(amo_sin_dominar), "apoyo": apoyo.strip(), "confianza": confianza},
                clave=f"reflex|{est_id}|{modulo}|T{n}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_ficha_reco(ctx: Contexto, *, fecha, grupo, n, est_id, modulo, recomendacion: str, tareas: str,
                         instructor) -> None:
    """Recomendación del instructor en la Ficha de Avance: listo · refuerzo · no_listo."""
    ev = Evento("ficha_reco", {"recomendacion": recomendacion, "tareas": tareas.strip()},
                clave=f"fichareco|{est_id}|{modulo}", **_base(fecha, grupo, n, est_id, modulo, instructor))
    ctx.store.agregar(ev)


def registrar_bitacora(ctx: Contexto, *, fecha, grupo, n, datos: dict, instructor) -> None:
    """Bitácora del Instructor del turno (Anexo B): una por instructor, grupo y fecha."""
    ev = Evento("bitacora", datos, clave=f"bitacora|{fecha}|{grupo}|{instructor}",
                **_base(fecha, grupo, n, None, None, instructor))
    ctx.store.agregar(ev)
