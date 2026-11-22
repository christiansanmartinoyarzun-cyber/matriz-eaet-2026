"""Turno de hoy: quién está de turno, en qué puesto (08:00–16:00 y 16:00–20:00) y con qué estado (asistencia en un toque)."""
import streamlit as st

from eaet_tablet import acciones, dialogos, fechas as fx, hoja_vida, reglas, sesion, ui
from eaet_tablet.config import ahora
from eaet_tablet.turnos import franja_de

ctx = sesion.contexto()
ins, plan = ctx.ins, ctx.plan
fecha = sesion.fecha_actual(ctx)
iso = fecha.isoformat()
ui.aviso_fuera_de_calendario()

ubic = plan.turnos_de(fecha)
if len(ubic) > 1:
    g = st.segmented_control("Grupo", [u.grupo for u in ubic], default=ubic[0].grupo, format_func=lambda x: f"Grupo {x}",
                             key="grupo_sel")
tn = sesion.turno_actual(ctx)
if tn is None:
    ui.hero("Sin turno programado", fx.largo(fecha))
    sig = plan.siguiente(fecha)
    for g, u in sig.items():
        if u:
            st.write(f"**Grupo {g}** vuelve el {fx.largo(u.fecha)} (turno {u.n}).")
    st.stop()

grupo, n = tn
alumnos = plan.alumnos_del_turno(grupo, n)
est = sesion.estado(ctx)
otro = [u for g2, u in plan.siguiente(fecha.fromordinal(fecha.toordinal() + 1)).items() if g2 != grupo and u]
ui.hero(f"Grupo {grupo} · Turno {n} de {plan.n_turnos}",
        f"{fx.largo(fecha)} · 08:00–20:00 · {len(alumnos)} estudiantes en turno"
        + (f" · Grupo {otro[0].grupo} vuelve el {fx.corto(otro[0].fecha)}" if otro else ""))

# estado de asistencia inicial desde el almacén (una sola vez por sesión y fecha)
for a in alumnos:
    k = f"as|{iso}|{a['id']}"
    if k not in st.session_state:
        st.session_state[k] = est.asistencia(a["id"], iso)

ESTADOS = [e for e in ins.conductual["asistencia_estados"]]
ROTULO = {"presente": "✔ Presente", "atraso": "⏱ Atraso", "ausente": "✖ Ausente", "justificado": "📄 Justif.",
          "retirado": "↩ Retiro"}
NOMBRE_FRANJA = {"am": "☀️ 08:00–16:00", "pm": "🌙 16:00–20:00"}


def _cb_asistencia(key: str, a: dict) -> None:
    acciones.registrar_asistencia(ctx, fecha=iso, grupo=a["grupo"], n=a["n"], est_id=a["id"], modulo=a["modulo"],
                                  estado=st.session_state.get(key), instructor=sesion.instructor())


def _cb_todos(lista: list[dict]) -> None:
    for a in lista:
        k = f"as|{iso}|{a['id']}"
        if not st.session_state.get(k):
            st.session_state[k] = "presente"
            _cb_asistencia(k, a)


# franja inicial: la del reloj si se mira el día de hoy; si no, la mañana
_hoy = ahora()
franja_ini = franja_de(_hoy.time()) if fecha == _hoy.date() else "am"
c_f, c_v = st.columns([5, 7], vertical_alignment="bottom")
with c_f:
    franja = st.segmented_control("Franja horaria", ["am", "pm"], default=franja_ini, key=f"franja|{grupo}|{n}",
                                  format_func=NOMBRE_FRANJA.get, width="stretch") or franja_ini
with c_v:
    vista = st.segmented_control("Vista", ["📋 Asistencia", "📍 Mi puesto", "🗺️ Panorama"], default="📋 Asistencia",
                                 key="vista_turno", width="stretch") or "📋 Asistencia"
if n > 1 and franja == "pm":
    st.caption("A las 16:00 los estudiantes rotaron al puesto que se muestra aquí (el de la mañana aparece en gris en cada fila).")

_memo_regla: dict[str, dict] = {}


