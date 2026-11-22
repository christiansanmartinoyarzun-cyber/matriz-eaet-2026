"""Diálogos de registro rápido (felicitación, incidente, observación) — se abren desde las tarjetas."""
from __future__ import annotations

import streamlit as st

from . import acciones, reglas, sesion


def _base(ctx, a: dict) -> dict:
    return dict(fecha=st.session_state["fecha"].isoformat(), grupo=a["grupo"], n=a["n"], est_id=a["id"],
                modulo=a["modulo"], instructor=sesion.instructor())


@st.dialog("🌟 Registrar reconocimiento")
def dialogo_felicitacion(ctx, a: dict) -> None:
    st.markdown(f"**{a['nombre']}**")
    cats = ctx.ins.conductual["felicitaciones"]
    cat = st.pills("¿Qué destacó?", [c["id"] for c in cats], format_func=lambda i: next(c["texto"] for c in cats if c["id"] == i),
                   selection_mode="single", key="dlg_fel_cat")
    desc = st.text_area("Detalle (opcional)", key="dlg_fel_desc", height=90)
    if st.button("Guardar reconocimiento", type="primary", width="stretch", disabled=cat is None):
        texto = next(c["texto"] for c in cats if c["id"] == cat)
        acciones.registrar_felicitacion(ctx, cat_id=cat, texto=texto, descripcion=desc, **_base(ctx, a))
        for k in ("dlg_fel_cat", "dlg_fel_desc"):
            st.session_state.pop(k, None)
        st.toast("Reconocimiento registrado 🌟")
        st.rerun()


@st.dialog("⚠️ Registrar incidente")
def dialogo_incidente(ctx, a: dict) -> None:
    st.markdown(f"**{a['nombre']}**")
    cfg = ctx.ins.conductual
    cats = cfg["incidentes"]
    cat = st.selectbox("Tipo de incidente", [c["id"] for c in cats],
                       format_func=lambda i: next(c["texto"] for c in cats if c["id"] == i), key="dlg_inc_cat")
    info = next(c for c in cats if c["id"] == cat)
    grav = st.segmented_control("Gravedad", cfg["gravedades"], default=info["sugerida"], key=f"dlg_inc_grav_{cat}",
                                format_func=lambda g: {"leve": "Leve", "grave": "Grave", "gravisima": "Gravísima"}[g])
    desc = st.text_area("Descripción de lo ocurrido", key="dlg_inc_desc", height=110)
    if info.get("conducta"):
        c = ctx.ins.conducta(info["conducta"])
        st.caption(f"Se marcará «No logrado» en la conducta: {c.texto}")
    if grav in ("grave", "gravisima"):
        st.warning("Este incidente enviará una alerta por correo a coordinación.", icon="📧")
    if st.button("Registrar incidente", type="primary", width="stretch", disabled=grav is None):
        acciones.registrar_incidente(ctx, nombre=a["nombre"], cat_id=cat, texto=info["texto"], gravedad=grav,
                                     descripcion=desc, conducta_id=info.get("conducta"), **_base(ctx, a))
        for k in ("dlg_inc_cat", "dlg_inc_desc"):
            st.session_state.pop(k, None)
        st.toast("Incidente registrado")
        st.rerun()


@st.dialog("📝 Observación rápida")
def dialogo_observacion(ctx, a: dict) -> None:
    st.markdown(f"**{a['nombre']}**")
    cfg = ctx.ins.conductual["observaciones_rapidas"]
    cat = st.segmented_control("Tipo", ["positivas", "mejora", "seguridad"], default="mejora", key="dlg_obs_cat",
                               format_func=lambda c: {"positivas": "👍 Positiva", "mejora": "🔧 A mejorar", "seguridad": "🛡️ Seguridad"}[c])
    chips = st.pills("Comentarios rápidos", cfg[cat or "mejora"], selection_mode="multi", key=f"dlg_obs_chips_{cat}")
    texto = st.text_area("Detalle (opcional)", key="dlg_obs_texto", height=90)
    if st.button("Guardar observación", type="primary", width="stretch", disabled=not (chips or texto)):
        acciones.registrar_observacion(ctx, categoria=cat, chips=chips or [], texto=texto, **_base(ctx, a))
        for k in ("dlg_obs_texto",):
            st.session_state.pop(k, None)
        st.toast("Observación guardada")
        st.rerun()


