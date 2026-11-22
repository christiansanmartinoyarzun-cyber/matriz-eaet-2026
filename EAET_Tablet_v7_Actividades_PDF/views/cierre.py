"""Cierre de turno: pendientes, informe inmediato y envío a Make (correo institucional + hoja de vida)."""
import streamlit as st
import base64
from functools import partial

from eaet_tablet import acciones, amo, hoja_vida, informes, pdf, sesion, transporte, ui
from eaet_tablet.config import AJUSTES, ahora
from eaet_tablet.eventos import Evento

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
est = sesion.estado(ctx)
nombres = {a["id"]: a["nombre"] for a in alumnos}

# ── datos del turno ─────────────────────────────────────────────────────────────────────────────
filas = [{**a, "estado": est.asistencia(a["id"], iso)} for a in alumnos]
fichas = {a["id"]: hoja_vida.construir(ins, plan, est, a["id"], fecha) for a in alumnos}
finales = [f for f in est.finales() if f["fecha"] == iso and f["grupo"] == grupo]
evals = [{"nombre": nombres.get(f["estudiante_id"], f["estudiante_id"]), **f} for f in finales]
mias = lambda lst: [{"nombre": nombres.get(r["estudiante_id"], r["estudiante_id"]), **r}
                    for r in lst if r["fecha"] == iso and r["grupo"] == grupo]
incs, fels, obs = (mias(est.registros(t)) for t in ("incidente", "felicitacion", "observacion"))
cuenta = lambda k: sum(1 for x in filas if x["estado"] == k)
sin_marcar = sum(1 for x in filas if not x["estado"])
presentes_ids = [x["id"] for x in filas if x["estado"] in ("presente", "atraso", "retirado")]
cond_dia = {(o["estudiante_id"]) for lst in (est.conductual(i) for i in presentes_ids) for o in lst if o["fecha"] == iso}
sin_confirmar = [i for i in presentes_ids if i not in cond_dia and not est.sin_novedad(i, iso)]
abiertas = []
for a in alumnos:
    if a["fase"] == "evaluacion" and a["modulo"] in ins.modulos and a["id"] in presentes_ids:
        if not any(f["estudiante_id"] == a["id"] and f["modulo"] == a["modulo"] and f["turno"] == n for f in finales):
            abiertas.append(a)
kpis = {"presentes": cuenta("presente"), "atrasos": cuenta("atraso"), "ausentes": cuenta("ausente"),
        "sin_marcar": sin_marcar, "evaluaciones": len(evals), "incidentes": len(incs), "felicitaciones": len(fels)}

cat_amo = amo.catalogo()
res_amo = amo.resumen_grupo(cat_amo, ins, plan, est, grupo, n, iso, set(presentes_ids))
bitacoras = est.bitacoras_de(iso, grupo)
mi_bitacora = est.bitacora(iso, grupo, sesion.instructor())
rpd_incompletos = res_amo["estudiantes"] - res_amo["rpd_completos"]
ui.hero(f"🏁 Cierre · Grupo {grupo} · Turno {n}", f"{iso} · {len(alumnos)} estudiantes")
ui.kpis(list(zip(["Presentes", "Atrasos", "Ausentes", "Sin marcar", "Evaluaciones", "Incidentes", "Reconocimientos"], kpis.values())))

st.markdown("#### Pendientes antes de cerrar")
p1, p2, p3, p4, p5 = st.columns(5)
p1.markdown(f"{'✅' if not sin_marcar else '⚠️'} **Asistencia:** {sin_marcar} sin marcar")
p2.markdown(f"{'✅' if not abiertas else '⚠️'} **Evaluaciones abiertas:** {len(abiertas)}")
p3.markdown(f"{'✅' if not sin_confirmar else 'ℹ️'} **Sin confirmación conductual:** {len(sin_confirmar)}")
p4.markdown(f"{'✅' if not rpd_incompletos else 'ℹ️'} **RPD incompletos:** {rpd_incompletos} de {res_amo['estudiantes']}")
p5.markdown(f"{'✅' if mi_bitacora else 'ℹ️'} **Mi bitácora:** {'guardada' if mi_bitacora else 'sin guardar'}")
if abiertas:
    st.caption("Evaluaciones sin cerrar: " + ", ".join(a["nombre"] for a in abiertas[:12]) + (" …" if len(abiertas) > 12 else ""))