def regla(m: str, est_id: str | None = None) -> dict:
    k = f"{m}|{est_id if plan.modulo(m).get('evaluacion_desde') else ''}"
    if k not in _memo_regla:
        _memo_regla[k] = reglas.estado_regla_de_oro(plan, ins, est, grupo, m, est_id)
    return _memo_regla[k]


def _otra_franja(a: dict) -> str:
    if a["fase"] == "familiarizacion" or a["puesto_am"] == a["puesto_pm"]:
        return ""
    return f"→ 16:00: {a['puesto_pm']}" if franja == "am" else f"← 08:00: {a['puesto_am']}"


@st.fragment
def tablero_asistencia():
    cuenta_mod = {}
    for a in alumnos:
        cuenta_mod[a["modulo"]] = cuenta_mod.get(a["modulo"], 0) + 1
    mods = [m for m in plan.orden_modulos if m in cuenta_mod]
    filtro = st.segmented_control("Módulo", ["Todos", *mods], default=sesion.modulo_asignado() if sesion.modulo_asignado() in mods else "Todos", key="filtro_mod",
                                  format_func=lambda m: "Todos" if m == "Todos" else ui.etiqueta_modulo(ins, m, cuenta_mod[m])) or "Todos"
    cuentas = {e["clave"]: 0 for e in ESTADOS}
    sin = 0
    for a in alumnos:
        v = st.session_state.get(f"as|{iso}|{a['id']}")
        if v:
            cuentas[v] += 1
        else:
            sin += 1
    ui.kpis([("Presentes", cuentas["presente"]), ("Atrasos", cuentas["atraso"]), ("Ausentes", cuentas["ausente"]),
             ("Justificados", cuentas["justificado"]), ("Sin marcar", sin)])
    puestos = plan.puestos_del_turno(grupo, n, franja)
    for (m, puesto), lista in puestos.items():
        if filtro not in ("Todos", m):
            continue
        c1, c2 = st.columns([8, 3], vertical_alignment="center")
        c1.markdown(ui.banda(plan, ins, m, puesto if lista[0]["fase"] != "familiarizacion" else "", len(lista),
                             plan.tope_puesto(grupo, m, puesto)), unsafe_allow_html=True)
        c2.button("Todos presentes", key=f"tp|{iso}|{m}|{puesto}|{franja}", on_click=_cb_todos, args=(lista,),
                  width="stretch")
        for a in lista:
            k = f"as|{iso}|{a['id']}"
            col1, col2 = st.columns([4, 8], vertical_alignment="center")
            rot = _otra_franja(a)
            col1.markdown(f"<div class='nombre'>{a['nombre']}</div>{ui.chip_fase(a['fase'])}"
                          f"<span class='rot'>{rot}</span>", unsafe_allow_html=True)
            col2.segmented_control("Asistencia", [e["clave"] for e in ESTADOS], key=k, format_func=ROTULO.get,
                                   on_change=_cb_asistencia, args=(k, a), label_visibility="collapsed", width="stretch")


