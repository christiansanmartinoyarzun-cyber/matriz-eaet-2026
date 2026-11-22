"""Práctica diaria (RPD): AMO en R/S/O/NP, tres indicadores foco, retroalimentación 1·1·1 y reflexión del estudiante.

Es el Registro de Práctica Diaria del Manual del Entrenamiento en Terreno (Anexo A), en la tablet. Todo se guarda al tocar."""
from html import escape as h

import streamlit as st

from eaet_tablet import acciones, amo, dialogos, informes, sesion, ui
from eaet_tablet.config import ahora
from eaet_tablet.turnos import franja_de

ctx = sesion.contexto()
ins, plan = ctx.ins, ctx.plan
cat = amo.catalogo()
fecha = sesion.fecha_actual(ctx)
iso = fecha.isoformat()
ui.aviso_fuera_de_calendario()
tn = sesion.turno_actual(ctx)
if tn is None:
    st.info("No hay turno programado en la fecha operativa. Cambie la fecha en 📅 para ver un turno.")
    st.stop()
grupo, n = tn
est = sesion.estado(ctx)
alumnos = [a for a in plan.alumnos_del_turno(grupo, n) if a["modulo"] in cat.modulos]

NOMBRE_FRANJA = {"am": "☀️ 08:00–16:00", "pm": "🌙 16:00–20:00"}
ROT_ESTADO = {"R": "R", "S": "S", "O": "O", "NP": "NP"}
ROT_NIVEL = {3: "3 · Logrado", 2: "2 · Con apoyo", 1: "1 · En desarrollo", 0: "0 · No logrado"}
CONFIANZA = {1: "1 · Necesito mucha ayuda", 2: "2 · Necesito ayuda puntual", 3: "3 · Puedo solo", 4: "4 · Puedo enseñar a otro"}


def _rotulo(a: dict, clave: str) -> str:
    if a["modulo"] == "M1":
        return "Familiarización"
    if a["fase"] == "evaluacion":
        return "Evaluación"
    if a["modulo"] == "M6":
        return f"Práctica PCS {a.get('orden') or ''} · bloque {clave}"
    if a["modulo"] == "M7":
        return "Práctica"
    return f"Práctica {a.get('orden') or ''} ({clave})"


# ── selección de estudiante ───────────────────────────────────────────────────────────────────
mods = sorted({a["modulo"] for a in alumnos}, key=lambda m: plan.orden_modulos.index(m) if m in plan.orden_modulos else 99)
if not alumnos:
    st.info("Hoy no hay estudiantes con actividades mínimas en este turno.")
    st.stop()
asignado = sesion.modulo_asignado()
filtro = st.segmented_control("Módulo", ["Todos", *mods], default=asignado if asignado in mods else "Todos", key="rpd_mod",
                              format_func=lambda m: "Todos" if m == "Todos" else ui.etiqueta_modulo(ins, m), width="stretch") or "Todos"
hora_ini = franja_de(ahora().time()) if fecha == ahora().date() else "am"
franja = st.segmented_control("Franja horaria (el puesto cambia a las 16:00)", ["am", "pm"], default=hora_ini,
                              key=f"rpd_franja|{grupo}|{n}", format_func=NOMBRE_FRANJA.get, width="stretch") or hora_ini
lista = [a for a in alumnos if filtro in ("Todos", a["modulo"])] or alumnos
por_id = {a["id"]: a for a in lista}
ids = list(por_id)


def _icono(a: dict) -> str:
    if a["fase"] == "evaluacion":
        return "🎯"
    clave = amo.clave_turno(cat, a["modulo"], a["fase"], a.get("orden"))
    r = amo.estado_rpd(cat, ins, est, a["id"], a["modulo"], clave, n)
    return "✅" if r["completo"] else ("🟡" if r["hay_algo"] else "⚪")


actual = st.session_state.get("est_sel") if st.session_state.get("est_sel") in ids else ids[0]


def _sync():
    st.session_state["est_sel"] = st.session_state["est_widget_r"]


sel = st.selectbox("Estudiante del turno (⚪ sin registro · 🟡 en curso · ✅ RPD completo)", ids, index=ids.index(actual),
                   key="est_widget_r", on_change=_sync,
                   format_func=lambda i: f"{_icono(por_id[i])} {por_id[i]['nombre']} · {ui.etiqueta_modulo(ins, por_id[i]['modulo'])}"
                                         f" · {ui.NOMBRE_FASE[por_id[i]['fase']]}")
