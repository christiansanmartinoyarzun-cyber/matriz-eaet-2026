"""Pauta conductual en el turno: tres niveles (Logrado / En desarrollo / No logrado) con comentarios predefinidos."""
import streamlit as st

from eaet_tablet import acciones, dialogos, hoja_vida, sesion, ui

ctx = sesion.contexto()
ins, plan = ctx.ins, ctx.plan
fecha = sesion.fecha_actual(ctx)
iso = fecha.isoformat()
ui.aviso_fuera_de_calendario()
tn = sesion.turno_actual(ctx)
if tn is None:
    st.info("No hay turno programado en la fecha operativa.")
    st.stop()
grupo, n = tn
alumnos = plan.alumnos_del_turno(grupo, n)
por_id = {a["id"]: a for a in alumnos}
ids = list(por_id)
est = sesion.estado(ctx)

actual = st.session_state.get("est_sel") if st.session_state.get("est_sel") in ids else ids[0]
def _sync():
    st.session_state["est_sel"] = st.session_state["est_widget_c"]
sel = st.selectbox("Estudiante del turno", ids, index=ids.index(actual), key="est_widget_c", on_change=_sync,
                   format_func=lambda i: f"{por_id[i]['nombre']} · {ins.nombre_modulo(por_id[i]['modulo'], True)}")
st.session_state["est_sel"] = sel
a = por_id[sel]
ficha = hoja_vida.construir(ins, plan, est, sel, fecha)
cond = ficha["conductual"]
ui.hero(f"🧭 Conducta · {a['nombre']}", f"{ins.nombre_modulo(a['modulo'], True)} · {a['puesto']} · turno {n}")

# acciones rápidas
b1, b2, b3, b4 = st.columns(4)
if b1.button("🌟 Reconocimiento", width="stretch"): dialogos.dialogo_felicitacion(ctx, a)
if b2.button("⚠️ Incidente", width="stretch"): dialogos.dialogo_incidente(ctx, a)
if b3.button("📝 Observación", width="stretch"): dialogos.dialogo_observacion(ctx, a)
ksn = f"sn|{iso}|{sel}"
if ksn not in st.session_state:
    st.session_state[ksn] = est.sin_novedad(sel, iso)
def _cb_sn():
    acciones.confirmar_sin_novedad(ctx, fecha=iso, grupo=grupo, n=n, est_id=sel, modulo=a["modulo"],
                                   instructor=sesion.instructor(), valor=st.session_state[ksn])
b4.toggle("✅ Sin más novedades hoy", key=ksn, on_change=_cb_sn,
          help="Confirma que lo no marcado se considera «Logrado» (peso reducido).")

NIV = {n_["clave"]: n_ for n_ in ins.conductual["niveles"]}
ROT = {"L": "Logrado", "ED": "En desarrollo", "NL": "No logrado"}
base = dict(fecha=iso, grupo=grupo, n=n, est_id=sel, modulo=a["modulo"], instructor=sesion.instructor())

# estado inicial desde el almacén
hoy_obs = {o["conducta_id"]: o for o in est.conductual(sel) if o["fecha"] == iso}
for c in ins.conductas:
    st.session_state.setdefault(f"cd|{iso}|{sel}|{c.id}", hoy_obs.get(c.id, {}).get("nivel"))
    st.session_state.setdefault(f"cc|{iso}|{sel}|{c.id}", hoy_obs.get(c.id, {}).get("chips", []))


def _cb(c_id: str) -> None:
    nivel = st.session_state.get(f"cd|{iso}|{sel}|{c_id}")
    if nivel is None:
        acciones.quitar(ctx, clave=f"cond|{iso}|{sel}|{c_id}")
        return
    chips = st.session_state.get(f"cc|{iso}|{sel}|{c_id}", []) if nivel != "L" else []
    acciones.registrar_conductual(ctx, conducta_id=c_id, nivel=nivel, chips=chips, texto="", **base)


@st.fragment
def pauta():
    st.caption("Registre por excepción: marque solo lo que observó. Lo que no marque se considera «Logrado» al confirmar «Sin más novedades».")
    tabs = st.tabs([f"{d.icono} {d.nombre}" for d in ins.dimensiones])
    for tab, d in zip(tabs, ins.dimensiones):
        with tab:
            for c in d.conductas:
                k = f"cd|{iso}|{sel}|{c.id}"
                with st.container(border=True):
                    col1, col2 = st.columns([5, 6], vertical_alignment="center")
                    acum = cond["por_conducta"][c.id]
                    hist = f" · acumulado: {acum['criterio']}" if acum["puntaje"] is not None else ""
                    col1.markdown(f"<div class='ind-texto'>{c.texto}</div><div class='peq peq-fin'>{c.detalle}{hist}</div>", unsafe_allow_html=True)
                    col2.segmented_control(c.id, ["L", "ED", "NL"], key=k, format_func=ROT.get, on_change=_cb, args=(c.id,),
                                           label_visibility="collapsed", width="stretch")
                    nivel = st.session_state.get(k)
                    if nivel in ("ED", "NL"):
                        st.pills("Comentarios", c.comentarios[nivel], selection_mode="multi", key=f"cc|{iso}|{sel}|{c.id}",
                                 on_change=_cb, args=(c.id,))
                    st.caption(f"Criterio observable — Logrado: {c.anclas['L']} · En desarrollo: {c.anclas['ED']} · No logrado: {c.anclas['NL']}")


pauta()
a_ = cond["asistencia"]
st.markdown("---")
st.markdown(f"**Asistencia y puntualidad (automático):** "
            f"{'sin datos' if a_['pct'] is None else f'{a_['pct']:.0f}% de asistencia'} · {a_['atrasos']} atraso(s) · "
            f"{a_['ausencias']} ausencia(s). Nota conductual provisoria: "
            f"**{'—' if cond['nota'] is None else f'{cond['nota']:.1f}'}**")
