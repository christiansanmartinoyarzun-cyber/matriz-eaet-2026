"""Hoja de vida digital: métricas acumuladas, evaluaciones, conducta y línea de tiempo por estudiante."""
from functools import partial

import pandas as pd
import streamlit as st

from eaet_tablet import acciones, amo, dialogos, hoja_vida, informes, pdf, sesion, ui
from eaet_tablet.config import ahora

ctx = sesion.contexto()
ins, plan = ctx.ins, ctx.plan
fecha = sesion.fecha_actual(ctx)
iso = fecha.isoformat()
est = sesion.estado(ctx)
todos = plan.estudiantes()
ids = [e["id"] for e in todos]

actual = st.session_state.get("est_sel") if st.session_state.get("est_sel") in ids else ids[0]
def _sync():
    st.session_state["est_sel"] = st.session_state["est_widget_h"]
c1, c2 = st.columns([3, 1])
grupo_f = c2.segmented_control("Grupo", ["Todos", *plan.grupos], default="Todos", key="hv_grupo",
                               format_func=lambda g: g if g == "Todos" else f"G{g}") or "Todos"
lista = [e["id"] for e in todos if grupo_f in ("Todos", e["grupo"])]
if actual not in lista:
    actual = lista[0]
sel = c1.selectbox("Estudiante (escriba para buscar)", lista, index=lista.index(actual), key="est_widget_h", on_change=_sync,
                   format_func=lambda i: f"{plan.estudiante(i)['nombre']} · G{plan.estudiante(i)['grupo']}")
st.session_state["est_sel"] = sel

f = hoja_vida.construir(ins, plan, est, sel, fecha)
a, cd, nf = f["asistencia"], f["conductual"], f["nota_final"]
ui.hero(f["nombre"], f"{f['seccion']} · Grupo {f['grupo']} · {ui.TXT_SEM[f['semaforo']]}")
nota_txt = lambda x: "—" if x is None else f"{x:.1f}"
ui.kpis([("Asistencia", "—" if a["pct"] is None else f"{a['pct']:.0f}%"), ("Atrasos", a["atrasos"]),
         ("Turnos cumplidos", f"{f['turnos_asistidos']}/{f['turnos_total']}"), ("Reconocimientos", len(f["felicitaciones"])),
         ("Incidentes", len(f["incidentes"])), ("Conducta (prov.)", nota_txt(cd["nota"])),
         ("Nota final proyectada", nota_txt(nf["nota"]))])
if f["alertas"]:
    st.warning("**Alertas:** " + " · ".join(f["alertas"]), icon="🚦" if f["semaforo"] == "amarillo" else "🛑")
if nf["peso_cubierto"]:
    st.caption(f"La nota final proyectada considera el {nf['peso_cubierto']} % del peso evaluado hasta ahora. "
               f"Pendientes: {', '.join(nf['pendientes']) or 'ninguno'}.")

asig = plan.asignacion(sel, fecha)
q1, q2, q3, q4, q5 = st.columns(5)
if q1.button("🌟 Reconocimiento", width="stretch"): dialogos.dialogo_felicitacion(ctx, asig)
if q2.button("⚠️ Incidente", width="stretch"): dialogos.dialogo_incidente(ctx, asig)
if q3.button("📝 Observación", width="stretch"): dialogos.dialogo_observacion(ctx, asig)
linea = hoja_vida.linea_de_tiempo(ins, est, sel)
q4.download_button("⬇️ Ficha (HTML)", informes.html_ficha(ins, f, linea, ahora().strftime("%d-%m-%Y %H:%M")).encode("utf-8"),
                   file_name=f"hoja_de_vida_{sel}.html", mime="text/html", width="stretch")
q5.download_button("⬇️ Carpeta (PDF)", partial(pdf.pdf_estudiante, ins, amo.catalogo(), plan, est, sel, fecha,
                                              generado=ahora().strftime("%d-%m-%Y %H:%M")),
                   file_name=pdf.nombre_archivo("carpeta", plan.estudiante(sel)["nombre"], iso), mime="application/pdf",
                   width="stretch", type="primary", key=f"hv_pdf|{sel}")

t1, t2, t3, t4, t5, t6 = st.tabs(["📊 Resumen", "🎯 Evaluaciones", "🧭 Conducta", "🕒 Línea de tiempo", "📅 Asistencia",
                                  "🧩 AMO y avance"])