st.session_state["est_sel"] = sel
a = por_id[sel]
modulo, fase, orden = a["modulo"], a["fase"], a.get("orden")
clave = amo.clave_turno(cat, modulo, fase, orden)
mod_amo = cat.modulo(modulo)
puesto = a["puesto_am"] if franja == "am" else a["puesto_pm"]
base = dict(fecha=iso, grupo=a["grupo"], n=a["n"], est_id=a["id"], modulo=modulo, instructor=sesion.instructor())
ui.hero(a["nombre"], f"{ins.nombre_modulo(modulo)} · {_rotulo(a, clave)} · {puesto}")


def _resumen_cobertura(est_) -> None:
    cob = amo.cobertura(cat, est_, a["id"], modulo)
    c1, c2, c3 = st.columns(3)
    c1.metric("Cobertura de AMO", f"{cob['pct']:.0f} %", f"meta {cob['meta_total']} %", delta_color="off")
    c2.metric("AMO críticas", f"{cob['pct_criticas']:.0f} %", f"meta {cob['meta_criticas']} %", delta_color="off")
    c3.metric("Brechas", len(cob["brechas"]))
    if cob["criticas_faltan"]:
        st.warning("AMO críticas sin R o S: " + ", ".join(cob["criticas_faltan"]), icon="⚠️")
    cuota = cob.get("cuota")
    if cuota and not cuota["cumple"]:
        st.info(f"Cuota PCS pendiente · AMO sin R o S: {len(cuota['falta_min'])} · críticas con menos de dos R o S: "
                f"{len(cuota['falta_criticas'])} · situacionales sin simular: {', '.join(cuota['falta_situacionales']) or '—'}")


if fase == "evaluacion":
    st.info("Este es un turno de **evaluación**: se registra en la pestaña **Evaluar**. Aquí se ve cuánto del mínimo común "
            "practicó el estudiante.", icon="🎯")
    _resumen_cobertura(est)
    st.page_link("views/evaluar.py", label="Ir a Evaluar", icon="🎯")
    st.stop()


# ── C. AMO ─────────────────────────────────────────────────────────────────────────────────────
def _cb_amo(k: str, amo_id: str) -> None:
    acciones.registrar_amo(ctx, amo_id=amo_id, estado=st.session_state.get(k), puesto=puesto, **base)


@st.fragment
def panel_amo():
    est_f = sesion.estado(ctx)
    prev = amo.previstas(cat, est_f, a["id"], modulo, clave, n)
    c = amo.cumplimiento_turno(cat, est_f, a["id"], modulo, clave, n, prev)
    hoy = est_f.amo_turno(a["id"], modulo, n)
    regs = est_f.amo_registros(a["id"], modulo)
    if modulo == "M6":
        st.caption(f"PCS · práctica {orden} de 14 · bloque {clave}. Una AMO que aún no tiene R o S se arrastra a las prácticas siguientes.")
    todas = st.toggle("Mostrar todas las AMO del módulo", key=f"amo_todas|{a['id']}|{n}")
    lista_amo = list(mod_amo.amo) if todas else prev
    ids_prev = {x.id for x in prev}
    if prev:
        st.progress(c["marcadas"] / len(prev), text=f"{c['marcadas']} de {len(prev)} AMO foco marcadas")
        if c["marcadas"] and c["sin_marcar"] == 0:
            if c["cumplido"]:
                st.success(f"Turno cumplido: {c['cubiertas']} de {c['previstas']} AMO foco en R o S"
                           f"{' (en P1 también cuenta O)' if amo.es_o_admitida(cat, clave) else ''}.", icon="✅")
            else:
                motivo = (f"críticas sin R o S: {', '.join(c['criticas_faltan'])}" if c["criticas_faltan"]
                          else f"{c['pct']:.0f} % de cobertura, el mínimo es {c['umbral']} %")
                st.warning(f"**Práctica con brecha** ({motivo}). No impide continuar: la brecha pasa al siguiente turno y a la "
                           f"Ficha de Avance.", icon="🟡")
    else:
        st.success("No quedan AMO foco pendientes para este estudiante en este turno.", icon="✅")
    with st.popover("ℹ️ Qué significa R · S · O · NP", width="stretch"):
        for k, v in cat.estados.items():
            st.markdown(f"**{k} · {v['nombre']}** — {v['ayuda']}")
    for x in lista_amo:
        k = f"amo|{a['id']}|{modulo}|{n}|{x.id}"
        if k not in st.session_state:
            st.session_state[k] = hoy.get(x.id)
        antes = ""
        prev_regs = {t: r for t, r in regs.get(x.id, {}).items() if t < n}
        if prev_regs:
            t_ult = max(prev_regs)
            antes = f" · <span class='peq'>antes: {prev_regs[t_ult]['estado']} (T{t_ult})</span>"
        arrastre = x.id in ids_prev and clave not in x.turnos
        marca = "<span class='crit'>⚠ CRÍTICA</span> " if x.critico else ""
        etiqueta = (" <span class='peq'>· arrastrada de un turno anterior</span>" if arrastre else "") + \
                   (" <span class='peq'>· situacional: se simula si no se presenta</span>" if x.situacional else "")
        pro = " <span class='peq'>· procedimiento PRO 17 00 por confirmar</span>" if x.pendiente_pro else ""
        col1, col2 = st.columns([7, 4], vertical_alignment="center")
        col1.markdown(f"<div class='ind-texto'>{marca}<b>{h(x.id)}</b> · {h(x.texto)}</div>"
                      f"<div class='peq peq-fin'>{h(x.evidencia)}{antes}{etiqueta}{pro}</div>", unsafe_allow_html=True)
        col2.segmented_control(x.id, list(ROT_ESTADO), key=k, format_func=ROT_ESTADO.get, on_change=_cb_amo, args=(k, x.id),
                               label_visibility="collapsed", width="stretch")
    b1, b2 = st.columns(2)
    if b1.button("📝 Observación del estudiante", width="stretch", key=f"obs_btn|{a['id']}|{n}"):
        dialogos.dialogo_observacion(ctx, a)
    if modulo == "M6":
        cuota = amo.cuota_pcs(cat, est_f, a["id"])
        b2.markdown(f"{'✅' if cuota['cumple'] else '🟡'} **Cuota PCS** · faltan {len(cuota['falta_min'])} AMO con R o S, "
                    f"{len(cuota['falta_criticas'])} críticas con 2 R o S")


