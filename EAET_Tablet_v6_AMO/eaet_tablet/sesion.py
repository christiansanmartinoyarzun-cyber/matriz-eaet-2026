"""Pegamento Streamlit: contexto compartido (plan, instrumentos, almacén), sesión y caché del estado."""
from __future__ import annotations

from datetime import date

import streamlit as st

from . import transporte
from .acciones import Contexto, constructor_extra
from .config import AJUSTES, RUTA_DB, RUTA_PLAN, hoy
from .eventos import Estado, EventStore
from .instrumentos import cargar
from .turnos import Plan


@st.cache_resource(show_spinner="Cargando plan e instrumentos…")
def contexto() -> Contexto:
    plan = Plan.cargar(RUTA_PLAN)
    ins = cargar()
    store = EventStore(RUTA_DB)
    ctx = Contexto(plan, ins, store)
    ctx.aviso_restauracion = ""
    if store.contar()["total"] == 0 and AJUSTES.restaurar_url:
        try:
            r = transporte.restaurar_desde_url(store, AJUSTES.restaurar_url)
            ctx.aviso_restauracion = f"Datos restaurados desde Google Sheets ({r['eventos_nuevos']} eventos)."
        except Exception as e:  # noqa: BLE001
            ctx.aviso_restauracion = f"No se pudo restaurar desde Sheets: {e}"
    transporte.fijar_constructor_extra(constructor_extra(ctx))
    if AJUSTES.webhook_url:      # en segundo plano: no demora el arranque si no hay red
        transporte._pool.submit(transporte.reenviar_pendientes_inmediatos, store)
    return ctx


@st.cache_resource(max_entries=4, show_spinner=False)
def _estado(ruta: str, version: int) -> Estado:
    return Estado(EventStore(ruta).dataframe())


def estado(ctx: Contexto) -> Estado:
    """Estado vigente; se reconstruye solo cuando hay eventos nuevos."""
    return _estado(str(ctx.store.ruta), ctx.store.version())


def instructor() -> str:
    return st.session_state.get("instructor", "Instructor")


def usuario() -> dict:
    """{id, nombre, rol, modulo} de la sesión (ver auth.py)."""
    return st.session_state.get("usuario") or {"id": "", "nombre": instructor(), "rol": "instructor", "modulo": ""}


def es_jefatura() -> bool:
    return usuario().get("rol") == "jefatura"


def modulo_asignado() -> str:
    """Código de módulo (p. ej. «M2») asignado a la cuenta, o vacío."""
    return usuario().get("modulo") or ""


def fecha_actual(ctx: Contexto) -> date:
    if "fecha" not in st.session_state:
        f, sim = ctx.plan.fecha_operativa(hoy())
        st.session_state["fecha"] = f
        st.session_state["fecha_simulada"] = sim
    return st.session_state["fecha"]


def turno_actual(ctx: Contexto) -> tuple[str, int] | None:
    """(grupo, n) del turno en curso para la fecha operativa."""
    f = fecha_actual(ctx)
    ub = ctx.plan.turnos_de(f)
    if not ub:
        return None
    if len(ub) == 1:
        return ub[0].grupo, ub[0].n
    g = st.session_state.get("grupo_sel", ub[0].grupo)
    return next(((u.grupo, u.n) for u in ub if u.grupo == g), (ub[0].grupo, ub[0].n))