@st.fragment
def tarjetas_puesto():
    puestos = plan.puestos_del_turno(grupo, n, franja)
    cuenta_mod = {}
    for (m, _p), L in puestos.items():
        cuenta_mod[m] = cuenta_mod.get(m, 0) + len(L)
    mods = list(dict.fromkeys(m for (m, _p) in puestos))
    m = st.segmented_control("Módulo", mods, default=sesion.modulo_asignado() if sesion.modulo_asignado() in mods else mods[0], key="mod_sel",
                             format_func=lambda x: ui.etiqueta_modulo(ins, x, cuenta_mod[x])) or mods[0]
    ps = [p for (mm, p) in puestos if mm == m]
    p = "Todos"
    if len(ps) > 1:
        p = st.segmented_control("Puesto", ["Todos", *ps], default="Todos", key=f"puesto_sel_{m}|{franja}",
                                 format_func=lambda x: x if x == "Todos" else (x or "sin puesto")) or "Todos"
    lista = [a for (mm, pp), L in puestos.items() if mm == m and p in ("Todos", pp) for a in L]
    st.markdown(ui.banda(plan, ins, m, p if p != "Todos" else "", len(lista), None), unsafe_allow_html=True)
    for a in lista:
        with st.container(border=True):
            top1, top2 = st.columns([6, 3], vertical_alignment="center")
            ficha = hoja_vida.construir(ins, plan, est, a["id"], fecha)
            asis = st.session_state.get(f"as|{iso}|{a['id']}")
            bloqueo = False
            candado = ""
            if a["fase"] == "evaluacion":
                rg = regla(a["modulo"], a["id"])
                bloqueo = rg.get("bloqueado", False) and not reglas.excepcion_vigente(est, a["id"], a["modulo"])
                candado = '<span class="lock">🔒 Regla de oro</span>' if bloqueo else \
                    ('<span class="okc">✔ Regla de oro</span>' if rg.get("aplica") and rg.get("modo") == "grupo" else "")
            top1.markdown(f"<div class='nombre'>{a['nombre']}</div>{ui.chip_fase(a['fase'])}{candado}"
                          f"{ui.chip_semaforo(ficha['semaforo'])}<span class='peq'>{ROTULO.get(asis, 'Sin marcar')}</span>",
                          unsafe_allow_html=True)
            top2.markdown(f"<span class='peq'>{a['etiqueta']}</span>", unsafe_allow_html=True)
            b1, b2, b3, b4, b5 = st.columns(5)
            et = ("🔒 Evaluar" if bloqueo else "🎯 Evaluar") if a["fase"] == "evaluacion" else "🎯 Practicar"
            if b1.button(et, key=f"ev|{iso}|{a['id']}", width="stretch", type="secondary" if bloqueo else "primary"):
                if bloqueo:
                    dialogos.dialogo_regla_de_oro(ctx, a, regla(a["modulo"], a["id"]))
                else:
                    st.session_state["est_sel"] = a["id"]
                    st.switch_page("views/evaluar.py")
            if b2.button("🧭 Conducta", key=f"co|{iso}|{a['id']}", width="stretch"):
                st.session_state["est_sel"] = a["id"]
                st.switch_page("views/conducta.py")
            if b3.button("🌟", key=f"fe|{iso}|{a['id']}", width="stretch", help="Reconocimiento"):
                dialogos.dialogo_felicitacion(ctx, a)
            if b4.button("⚠️", key=f"in|{iso}|{a['id']}", width="stretch", help="Incidente"):
                dialogos.dialogo_incidente(ctx, a)
            if b5.button("📝", key=f"ob|{iso}|{a['id']}", width="stretch", help="Observación"):
                dialogos.dialogo_observacion(ctx, a)


@st.fragment
def panorama():
    res = plan.resumen_turno(grupo, n)
    ui.kpis([("Estudiantes en turno", len(alumnos)), ("Módulos activos", len(res)),
             ("Instructores necesarios", sum(r["instructores"] for r in res)),
             ("Evaluaciones hoy", sum(r["evaluan"] for r in res))])
    cols = st.columns(2)
    for i, r in enumerate(res):
        m = r["modulo"]
        rg_html = ""
        meta = plan.modulo(m)
        if meta.get("evaluaciones"):
            if meta.get("evaluacion_desde"):
                rg_html = f'<span class="peq">Evaluación PCS desde el turno PCS n.º {meta["evaluacion_desde"]} de cada estudiante.</span>'
            elif r["evaluan"]:
                rg = regla(m)
                rg_html = (f'<span class="lock">🔒 Regla de oro: faltan {len(rg["pendientes"])} estudiante(s) por completar prácticas</span>'
                           if rg["bloqueado"] else '<span class="okc">✔ Regla de oro cumplida: todo el grupo completó sus prácticas</span>')
            elif r["practican"]:
                rg_html = (f'<span class="peq">La evaluación se habilita cuando los {len(plan.estudiantes(grupo))} del grupo '
                           f'completen sus {meta["practicas"]} práctica(s) en este módulo.</span>')
        with cols[i % 2]:
            st.markdown(ui.tarjeta_modulo(plan, ins, grupo, r, rg_html), unsafe_allow_html=True)
    st.caption("Los topes por puesto vienen de la hoja INSTRUCTORES del Excel de programación; "
               "los aforos de módulo, de la hoja RESUMEN.")


if vista.startswith("📋"):
    tablero_asistencia()
elif vista.startswith("📍"):
    tarjetas_puesto()
else:
    panorama()