# ── D. tres focos ──────────────────────────────────────────────────────────────────────────────
eval_id = f"{a['id']}|{modulo}|T{n}|P|1"
mod_ind = ins.modulos.get(modulo)


def _guardar_focos() -> None:
    k = f"focos|{a['id']}|{modulo}|{n}"
    sel_ = list(st.session_state.get(k) or [])
    if sel_ != sesion.estado(ctx).focos(a["id"], modulo, n):
        acciones.registrar_focos(ctx, indicadores=sel_, **base)


def _cb_marca(k: str, ind_id: str) -> None:
    acciones.registrar_marca(ctx, eval_id=eval_id, indicador=ind_id, nivel=st.session_state.get(k), **base)
    _guardar_focos()


@st.fragment
def panel_focos():
    if not mod_ind:
        st.info("La familiarización es formativa y no tiene indicadores de pauta: registre las AMO y la retroalimentación.")
        return
    est_f = sesion.estado(ctx)
    sug = amo.focos_sugeridos(cat, ins, est_f, a["id"], modulo, n)
    guard = est_f.focos(a["id"], modulo, n)
    kf = f"focos|{a['id']}|{modulo}|{n}"
    if kf not in st.session_state:
        st.session_state[kf] = guard or sug
    todos = {i.id: i for i in mod_ind.indicadores()}
    st.caption("Tres focos por práctica: un indicador **crítico** y dos de la competencia que el turno quiere reforzar. "
               "La tablet sugiere los de menor nivel anterior; puede cambiarlos.")
    st.multiselect("Indicadores foco (hasta 3)", list(todos), key=kf, placeholder="Elija hasta 3 indicadores", max_selections=int(cat.focos.get("cantidad", 3)),
                   format_func=lambda i: f"{'⚠ ' if todos[i].critico else ''}{i} · {todos[i].texto[:80]}", on_change=_guardar_focos)
    antes = amo.niveles_previos(est_f, a["id"], modulo, n)
    marcas = est_f.marcas(eval_id)
    with st.popover("ℹ️ Criterios de cada nivel", width="stretch"):
        for t, an in ins.escalas["anclas"].items():
            st.markdown(f"**{t.replace('_', ' ').capitalize()}**")
            for v in (3, 2, 1, 0):
                st.markdown(f"- **{v}** {an[v]}")
    for ind_id in st.session_state.get(kf, []):
        i = todos[ind_id]
        k = f"mk|{eval_id}|{ind_id}"
        if k not in st.session_state:
            st.session_state[k] = marcas.get(ind_id)
        ant = f" · <span class='peq'>antes: {antes[ind_id]}</span>" if ind_id in antes else ""
        marca = "<span class='crit'>⚠ CRÍTICO</span> " if i.critico else ""
        col1, col2 = st.columns([5, 6], vertical_alignment="center")
        col1.markdown(f"<div class='ind-texto'>{marca}{h(i.texto)}</div><div class='peq peq-fin'>{h(i.observa)}{ant}</div>",
                      unsafe_allow_html=True)
        col2.segmented_control(ind_id, [3, 2, 1, 0], key=k, format_func=ROT_NIVEL.get, on_change=_cb_marca, args=(k, ind_id),
                               label_visibility="collapsed", width="stretch")
    st.page_link("views/evaluar.py", label="Marcar otros indicadores del módulo (Evaluar)", icon="🎯")