def _cb_confirmar_todos():
    for i in sin_confirmar:
        a = next(x for x in alumnos if x["id"] == i)
        acciones.confirmar_sin_novedad(ctx, fecha=iso, grupo=grupo, n=n, est_id=i, modulo=a["modulo"], instructor=sesion.instructor())
    st.toast(f"{len(sin_confirmar)} estudiantes confirmados sin novedades")

st.button(f"✅ Confirmar «sin novedades» a los {len(sin_confirmar)} presentes sin observaciones", on_click=_cb_confirmar_todos,
          disabled=not sin_confirmar, width="stretch")

# ── Bitácora del instructor (Anexo B del manual) ────────────────────────────────────────────────────
mods_turno = sorted({a["modulo"] for a in alumnos if a["modulo"] in cat_amo.modulos},
                    key=lambda m: plan.orden_modulos.index(m) if m in plan.orden_modulos else 99)
with st.expander("📔 Bitácora del instructor (informe del turno)", expanded=not mi_bitacora):
    b0 = mi_bitacora or {}
    mis_mods = st.multiselect("Módulos / puestos que condujo", mods_turno, default=[m for m in b0.get("modulos", []) if m in mods_turno]
                              or ([sesion.modulo_asignado()] if sesion.modulo_asignado() in mods_turno else []),
                              format_func=lambda m: ui.etiqueta_modulo(ins, m), key="bit_mods", placeholder="Elija los módulos")
    r_mis = amo.resumen_grupo(cat_amo, ins, plan, est, grupo, n, iso, set(presentes_ids), set(mis_mods) or None)
    pct_txt = "" if r_mis["pct"] is None else f" ({r_mis['pct']:.0f} %, meta ≥ {cat_amo.reglas['cumplimiento_turno_pct']} %)"
    st.markdown(
        f"**Cobertura de AMO foco:** {r_mis['cubiertas']} de {r_mis['previstas']}{pct_txt} · "
        f"**RPD completos:** {r_mis['rpd_completos']} de {r_mis['estudiantes']} · "
        f"**Retroalimentación 1·1·1:** {r_mis['retro_completas']} de {r_mis['estudiantes']} · **Incidentes del día:** {len(incs)}")
    cA, cB = st.columns(2)
    briefing = cA.checkbox("Briefing de inicio realizado (15 min)", value=bool(b0.get("briefing")), key="bit_brief")
    cierre_ok = cB.checkbox("Cierre del turno realizado (30 min)", value=bool(b0.get("cierre")), key="bit_cierre")
    no_cub = st.text_area("AMO no cubiertas y motivo", value=b0.get("no_cubiertas", ""), key="bit_nocub", height=70)
    q1, q2 = st.columns(2)
    casos_prev = q1.number_input("Casos simulados previstos", min_value=0, max_value=30, value=int(b0.get("casos_previstos", 0)), key="bit_cp")
    casos_ejec = q2.number_input("Casos simulados ejecutados", min_value=0, max_value=30, value=int(b0.get("casos_ejecutados", 0)), key="bit_ce")
    casos_cuales = st.text_input("Cuáles casos (AMO que activaron)", value=b0.get("casos_cuales", ""), key="bit_cc")
    inc_info = st.text_input("Incidentes y alertas: a quién se informó", value=b0.get("incidentes_a_quien", ""), key="bit_inc")
    ids_turno = [a["id"] for a in alumnos]
    fmt = lambda i: nombres.get(i, i)  # noqa: E731
    dest = st.multiselect("Estudiantes destacados (reconocimiento)", ids_turno, default=[i for i in b0.get("destacados", []) if i in ids_turno],
                          max_selections=3, format_func=fmt, key="bit_dest", placeholder="Elija hasta 3")
    riesgo = st.multiselect("Estudiantes en riesgo (hasta 3)", ids_turno, default=[i for i in b0.get("riesgo", []) if i in ids_turno],
                            max_selections=3, format_func=fmt, key="bit_riesgo", placeholder="Elija hasta 3")
    riesgo_acc = st.text_input("Acción acordada con los estudiantes en riesgo", value=b0.get("riesgo_accion", ""), key="bit_racc")
    apoyo = st.text_area("Necesidades de apoyo (recursos, material, coordinación con el servicio)", value=b0.get("apoyo", ""), key="bit_apoyo", height=70)
    if st.button("💾 Guardar bitácora", width="stretch", key="bit_guardar"):
        acciones.registrar_bitacora(ctx, fecha=iso, grupo=grupo, n=n, instructor=sesion.instructor(), datos={
            "modulos": list(mis_mods), "briefing": briefing, "cierre": cierre_ok, "no_cubiertas": no_cub,
            "casos_previstos": int(casos_prev), "casos_ejecutados": int(casos_ejec), "casos_cuales": casos_cuales,
            "incidentes_a_quien": inc_info, "destacados": dest, "riesgo": riesgo, "riesgo_accion": riesgo_acc, "apoyo": apoyo,
            "auto": {k: r_mis[k] for k in ("estudiantes", "previstas", "cubiertas", "pct", "rpd_completos", "retro_completas")},
            "incidentes_dia": len(incs)})
        st.toast("Bitácora guardada")
        st.rerun()