with t1:
    filas = []
    for m, v in f["por_modulo"].items():
        if m == "M1":
            continue
        filas.append({"Módulo": ins.nombre_modulo(m, True), "Peso": f"{ins.escalas['pesos_nota_final'][m]} %",
                      "Prácticas": f"{v['practicas_asistidas']}/{v['practicas_total']}",
                      "Logro en práctica": None if v["practica_pct"] is None else round(v["practica_pct"] * 100),
                      "Nota": v["nota"], "Resultado": "—" if v["aprobado"] is None else ("Aprobado" if v["aprobado"] else "No aprobado")})
    filas.append({"Módulo": "Conductual (prov.)", "Peso": f"{ins.escalas['pesos_nota_final']['CONDUCTUAL']} %", "Prácticas": "",
                  "Logro en práctica": None, "Nota": cd["nota"], "Resultado": "—"})
    filas.append({"Módulo": "Informe EAET", "Peso": f"{ins.escalas['pesos_nota_final']['INFORME']} %", "Prácticas": "",
                  "Logro en práctica": None, "Nota": f["nota_informe"], "Resultado": "—"})
    df_res = pd.DataFrame(filas)
    df_res["Logro en práctica"] = pd.to_numeric(df_res["Logro en práctica"], errors="coerce")
    df_res["Nota"] = df_res["Nota"].map(lambda x: "—" if x is None or pd.isna(x) else f"{float(x):.1f}")
    st.dataframe(df_res, hide_index=True, width="stretch",
                 column_config={"Logro en práctica": st.column_config.ProgressColumn("Logro en práctica", min_value=0, max_value=100, format="%d%%")})
with t2:
    fin = est.finales(sel)
    if not fin:
        st.info("Aún no hay evaluaciones cerradas.")
    for x in reversed(fin):
        with st.expander(f"{ins.nombre_modulo(x['modulo'], True)} · {x['fecha']} · nota {nota_txt(x.get('nota'))} · "
                         f"{'Aprobado' if x.get('aprobado') else 'No aprobado'}"):
            for pc in x["por_competencia"]:
                if pc["pct"] is not None:
                    st.progress(pc["pct"], text=f"{pc['nombre']} · {pc['pct']:.0%}")
            if x.get("criticos_en_cero"):
                st.error("Crítico en 0: " + "; ".join(ins.indicador(i).texto for i in x["criticos_en_cero"]))
            st.caption(x.get("resumen", ""))
            if x.get("chips") or x.get("texto"):
                st.write("; ".join(x.get("chips", [])) + (f" — {x['texto']}" if x.get("texto") else ""))
with t3:
    filas = []
    por_c = cd["por_conducta"]
    for d in ins.dimensiones:
        for c in d.conductas:
            v = por_c[c.id]
            filas.append({"Dimensión": d.nombre, "Conducta": c.texto, "Anexo B": v["criterio"],
                          "Obs. explícitas": v["n_expl"], "En desarrollo": v["n_ed"], "No logrado": v["n_nl"]})
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
    st.caption(f"Asistencia: {'—' if a['pct'] is None else f'{a['pct']:.0f}%'} (puntaje {a['puntaje_asistencia']}) · "
               f"Atrasos: {a['atrasos']} (puntaje {a['puntaje_atrasos']}). Nota conductual provisoria: {nota_txt(cd['nota'])}.")
with t4:
    if not linea:
        st.info("Sin registros todavía.")
    for x in linea[:80]:
        st.markdown(f"{x['icono']} **{x['fecha']}** — {x['texto']}  <span class='peq'>{x.get('instructor') or ''}</span>", unsafe_allow_html=True)