# ── E. retroalimentación 1·1·1 ─────────────────────────────────────────────────────────────────
def _cb_pill(campo: str) -> None:
    ch = st.session_state.get(f"rf_chip_{campo}|{a['id']}|{n}")
    if ch and not str(st.session_state.get(f"rf_{campo}|{a['id']}|{n}", "")).strip():
        st.session_state[f"rf_{campo}|{a['id']}|{n}"] = ch
    _cb_retro()


def _cb_retro() -> None:
    g = lambda c: st.session_state.get(f"rf_{c}|{a['id']}|{n}", "")  # noqa: E731
    chips = [x for x in (st.session_state.get(f"rf_chip_fortaleza|{a['id']}|{n}"),
                         st.session_state.get(f"rf_chip_mejora|{a['id']}|{n}")) if x]
    acciones.registrar_retro(ctx, fortaleza=g("fortaleza"), mejora=g("mejora"), compromiso=g("compromiso"), chips=chips,
                             previo=st.session_state.get(f"rf_previo|{a['id']}|{n}") or "", **base)


@st.fragment
def panel_retro():
    est_f = sesion.estado(ctx)
    r0 = est_f.retro(a["id"], modulo, n) or {}
    for campo in ("fortaleza", "mejora", "compromiso"):
        st.session_state.setdefault(f"rf_{campo}|{a['id']}|{n}", r0.get(campo, ""))
    previos = sorted((t, (est_f.retro(a["id"], modulo, t) or {}).get("compromiso", "")) for t in range(1, n))
    previos = [(t, c) for t, c in previos if c]
    if previos:
        t_p, c_p = previos[-1]
        st.markdown(f"**Compromiso del turno anterior (T{t_p}):** {c_p}")
        st.session_state.setdefault(f"rf_previo|{a['id']}|{n}", r0.get("previo") or None)
        st.segmented_control("¿Lo cumplió?", ["Sí", "Parcial", "No"], key=f"rf_previo|{a['id']}|{n}", on_change=_cb_retro)
    st.caption("Retroalimentación **1·1·1**: una fortaleza, un aspecto a mejorar y un compromiso. Con un verbo observable: "
               "qué hizo, qué efecto tuvo, qué hará.")
    destacar = [d for c in (mod_ind.competencias if mod_ind else []) for d in c.destacar]
    mejorar = [m for c in (mod_ind.competencias if mod_ind else []) for m in c.mejorar]
    if destacar:
        st.pills("Frases predefinidas · fortaleza", destacar, key=f"rf_chip_fortaleza|{a['id']}|{n}", on_change=_cb_pill, args=("fortaleza",))
    st.text_area("🟢 Una fortaleza", key=f"rf_fortaleza|{a['id']}|{n}", height=80, on_change=_cb_retro,
                 placeholder="Qué hizo bien, concreto y qué efecto tuvo.")
    if mejorar:
        st.pills("Frases predefinidas · a mejorar", mejorar, key=f"rf_chip_mejora|{a['id']}|{n}", on_change=_cb_pill, args=("mejora",))
    st.text_area("🟡 Un aspecto a mejorar", key=f"rf_mejora|{a['id']}|{n}", height=80, on_change=_cb_retro,
                 placeholder="Qué conducta específica cambiar y por qué importa.")
    st.text_area("🔵 Un compromiso para el próximo turno", key=f"rf_compromiso|{a['id']}|{n}", height=80, on_change=_cb_retro,
                 placeholder="Qué hará distinto, con un verbo observable.")