html = informes.html_turno(ins, fecha=iso, grupo=grupo, n=n, n_total=plan.n_turnos, instructor=sesion.instructor(),
                           filas=filas, fichas=fichas, evaluaciones=evals, incidentes=incs, felicitaciones=fels,
                           observaciones=obs, kpis=kpis, generado=ahora().strftime("%d-%m-%Y %H:%M"),
                           amo_resumen=res_amo, bitacoras=bitacoras)
with st.expander("👁️ Vista previa del informe de cierre", expanded=False):
    # data: URL → iframe aislado (origen opaco): el HTML del informe no puede tocar la app
    st.iframe("data:text/html;base64," + base64.b64encode(html.encode("utf-8")).decode(), height=620)

gen_pdf = ahora().strftime("%d-%m-%Y %H:%M")
cat_pdf = amo.catalogo()
p1, p2 = st.columns(2)
p1.download_button("⬇️ RPD del grupo en este turno (PDF)", partial(pdf.pdf_grupo, ins, cat_pdf, plan, est, grupo, fecha, contenido="turno",
                                                                 n=n, generado=gen_pdf),
                   file_name=pdf.nombre_archivo(f"RPD_T{n}", f"G{grupo}", iso), mime="application/pdf", width="stretch", key="cierre_pdf_turno")
p2.download_button("⬇️ Avance del grupo (PDF)", partial(pdf.pdf_grupo, ins, cat_pdf, plan, est, grupo, fecha, contenido="resumen",
                                                       generado=gen_pdf),
                   file_name=pdf.nombre_archivo("avance", f"G{grupo}", iso), mime="application/pdf", width="stretch", key="cierre_pdf_avance")

yacerrado = est.cierre(grupo, iso)
if yacerrado:
    st.success(f"Turno cerrado por {yacerrado.get('instructor')} a las {yacerrado['ts'][11:16]}.", icon="🔒")

d1, d2 = st.columns(2)
d1.download_button("⬇️ Descargar informe (HTML)", html.encode("utf-8"), file_name=f"cierre_G{grupo}_{iso}.html",
                   mime="text/html", width="stretch")
con_pend = bool(sin_marcar or abiertas)
ok_cierre = True
if con_pend:
    ok_cierre = st.checkbox("Cerrar de todos modos (hay pendientes)", key="cerrar_con_pend")
if d2.button("🏁 Cerrar turno y enviar", type="primary", width="stretch", disabled=not ok_cierre):
    ev = Evento("cierre_turno", {"kpis": kpis, "pendientes": {"sin_marcar": sin_marcar, "evaluaciones_abiertas": len(abiertas)}},
                clave=f"cierre|{grupo}|{iso}", fecha=iso, grupo=grupo, turno=n, instructor=sesion.instructor())
    ctx.store.agregar(ev)
    snaps = [hoja_vida.fila_snapshot(ins, fichas[a["id"]], iso) for a in alumnos]
    extra = {"asunto": f"[EAET] Cierre de turno {iso} · Grupo {grupo} · Turno {n}", "destinatarios": AJUSTES.correos_cierre,
             "informe_html": html, "kpis": kpis, "grupo": grupo, "fecha": iso, "turno": n,
             "instructor": sesion.instructor(), "hoja_vida": snaps}
    with st.spinner("Enviando a Make…"):
        ok, det, filas_env = transporte.enviar_lote(ctx.store, tipo="cierre_turno", extra=extra)
    if ok:
        st.success(f"Enviado: {filas_env} filas al historial, {len(snaps)} hojas de vida y correo de cierre. ({det})", icon="📨")
    else:
        st.error(f"No se pudo enviar a Make ({det}). El cierre quedó guardado en el equipo y se reenviará: "
                 f"use «Admin → Conexión → Enviar respaldo» o vuelva a pulsar el botón.", icon="📡")
