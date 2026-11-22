"""Evaluar / practicar: indicadores observables, un toque por indicador, resultado inmediato."""
import streamlit as st

from eaet_tablet import acciones, amo, dialogos, fechas as fx, informes, reglas, sesion, ui
from eaet_tablet.puntajes import NA, calcular_evaluacion

ctx = sesion.contexto()
ins, plan = ctx.ins, ctx.plan
fecha = sesion.fecha_actual(ctx)
iso = fecha.isoformat()
ui.aviso_fuera_de_calendario()
tn = sesion.turno_actual(ctx)
if tn is None:
    st.info("No hay turno programado en la fecha operativa. Cambie la fecha en 📅 o use «Evaluar a otro estudiante».")
grupo, n = tn if tn else (plan.grupos[0], 1)
alumnos = plan.alumnos_del_turno(grupo, n) if tn else []
est = sesion.estado(ctx)

# ── selección de estudiante ───────────────────────────────────────────────────────────────────
ids = [a["id"] for a in alumnos]
por_id = {a["id"]: a for a in alumnos}
fuera = st.session_state.get("est_sel") not in ids and st.session_state.get("est_sel") is not None
with st.expander("Evaluar a otro estudiante o módulo (recuperación / recalificación)", expanded=fuera):
    todos = plan.estudiantes()
    o1, o2, o3 = st.columns([5, 4, 3])
    otro_id = o1.selectbox("Estudiante", [e["id"] for e in todos], index=None, placeholder="Buscar por nombre…",
                           format_func=lambda i: f"{plan.estudiante(i)['nombre']} · G{plan.estudiante(i)['grupo']}",
                           key="otro_est")
    otro_mod = o2.selectbox("Módulo", list(ins.modulos), format_func=lambda m: ins.nombre_modulo(m, True), key="otro_mod")
    otro_fase = o3.selectbox("Tipo", ["evaluacion", "practica"], format_func=lambda f: ui.NOMBRE_FASE[f], key="otro_fase")
    st.caption("Se registra con la fecha operativa actual y el turno en curso.")

if otro_id:
    e = plan.estudiante(otro_id)
    a = {"id": otro_id, "nombre": e["nombre"], "grupo": e["grupo"], "n": n, "modulo": otro_mod, "fase": otro_fase,
         "puesto": "(fuera de plan)", "etiqueta": "Recuperación / recalificación"}
else:
    if not alumnos:
        st.stop()
    actual = st.session_state.get("est_sel") if st.session_state.get("est_sel") in ids else ids[0]
    def _sync():
        st.session_state["est_sel"] = st.session_state["est_widget"]
    sel = st.selectbox("Estudiante del turno", ids, index=ids.index(actual), key="est_widget", on_change=_sync,
                       format_func=lambda i: f"{por_id[i]['nombre']} · {ins.nombre_modulo(por_id[i]['modulo'], True)} · {ui.NOMBRE_FASE[por_id[i]['fase']]}")
    st.session_state["est_sel"] = sel
    a = por_id[sel]

modulo, fase = a["modulo"], a["fase"]

# ── AMO: antes de evaluar, el estudiante debe tener R o S en todas las AMO críticas (Manual EAET, cap. 4.2) ────────────────
_cat_amo = amo.catalogo()
if fase == "evaluacion" and modulo in _cat_amo.modulos:
    _av = amo.evaluacion_permitida(_cat_amo, est, a["id"], modulo)
    if _av["hay_aviso"]:
        partes = []
        if _av.get("criticas_faltan"):
            partes.append("AMO críticas sin R o S: " + ", ".join(_av["criticas_faltan"]))
        if _av.get("cuota"):
            partes.append("cuota mínima de PCS incompleta")
        if _av["bloquea"] and not reglas.excepcion_vigente(est, a["id"], modulo):
            ui.hero(a["nombre"], f"{ins.nombre_modulo(modulo)} · evaluación bloqueada por AMO pendientes")
            st.error("**Antes de evaluar:** " + "; ".join(partes) + ". La Unidad Académica debe cerrar estas AMO o autorizar una excepción "
                     "(jefatura).", icon="🔒")
            if dialogos.formulario_excepcion_amo(ctx, a, "; ".join(partes), f"amo|{a['id']}|{modulo}"):
                st.rerun()
            st.stop()
        st.warning("**AMO pendientes antes de evaluar:** " + "; ".join(partes) + ". El manual pide cerrarlas con R o S (simulación) "
                   "antes de la evaluación.", icon="⚠️")