# ── F. reflexión del estudiante ────────────────────────────────────────────────────────────────
def _cb_reflexion() -> None:
    g = lambda c: st.session_state.get(f"rx_{c}|{a['id']}|{n}", "")  # noqa: E731
    acciones.registrar_reflexion(ctx, bien=g("bien"), costo=g("costo"), distinto=g("distinto"),
                                 amo_sin_dominar=g("amo") or [], apoyo=g("apoyo"), confianza=g("confianza") or None, **base)


@st.fragment
def panel_reflexion():
    est_f = sesion.estado(ctx)
    r0 = est_f.reflexion(a["id"], modulo, n) or {}
    for campo, v in (("bien", ""), ("costo", ""), ("distinto", ""), ("apoyo", ""), ("amo", []), ("confianza", None)):
        st.session_state.setdefault(f"rx_{campo}|{a['id']}|{n}", r0.get({"amo": "amo_sin_dominar"}.get(campo, campo), v) or v)
    st.caption("La completa **el estudiante** en 5 minutos, al cierre del turno. No lleva nota: se valora su honestidad y utilidad, "
               "y alimenta el portafolio y el Informe EAET.")
    st.text_area("1. ¿Qué hice bien hoy? Describa una situación concreta.", key=f"rx_bien|{a['id']}|{n}", height=80, on_change=_cb_reflexion)
    st.text_area("2. ¿Qué me costó o en qué me equivoqué? ¿Qué creo que lo causó?", key=f"rx_costo|{a['id']}|{n}", height=80, on_change=_cb_reflexion)
    st.text_area("3. ¿Qué haré distinto en el próximo turno?", key=f"rx_distinto|{a['id']}|{n}", height=80, on_change=_cb_reflexion)
    ops = [x.id for x in mod_amo.amo]
    st.multiselect("4. ¿Qué AMO de este puesto siento que aún no domino?", ops, key=f"rx_amo|{a['id']}|{n}", on_change=_cb_reflexion,
                   placeholder="Elija las AMO",
                   format_func=lambda i: f"{i} · {mod_amo.por_id(i).texto[:70]}")
    st.text_area("5. ¿Qué apoyo necesito del instructor?", key=f"rx_apoyo|{a['id']}|{n}", height=70, on_change=_cb_reflexion)
    st.segmented_control("Nivel de confianza en el puesto", list(CONFIANZA), key=f"rx_confianza|{a['id']}|{n}", format_func=CONFIANZA.get,
                         on_change=_cb_reflexion, width="stretch")


# ── Resumen y entrega ──────────────────────────────────────────────────────────────────────────
@st.fragment
def panel_resumen():
    est_f = sesion.estado(ctx)
    r = amo.estado_rpd(cat, ins, est_f, a["id"], modulo, clave, n)
    p = r["partes"]
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(f"{'✅' if p['C'] else '⚪'} **C · AMO** {r['cumplimiento']['marcadas']}/{r['cumplimiento']['previstas']}")
    c2.markdown(f"{'✅' if p['D'] else '⚪'} **D · Focos** {r['focos_marcados']}/{len(r['focos'])}")
    c3.markdown(f"{'✅' if p['E'] else '⚪'} **E · Retroalimentación**")
    c4.markdown(f"{'✅' if p['F'] else '⚪'} **F · Reflexión**")
    if r["completo"]:
        st.success("RPD completo. Descárguelo para firmarlo con el estudiante y entregarle una copia para su portafolio.", icon="✅")
    else:
        st.info("Faltan partes del RPD. Debe quedar completo al cierre del turno o a más tardar dentro de las 24 horas siguientes.")
    html = informes.html_rpd(ins, cat, est_f, a, clave, n, iso, sesion.instructor(), puesto, ahora().strftime("%d-%m-%Y %H:%M"))
    st.download_button("⬇️ Descargar RPD (HTML para imprimir)", html.encode("utf-8"), file_name=f"RPD_{a['id']}_T{n}.html",
                       mime="text/html", width="stretch")
    _resumen_cobertura(est_f)


tC, tD, tE, tF, tR = st.tabs(["C · AMO", "D · Tres focos", "E · Retroalimentación 1·1·1", "F · Reflexión", "✅ Resumen"])
with tC:
    panel_amo()
with tD:
    panel_focos()
with tE:
    panel_retro()
with tF:
    panel_reflexion()
with tR:
    panel_resumen()