def formulario_excepcion_regla(ctx, a: dict, estado: dict, clave: str) -> bool:
    """Muestra qué falta para cumplir la regla de oro y permite dejar constancia de una excepción de jefatura.
    Devuelve True si se registró la excepción en este momento."""
    n_p = len(estado["pendientes"])
    st.error(f"**Regla de oro:** aún no todo el grupo completa sus prácticas en este módulo "
             f"({estado['completos']} de {estado['total']} listos; faltan {n_p}). "
             "No debería evaluarse a nadie hasta que se regularice.", icon="🔒")
    with st.expander(f"Ver quiénes faltan ({n_p})"):
        for p in estado["pendientes"][:40]:
            st.markdown(f"- **{p['nombre']}** — {p['detalle']}")
        if n_p > 40:
            st.caption(f"… y {n_p - 40} más.")
    quien = st.text_input("Quién autoriza (jefatura / coordinación)", key=f"exc_quien|{clave}")
    motivo = st.text_area("Motivo de la excepción", key=f"exc_motivo|{clave}", height=80)
    ok = len(quien.strip()) >= 3 and len(motivo.strip()) >= 8
    if st.button("Registrar excepción y continuar", key=f"exc_btn|{clave}", type="primary", width="stretch", disabled=not ok):
        acciones.registrar_observacion(ctx, categoria=reglas.EXCEPCION, chips=[],
                                       texto=f"Excepción a la regla de oro ({ctx.ins.nombre_modulo(a['modulo'], True)}). "
                                             f"Autoriza: {quien.strip()}. Motivo: {motivo.strip()}",
                                       **_base(ctx, a))
        return True
    if not ok:
        st.caption("Escriba quién autoriza y el motivo (mínimo 8 caracteres) para habilitar el botón.")
    return False


def formulario_excepcion_amo(ctx, a: dict, detalle: str, clave: str) -> bool:
    """Constancia de excepción de jefatura para evaluar con AMO críticas pendientes (solo si `bloquea_evaluacion` está activo)."""
    quien = st.text_input("Quién autoriza (jefatura)", key=f"excA_quien|{clave}")
    motivo = st.text_area("Motivo de la excepción", key=f"excA_motivo|{clave}", height=80)
    ok = len(quien.strip()) >= 3 and len(motivo.strip()) >= 8
    if st.button("Registrar excepción y continuar", key=f"excA_btn|{clave}", type="primary", width="stretch", disabled=not ok):
        acciones.registrar_observacion(ctx, categoria=reglas.EXCEPCION, chips=[],
                                       texto=f"Excepción por AMO pendientes ({ctx.ins.nombre_modulo(a['modulo'], True)}): {detalle}. "
                                             f"Autoriza: {quien.strip()}. Motivo: {motivo.strip()}", **_base(ctx, a))
        return True
    if not ok:
        st.caption("Escriba quién autoriza y el motivo (mínimo 8 caracteres) para habilitar el botón.")
    return False


@st.dialog("🔒 Evaluación bloqueada por la regla de oro")
def dialogo_regla_de_oro(ctx, a: dict, estado: dict) -> None:
    st.markdown(f"**{a['nombre']}** · {ctx.ins.nombre_modulo(a['modulo'], True)}")
    if formulario_excepcion_regla(ctx, a, estado, f"dlg|{a['id']}|{a['modulo']}"):
        st.toast("Excepción registrada")
        st.rerun()