elif fase == "practica" and modulo in _cat_amo.modulos:
    st.page_link("views/actividades.py", label="Registrar AMO, focos y retroalimentación 1·1·1 (Actividades diarias)", icon="📝")

# ── regla de oro: no se evalúa hasta que todo el grupo completó sus prácticas en el módulo ─────────────────
if fase == "evaluacion":
    _rg = reglas.estado_regla_de_oro(plan, ins, est, a["grupo"], modulo, a["id"])
    if _rg.get("bloqueado") and not reglas.excepcion_vigente(est, a["id"], modulo):
        ui.hero(a["nombre"], f"{ins.nombre_modulo(modulo)} · evaluación bloqueada")
        if dialogos.formulario_excepcion_regla(ctx, a, _rg, f"ev|{a['id']}|{modulo}"):
            st.rerun()
        st.stop()
    if _rg.get("aviso"):
        st.warning(_rg["aviso"], icon="ℹ️")
if modulo not in ins.modulos:
    ui.hero(a["nombre"], f"{ins.nombre_modulo(modulo)} · formativa, sin nota")
    st.info("La familiarización es formativa y no tiene pauta de evaluación. Use las observaciones rápidas.")
    c1, c2, c3 = st.columns(3)
    if c1.button("🌟 Reconocimiento", width="stretch"): dialogos.dialogo_felicitacion(ctx, a)
    if c2.button("⚠️ Incidente", width="stretch"): dialogos.dialogo_incidente(ctx, a)
    if c3.button("📝 Observación", width="stretch"): dialogos.dialogo_observacion(ctx, a)
    st.stop()

mod = ins.modulos[modulo]
suf = "E" if fase == "evaluacion" else "P"
prefijo = f"{a['id']}|{modulo}|T{a['n']}|{suf}|"
previos = [i for i in est.eval_ids_de(a["id"], modulo) if i.startswith(prefijo)] + \
          [f["eval_id"] for f in est.finales(a["id"], modulo) if f["eval_id"].startswith(prefijo)]
intento = max([int(i.rsplit("|", 1)[1]) for i in previos] + [1])
intento = st.session_state.get(f"intento|{prefijo}", intento)
eval_id = f"{prefijo}{intento}"
final = next((f for f in est.finales(a["id"], modulo) if f["eval_id"] == eval_id), None)

sub = f"{mod.nombre} · {ui.NOMBRE_FASE[fase]}" + (f" · intento {intento}" if intento > 1 else "") + f" · {a['puesto']}"
ui.hero(a["nombre"], sub)
if mod.borrador:
    st.warning("Pauta en BORRADOR (no se adjuntó la Pauta del Módulo I). Valide los indicadores antes de usarlos en una evaluación con nota.", icon="🛠️")

base = dict(fecha=iso, grupo=a["grupo"], n=a["n"], est_id=a["id"], modulo=modulo, instructor=sesion.instructor())