with t5:
    reg = est.asistencias_de(sel)
    ROT = {"presente": "Presente", "atraso": "Atraso", "ausente": "Ausente", "justificado": "Justificado", "retirado": "Retiro anticipado"}
    filas = []
    for n_, fch, t in plan.turnos_programados(sel, plan.rango()[1]):
        filas.append({"Turno": n_, "Fecha": fch.isoformat(), "Módulo": ins.nombre_modulo(t["modulo"], True),
                      "Fase": ui.NOMBRE_FASE[t["fase"]], "Puesto": t.get("puesto", ""),
                      "Asistencia": ROT.get(reg.get(fch.isoformat()), "—" if fch >= fecha else "Sin registro")})
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
with t6:
    cat = amo.catalogo()
    e_sel = plan.estudiante(sel)
    st.caption("Cobertura de las actividades mínimas obligatorias (R o S ÷ AMO del módulo; meta del manual: 100 % en críticas y "
               f"{cat.reglas['cobertura_meta_total_pct']} % en el total antes de evaluar) y Ficha de Avance de cada módulo.")
    ESTADO_TXT = {"R": "R · Realizada", "S": "S · Simulada", "O": "O · Observada", "NP": "NP · No se presentó"}
    actuales = {t["modulo"] for n_, _f, t in plan.turnos_programados(sel, fecha)}
    for m in cat.modulos:
        cob = f["amo"][m]
        titulo = (f"{ui.etiqueta_modulo(ins, m)} · cobertura {cob['pct']:.0f} % · críticas {cob['pct_criticas']:.0f} %"
                  f"{' · ⚠ críticas pendientes' if cob['registradas'] and cob['criticas_faltan'] else ''}")
        with st.expander(titulo, expanded=bool(cob["registradas"]) and m in actuales and cob["pct"] < 100):
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Cobertura de AMO", f"{cob['pct']:.0f} %", f"meta {cob['meta_total']} %", delta_color="off")
            k2.metric("AMO críticas", f"{cob['pct_criticas']:.0f} %", f"meta {cob['meta_criticas']} %", delta_color="off")
            k3.metric("AMO con registro", f"{cob['registradas']}/{cob['total']}")
            k4.metric("Brechas", len(cob["brechas"]))
            regs = est.amo_registros(sel, m)
            filas = []
            for x in cat.modulo(m).amo:
                hist = ", ".join(f"T{t}:{r['estado']}" for t, r in sorted(regs.get(x.id, {}).items()))
                filas.append({"Código": x.id, "Crítica": "⚠" if x.critico else "", "Actividad": x.texto,
                              "Estado": ESTADO_TXT.get(cob["estados"].get(x.id), "—"), "Historial": hist})
            st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch", height=min(420, 38 + 35 * len(filas)))
            if m == "M1" or m not in ins.modulos:
                continue
            fa = amo.ficha_avance(cat, ins, est, sel, m)
            st.markdown("**Ficha de Avance**")
            if fa["n_practicas"]:
                cc = pd.DataFrame([{"Competencia": c["nombre"],
                                    "Primera práctica": None if c["p_inicial"] is None else round(c["p_inicial"], 1),
                                    "Última práctica": None if c["p_ultima"] is None else round(c["p_ultima"], 1)}
                                   for c in fa["competencias"]])
                st.dataframe(cc, hide_index=True, width="stretch")
                if fa["tendencias"]:
                    sube = sum(1 for t in fa["tendencias"] if t["tendencia"] == "mejora")
                    baja = sum(1 for t in fa["tendencias"] if t["tendencia"] == "retroceso")
                    st.caption(f"Tendencia entre la primera y la última práctica: {sube} indicador(es) mejoran, {baja} retroceden.")
                if fa["criticos_alerta"]:
                    st.warning("Críticos en nivel 0 o 1: " + "; ".join(f"{c['id']} (nivel {c['nivel']})" for c in fa["criticos_alerta"]))
                if fa["compromisos"]:
                    st.markdown("Compromisos de mejora: " + " · ".join(f"T{t}: {c}" for t, c in fa["compromisos"]))
            else:
                st.info("Aún no hay marcas de indicadores en prácticas de este módulo.")
            g = fa["guardada"] or {}
            opciones = list(amo.RECOMENDACIONES)
            r1, r2 = st.columns([3, 5])
            reco = r1.segmented_control("Recomendación del instructor", opciones, default=g.get("recomendacion") or fa["sugerida"],
                                        key=f"reco|{sel}|{m}", format_func=amo.RECOMENDACIONES.get, width="stretch") or fa["sugerida"]
            tareas = r2.text_area("Tareas de refuerzo antes de la evaluación", value=g.get("tareas", ""), key=f"reco_t|{sel}|{m}", height=80)
            if not g:
                st.caption(f"Sugerida por la tablet: **{amo.RECOMENDACIONES[fa['sugerida']]}** (según cobertura y críticos). La decide el instructor.")
            b1, b2 = st.columns(2)
            if b1.button("💾 Guardar recomendación", key=f"reco_b|{sel}|{m}", width="stretch"):
                acciones.registrar_ficha_reco(ctx, fecha=iso, grupo=e_sel["grupo"], n=plan.turno_hasta(e_sel["grupo"], fecha), est_id=sel,
                                              modulo=m, recomendacion=reco, tareas=tareas, instructor=sesion.instructor())
                st.toast("Recomendación guardada")
            b2.download_button("⬇️ Ficha de Avance (HTML)", informes.html_ficha_avance(ins, cat, e_sel, m, fa, ahora().strftime("%d-%m-%Y %H:%M")).encode("utf-8"),
                               file_name=f"ficha_avance_{sel}_{m}.html", mime="text/html", width="stretch", key=f"fa_dl|{sel}|{m}")