# ── vista de resultado (evaluación ya cerrada) ──────────────────────────────────────────────────────
if final:
    nota = final.get("nota")
    ok = final.get("aprobado")
    c1, c2 = st.columns([2, 5])
    c1.markdown(f"<div class='eaet-card'><div class='peq'>Nota</div><div class='nota-grande {'sem-verde' if ok else 'sem-rojo'}'>"
                f"{'—' if nota is None else f'{nota:.1f}'}</div>{ui.chip('Aprobado' if ok else 'No aprobado', '#1f9d55' if ok else '#d64545')}</div>",
                unsafe_allow_html=True)
    with c2:
        if final.get("criticos_en_cero"):
            st.error("Indicador crítico en «No logrado»: la nota queda topada en 3,9 hasta recalificar.\n\n- "
                     + "\n- ".join(ins.indicador(i).texto for i in final["criticos_en_cero"]), icon="🛑")
        if final.get("criticos_alerta"):
            st.warning("Críticos en «En desarrollo»:\n\n- " + "\n- ".join(ins.indicador(i).texto for i in final["criticos_alerta"]))
        for pc in final["por_competencia"]:
            if pc["pct"] is not None:
                st.progress(pc["pct"], text=f"{pc['nombre']} · {pc['pct']:.0%}")
    class _R: pass
    r = _R(); r.por_competencia = final["por_competencia"]; r.criticos_en_cero = final.get("criticos_en_cero", []); r.criticos_alerta = final.get("criticos_alerta", [])
    fb = informes.texto_retroalimentacion(ins, modulo, r, final.get("chips", []))
    cA, cB = st.columns(2)
    cA.markdown("**Fortalezas**\n\n" + ("\n".join(f"- {x}" for x in fb["fortalezas"]) or "- —"))
    cB.markdown("**A reforzar**\n\n" + ("\n".join(f"- {x}" for x in fb["reforzar"]) or "- —"))
    if final.get("chips") or final.get("texto"):
        st.markdown("**Comentarios:** " + "; ".join(final.get("chips", [])) + (f" — {final['texto']}" if final.get("texto") else ""))
    if final.get("situacionales_pendientes"):
        st.info("Pendiente de demostrar (no se presentó en el turno): " + "; ".join(ins.indicador(i).texto for i in final["situacionales_pendientes"]))
    b1, b2 = st.columns(2)
    if b1.button("🔁 Nuevo intento (recalificación)", width="stretch"):
        st.session_state[f"intento|{prefijo}"] = intento + 1
        st.rerun()
    if b2.toggle("🧑‍🎓 Mostrar al estudiante", key=f"mostrar|{eval_id}"):
        st.markdown(f"<div class='eaet-card' style='text-align:center;padding:24px'><div class='nombre' style='font-size:1.5rem'>{a['nombre']}</div>"
                    f"<div class='nota-grande {'sem-verde' if ok else 'sem-rojo'}'>{'—' if nota is None else f'{nota:.1f}'}</div>"
                    f"<p>{'¡Aprobado!' if ok else 'Aún no alcanza el nivel requerido.'}</p></div>", unsafe_allow_html=True)
    st.stop()

# ── formulario ──────────────────────────────────────────────────────────────────────────────────────
rama_key = f"rama|{eval_id}"
if mod.ramas and rama_key not in st.session_state:
    st.session_state[rama_key] = est.comentarios(eval_id).get("rama") or "ambas"
rama = None
if mod.ramas:
    rama = st.segmented_control("Escenario del ejercicio", list(mod.ramas), key=rama_key, width="stretch",
                                on_change=lambda: _cb_coment(),
                                format_func=lambda r: {"ambas": "Ambas ramas (explica la no simulada)",
                                                       "confirmada": "Amenaza confirmada por K9",
                                                       "descartada": "Amenaza descartada por K9"}[r]) or "ambas"
inds = mod.indicadores(rama)
marcas_previas = est.marcas(eval_id)
for i in inds:
    k = f"mk|{eval_id}|{i.id}"
    if k not in st.session_state:
        st.session_state[k] = marcas_previas.get(i.id)
com0 = est.comentarios(eval_id)
st.session_state.setdefault(f"txt|{eval_id}", com0.get("texto", ""))
for c in mod.competencias:
    st.session_state.setdefault(f"chips|{eval_id}|{c.id}", [x for x in com0.get("chips", []) if x in (list(c.mejorar) + ["⭐ " + d for d in c.destacar])])

# marcas de prácticas anteriores del mismo módulo (pista visual «antes: 2»)
anterior: dict[str, object] = {}
for eid in est.eval_ids_de(a["id"], modulo):
    if eid != eval_id:
        for ind_id, v in est.marcas(eid).items():
            if v is not None:
                anterior[ind_id] = v

ROT = {3: "3 · Logrado", 2: "2 · Con apoyo", 1: "1 · En desarrollo", 0: "0 · No logrado", NA: "No se presentó"}


def _cb_marca(k: str, ind_id: str) -> None:
    acciones.registrar_marca(ctx, eval_id=eval_id, indicador=ind_id, nivel=st.session_state.get(k), **base)


def _cb_coment() -> None:
    chips = [x for c in mod.competencias for x in st.session_state.get(f"chips|{eval_id}|{c.id}", [])]
    acciones.registrar_comentarios(ctx, eval_id=eval_id, chips=chips, texto=st.session_state.get(f"txt|{eval_id}", ""),
                                   rama=st.session_state.get(rama_key), **base)


def _cb_rama() -> None:
    _cb_coment()


@st.fragment
def formulario():
    marcas = {i.id: st.session_state.get(f"mk|{eval_id}|{i.id}") for i in inds}
    res = calcular_evaluacion(ins, modulo, marcas, rama)
    st.progress(res.n_marcados / max(res.n_aplicables, 1), text=f"{res.n_marcados} de {res.n_aplicables} indicadores marcados"
                + (f" · logro provisorio {res.pct:.0%}" if (fase == "practica" and res.pct is not None) else ""))
    with st.popover("ℹ️ Criterios de cada nivel", width="stretch"):
        for t, an in ins.escalas["anclas"].items():
            st.markdown(f"**{t.replace('_', ' ').capitalize()}**")
            for v in (3, 2, 1, 0):
                st.markdown(f"- **{v}** {an[v]}")
    for c in mod.competencias:
        lista = [i for i in c.indicadores if i in inds]
        if not lista:
            continue
        with st.container(border=True):
            st.markdown(f"#### {c.nombre}")
            for i in lista:
                k = f"mk|{eval_id}|{i.id}"
                col1, col2 = st.columns([5, 6], vertical_alignment="center")
                marca = "<span class='crit'>⚠ CRÍTICO</span> " if i.critico else ""
                antes = f" · <span class='peq'>antes: {ROT[anterior[i.id]].split(' ·')[0]}</span>" if i.id in anterior and anterior[i.id] != NA else ""
                col1.markdown(f"<div class='ind-texto'>{marca}{i.texto}</div><div class='peq peq-fin'>{i.observa}{antes}</div>", unsafe_allow_html=True)
                opts = [3, 2, 1, 0] + ([NA] if i.situacional else [])
                col2.segmented_control(i.id, opts, key=k, format_func=ROT.get, on_change=_cb_marca, args=(k, i.id),
                                       label_visibility="collapsed", width="stretch")
    with st.expander("💬 Comentarios predefinidos y observación", expanded=False):
        for c in mod.competencias:
            st.pills(c.nombre, list(c.mejorar) + ["⭐ " + d for d in c.destacar], selection_mode="multi",
                     key=f"chips|{eval_id}|{c.id}", on_change=_cb_coment)
        st.text_area("Observación del instructor (opcional)", key=f"txt|{eval_id}", height=90, on_change=_cb_coment)
    if fase == "evaluacion":
        falta = len(res.faltan)
        if falta:
            st.caption(f"Faltan {falta} indicador(es) por marcar para cerrar la evaluación.")
        if st.button("✅ Cerrar evaluación y ver resultado", type="primary", width="stretch", disabled=falta > 0):
            chips = [x for c in mod.competencias for x in st.session_state.get(f"chips|{eval_id}|{c.id}", [])]
            texto = st.session_state.get(f"txt|{eval_id}", "")
            mk = {i: st.session_state.get(f"mk|{eval_id}|{i}") for i in [x.id for x in inds]}
            fb = informes.texto_retroalimentacion(ins, modulo, res, chips)
            resumen = "Fortalezas: " + (", ".join(fb["fortalezas"]) or "—") + ". A reforzar: " + (", ".join(fb["reforzar"]) or "—") + "."
            acciones.finalizar_evaluacion(ctx, eval_id=eval_id, resultado=res.a_dict(), marcas=mk, rama=rama, chips=chips,
                                          texto=texto, resumen=resumen, nombre=a["nombre"], **base)
            st.rerun()
    else:
        st.success("Práctica guardada automáticamente. No genera nota: alimenta el avance en la hoja de vida.", icon="💾")
        if res.pct is not None:
            for pc in res.por_competencia:
                if pc["pct"] is not None:
                    st.progress(pc["pct"], text=f"{pc['nombre']} · {pc['pct']:.0%}")


formulario()
