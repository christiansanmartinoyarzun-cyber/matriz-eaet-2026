"""Administración: conexión con Make, respaldo/restauración, avance general, instrumentos, notas manuales y calendario."""
import io
import json
import zipfile

import pandas as pd
import streamlit as st
import yaml

from eaet_tablet import acciones, amo, auth, demo, fechas as fx, hoja_vida, sesion, transporte, ui, usuarios
from eaet_tablet.config import AJUSTES, DIR_INSTRUMENTOS, ahora
from eaet_tablet.eventos import Evento

if not sesion.es_jefatura():
    st.error("Esta sección es solo para jefatura.")
    st.stop()

ctx = sesion.contexto()
ins, plan = ctx.ins, ctx.plan
fecha = sesion.fecha_actual(ctx)
est = sesion.estado(ctx)

t1, t2, t3, t4, t5, t6, t7, t8, t9 = st.tabs(["📡 Conexión", "💾 Respaldo", "📈 Avance", "📐 Instrumentos", "📝 Informe EAET",
                                              "🗓️ Calendario", "📑 Programación", "👥 Instructores", "🧪 Modo prueba"])

with t1:
    cnt = ctx.store.contar()
    ui.kpis([("Eventos guardados", cnt["total"]), ("Sin respaldar en Make", cnt["sin_enviar"]),
             ("Webhook", "configurado" if AJUSTES.webhook_url else "NO"), ("PIN maestro", "activo" if AJUSTES.pin else "sin PIN")])
    st.markdown("**Correos de cierre:** " + (AJUSTES.correos_cierre or "— (configure CORREOS_CIERRE en los secretos)"))
    c1, c2, c3 = st.columns(3)
    if c1.button("🧪 Enviar evento de prueba", width="stretch"):
        ok, det = transporte.publicar({"tipo": "prueba", "mensaje": "Prueba desde EAET-Tablet", "instructor": sesion.instructor()})
        (st.success if ok else st.error)(f"{'Recibido por Make' if ok else 'No se pudo enviar'} ({det})")
    if c2.button("🔁 Reenviar evaluaciones/incidentes pendientes", width="stretch"):
        st.info(f"Reenviados: {transporte.reenviar_pendientes_inmediatos(ctx.store)}")
    if c3.button("☁️ Enviar respaldo completo ahora", width="stretch"):
        ok, det, nfilas = transporte.enviar_lote(ctx.store, tipo="respaldo", extra={"instructor": sesion.instructor()})
        (st.success if ok else st.error)(f"{nfilas} filas ({det})")
    with st.expander("🛟 Recuperación: reenviar TODO el historial a Make"):
        st.caption("Úselo solo si Make falló (p. ej. escenario apagado o error de Google Sheets) y faltan filas en la planilla. "
                   "Puede duplicar filas en «eventos»; la restauración ignora los repetidos.")
        if st.checkbox("Entiendo que se reenviará todo", key="conf_reenvio") and st.button("♻️ Reenviar todo ahora", disabled=not AJUSTES.webhook_url):
            ok, det, nfilas = transporte.reenviar_todo(ctx.store, sesion.instructor())
            (st.success if ok else st.error)(f"{nfilas} filas ({det})")
    auto = AJUSTES.auto_respaldo_min
    st.caption("El respaldo envía lo que aún no está en Google Sheets. Las evaluaciones y los incidentes salen solos al instante; "
               "la asistencia, las marcas y las observaciones salen al cerrar el turno"
               + (f" y, como red de seguridad, cada {auto} min mientras la app esté en uso." if auto and AJUSTES.webhook_url else "."))

with t2:
    df = ctx.store.dataframe()
    filas, _ = transporte.compactar(df) if len(df) else ([], [])
    csv = pd.DataFrame([f.a_fila() for f in filas]).to_csv(index=False).encode("utf-8-sig") if filas else b""
    s1, s2 = st.columns(2)
    s1.download_button("⬇️ Descargar todos los eventos (CSV)", csv, file_name=f"eaet_eventos_{ahora():%Y%m%d_%H%M}.csv",
                       mime="text/csv", disabled=not filas, width="stretch")
    if ctx.store.ruta.exists():
        s2.download_button("⬇️ Descargar base de datos (SQLite)", ctx.store.ruta.read_bytes(),
                           file_name=f"eaet_{ahora():%Y%m%d_%H%M}.sqlite", width="stretch")
    st.markdown("**Restaurar** (si la app se reinició y perdió los datos)")
    sub = st.file_uploader("CSV de eventos (de la pestaña «eventos» de Google Sheets o de la descarga)", type="csv")
    if sub is not None and st.button("Restaurar desde el archivo", type="primary"):
        try:
            r = transporte.restaurar_desde_csv(ctx.store, sub.getvalue())
            st.success(f"{r['eventos_nuevos']} eventos nuevos restaurados de {r['filas']} filas.")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
    if AJUSTES.restaurar_url and st.button("Restaurar desde la URL publicada de Google Sheets"):
        try:
            r = transporte.restaurar_desde_url(ctx.store, AJUSTES.restaurar_url)
            st.success(f"{r['eventos_nuevos']} eventos nuevos restaurados.")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))

with t3:
    st.caption(f"Avance a la fecha operativa ({fecha.isoformat()}). Se calcula desde los eventos registrados.")
    rows, sem = [], {"rojo": 0, "amarillo": 0, "verde": 0}
    rojos = []
    for e in plan.estudiantes():
        f = hoja_vida.construir(ins, plan, est, e["id"], fecha)
        sem[f["semaforo"]] += 1
        if f["semaforo"] == "rojo":
            rojos.append((e["nombre"], "; ".join(f["alertas_rojas"])))
        fila = {"Estudiante": e["nombre"], "Grupo": e["grupo"], "Asist. %": f["asistencia"]["pct"], "Atrasos": f["asistencia"]["atrasos"],
                "Sem.": f["semaforo"]}
        for m in ins.modulos:
            fila[m] = f["notas"].get(m, {}).get("nota")
        fila["Cond."] = f["conductual"]["nota"]
        fila["Final proy."] = f["nota_final"]["nota"]
        rows.append(fila)
    ui.kpis([("Sin alertas", sem["verde"]), ("Seguimiento", sem["amarillo"]), ("Atención", sem["rojo"])])
    d = pd.DataFrame(rows)
    ev_por_mod = {m: int(d[m].notna().sum()) for m in ins.modulos}
    st.markdown("**Evaluaciones cerradas por módulo:** " + " · ".join(f"{ins.nombre_modulo(m, True)} {v}/{len(d)}" for m, v in ev_por_mod.items()))
    st.dataframe(d, hide_index=True, width="stretch",
                 column_config={"Asist. %": st.column_config.NumberColumn(format="%.0f"),
                                **{m: st.column_config.NumberColumn(format="%.1f") for m in [*ins.modulos, "Cond.", "Final proy."]}})
    if rojos:
        st.markdown("**Requieren atención:**")
        for nom, mot in rojos[:30]:
            st.markdown(f"- 🔴 **{nom}** — {mot}")

    # ── Tablero de avance (Manual EAET, cap. 7): cobertura de AMO e indicadores de gestión del instructor ─────────────────
    st.markdown("---")
    st.markdown("### 🧩 Tablero · cobertura de AMO por módulo y grupo")
    cat_amo = amo.catalogo()
    tb = amo.tablero(cat_amo, ins, plan, est)
    df_tb = pd.DataFrame([{"Grupo": r["grupo"], "Módulo": ins.nombre_modulo(r["modulo"], True),
                           "Con AMO registradas": f"{r['con_registro']}/{r['estudiantes']}",
                           "Cobertura media %": r["pct"], "Críticas media %": r["pct_criticas"],
                           "Cumplen la meta": r["cumplen"], "Con críticas sin R o S": r["con_criticas_faltantes"]} for r in tb])
    st.caption(f"Meta antes de evaluar: {cat_amo.reglas['cobertura_meta_criticas_pct']} % en críticas y "
               f"{cat_amo.reglas['cobertura_meta_total_pct']} % en el total. Promedio de los estudiantes que ya tienen AMO registradas.")
    st.dataframe(df_tb, hide_index=True, width="stretch",
                 column_config={"Cobertura media %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
                                "Críticas media %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%")})
    st.markdown("### 👩‍🏫 Trabajo del instructor · últimos 7 días")
    st.caption("Indicadores de gestión del proceso de enseñanza (apoyo al instructor, no sanción). Metas propuestas: cobertura de AMO "
               f"≥ {cat_amo.reglas['cumplimiento_turno_pct']} % por turno; RPD y retroalimentación 1·1·1 al 100 %; briefing y cierre registrados.")
    from datetime import timedelta
    gest = []
    for k_ in range(7):
        d_ = fecha - timedelta(days=k_)
        for u in plan.turnos_de(d_):
            iso_ = d_.isoformat()
            pres = {a_["id"] for a_ in plan.alumnos_del_turno(u.grupo, u.n) if est.asistencia(a_["id"], iso_) in ("presente", "atraso", "retirado")}
            r_ = amo.resumen_grupo(cat_amo, ins, plan, est, u.grupo, u.n, iso_, pres)
            if not r_["estudiantes"]:
                continue
            bits = est.bitacoras_de(iso_, u.grupo)
            gest.append({"Fecha": iso_, "Grupo": u.grupo, "Turno": u.n, "Estudiantes en práctica": r_["estudiantes"],
                         "AMO foco cubiertas %": r_["pct"], "RPD completos %": 100 * r_["rpd_completos"] / r_["estudiantes"],
                         "Retroalimentación %": 100 * r_["retro_completas"] / r_["estudiantes"],
                         "Bitácoras": len(bits), "Briefing y cierre": sum(1 for b in bits if b.get("briefing") and b.get("cierre"))})
    if gest:
        st.dataframe(pd.DataFrame(gest), hide_index=True, width="stretch",
                     column_config={c_: st.column_config.NumberColumn(format="%.0f") for c_ in ("AMO foco cubiertas %", "RPD completos %", "Retroalimentación %")})
    else:
        st.info("Aún no hay turnos de práctica con asistencia registrada en los últimos 7 días.")

with t4:
    m = st.selectbox("Módulo", list(ins.modulos), format_func=lambda x: f"{x} · {ins.nombre_modulo(x)}")
    mod = ins.modulos[m]
    st.markdown(f"**Origen:** {mod.pauta_origen}  \n**Estado:** {'🛠️ BORRADOR' if mod.borrador else 'vigente'}")
    rows = [{"Competencia": c.nombre, "Indicador": i.id, "Qué se observa": i.texto, "Tipo": i.tipo, "Crítico": "⚠" if i.critico else "",
             "Situacional": "sí" if i.situacional else "", "Pauta anterior": ", ".join(i.origen) or ("NUEVO" if i.nuevo else "—")}
            for c in mod.competencias for i in c.indicadores]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if mod.migrados:
        st.info("Migrado a la pauta conductual: " + "; ".join(f"{x['origen']} → {x['destino']}" for x in mod.migrados))
    for nota in mod.notas_diseno:
        st.caption("• " + nota)
    p = DIR_INSTRUMENTOS / "modulos" / f"{m}.yaml"
    if p.exists():
        st.download_button("⬇️ Descargar YAML del módulo", p.read_bytes(), file_name=p.name, mime="text/yaml")
    st.markdown("**Pauta conductual** (14 conductas · 5 dimensiones)")
    rows = [{"Dimensión": d.nombre, "Conducta": c.texto, "Logrado": c.anclas["L"], "En desarrollo": c.anclas["ED"], "No logrado": c.anclas["NL"]}
            for d in ins.dimensiones for c in d.conductas]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

with t5:
    st.caption("Nota del Informe EAET (Evaluación N°9 · 20 %), ingresada por el docente a cargo. Escala 1,0–7,0.")
    base = pd.DataFrame([{"id": e["id"], "Estudiante": e["nombre"], "Grupo": e["grupo"], "Nota informe": est.nota_manual(e["id"], "INFORME")}
                         for e in plan.estudiantes()])
    ed = st.data_editor(base, hide_index=True, width="stretch", disabled=["id", "Estudiante", "Grupo"], key="ed_informe",
                        column_config={"Nota informe": st.column_config.NumberColumn(min_value=1.0, max_value=7.0, step=0.1, format="%.1f")})
    if st.button("Guardar notas del informe", type="primary"):
        n = 0
        for a, b in zip(base.to_dict("records"), ed.to_dict("records")):
            va, vb = a["Nota informe"], b["Nota informe"]
            if pd.notna(vb) and (pd.isna(va) or float(va) != float(vb)):
                acciones.registrar_nota_manual(ctx, est_id=a["id"], componente="INFORME", valor=float(vb), instructor=sesion.instructor())
                n += 1
        st.success(f"{n} nota(s) guardada(s).")

with t6:
    for g in plan.grupos:
        st.markdown(f"**Grupo {g}** — {len(plan.estudiantes(g))} estudiantes")
        rows = [{"Turno": k, "Fecha": fx.largo(f), "Hoy": "◀" if f == fecha else ""} for k, f in enumerate(plan.fechas(g), start=1)]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=260)


with t7:
    o = plan.origen
    st.markdown("El plan de la tablet sale del **Excel de programación**. Aquí se ve de dónde viene, qué se verificó y la dotación por módulo.")
    ui.kpis([("Archivo", o.get("archivo", "—")), ("Estudiantes", " + ".join(str(v) for v in (o.get("estudiantes") or {}).values()) or "—"),
             ("Turnos por grupo", plan.n_turnos), ("Instructores por día", sum(plan.instructores(m) for m in plan.meta))])
    st.caption(f"Generado el {o.get('generado', '—')} · huella {o.get('sha256', '—')}")
    ver = o.get("verificaciones", [])
    if ver:
        st.markdown("**Verificaciones hechas al importar el Excel**")
        st.dataframe(pd.DataFrame([{"Regla": v["regla"], "Resultado": "✔ CUMPLE" if v["ok"] else ("⚠ AVISO" if v["nivel"] == "aviso" else "✖ FALLA"),
                                    "Detalle": v["detalle"]} for v in ver]), hide_index=True, width="stretch")
    st.markdown("**Módulos, aforos y dotación**")
    filas = []
    for m in plan.orden_modulos:
        d = plan.modulo(m)
        filas.append({"Módulo": f"{ui.EMOJI_MOD.get(m, '')} {d.get('nombre', m)}", "Estructura": (
            "Familiarización" if m == "M1" else f"{d['practicas']} práctica(s) + {d['evaluaciones']} evaluación"
            + (f" (evaluación desde el turno {d['evaluacion_desde']})" if d.get("evaluacion_desde") else "")),
            "Aforo G1": (d.get("aforo") or {}).get("1"), "Aforo G2": (d.get("aforo") or {}).get("2"),
            "Instructores": d.get("instructores"), "Distribución": d.get("distribucion", "")})
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
    st.markdown("**Probar un Excel nuevo** (solo verifica; no cambia el plan en uso)")
    up = st.file_uploader("PROGRAMACION_EAET_*.xlsx", type=["xlsx"], key="up_prog")
    if up is not None:
        import tempfile
        from pathlib import Path

        from eaet_tablet import programacion
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "prog.xlsx"
            ruta.write_bytes(up.getvalue())
            try:
                nuevo, inf = programacion.importar(ruta)
            except Exception as e:  # noqa: BLE001
                st.error(f"No se pudo leer el archivo: {e}")
                nuevo, inf = None, None
        if inf is not None:
            (st.success if not inf.errores else st.error)(
                f"{len(inf.items)} comprobaciones · {inf.errores} con error · {inf.avisos} aviso(s)")
            st.dataframe(pd.DataFrame([{"Regla": i["regla"], "Resultado": "✔" if i["ok"] else "✖", "Detalle": i["detalle"],
                                        "Ejemplos": " | ".join(i["ejemplos"][:3])} for i in inf.items]), hide_index=True, width="stretch")
            if nuevo:
                st.download_button("⬇️ Descargar plan.json nuevo", json.dumps(nuevo, ensure_ascii=False, indent=1).encode("utf-8"),
                                   file_name="plan.json", mime="application/json")
                st.caption("Para ponerlo en uso, el plan.json se reemplaza en el repositorio y la app se reinicia. "
                           "Un reinicio borra lo que aún no se haya cerrado en Make (haga antes «Enviar respaldo completo»).")


# ── 👥 Instructores: cuentas individuales ─────────────────────────────────────────────────
def _tarjetas_html(filas: list[tuple[str, str]]) -> bytes:
    """Hoja imprimible: una tarjeta por instructor con su clave temporal (para entregarla en mano)."""
    tarj = "".join(
        f"<div class='t'><div class='h'>EAET · Entrenamiento en terreno</div><div class='n'>{ui.h(n)}</div>"
        f"<div class='l'>Clave temporal</div><div class='c'>{ui.h(c)}</div>"
        f"<div class='p'>Ingresa con tu nombre y esta clave. La app te pedirá elegir una clave personal.</div></div>"
        for n, c in filas)
    css = ("body{font-family:Arial,sans-serif}.g{display:grid;grid-template-columns:1fr 1fr;gap:10mm}"
           ".t{border:1.5px dashed #555;border-radius:8px;padding:8mm;break-inside:avoid}.h{font-size:11pt;color:#555}"
           ".n{font-size:18pt;font-weight:700;margin:4mm 0}.l{font-size:10pt;color:#555}"
           ".c{font:700 24pt 'Courier New',monospace;letter-spacing:2px;margin:2mm 0 4mm}.p{font-size:10pt}")
    return f"<!doctype html><meta charset='utf-8'><style>{css}</style><div class='g'>{tarj}</div>".encode("utf-8")


with t8:
    cuentas = auth._cuentas()
    yo = sesion.usuario()
    todos = list(cuentas.todos().values())
    mods = {"": "— sin módulo fijo —", **{m: f"{m} · {plan.modulo(m).get('corto') or plan.modulo(m).get('nombre', m)}"
                                          for m in plan.orden_modulos if m != "M1"}}
    ui.kpis([("Cuentas activas", sum(u.activo for u in todos)), ("Jefatura", sum(u.activo and u.es_jefatura for u in todos)),
             ("Con clave por cambiar", sum(u.activo and u.debe_cambiar for u in todos)), ("Desactivadas", sum(not u.activo for u in todos))])
    if not todos:
        st.info("Aún no hay cuentas. Mientras no existan, la app se abre con el PIN compartido; apenas crees la primera, "
                "cada persona deberá entrar con su nombre y su clave (el PIN queda como llave maestra de jefatura).")
    st.markdown("**Crear cuentas** — un nombre por línea (opcional: `Nombre, M2` para dejar un módulo asignado)")
    c_a, c_b = st.columns([3, 2])
    nombres_txt = c_a.text_area("Nombres", key="nuevos_nombres", height=140, label_visibility="collapsed",
                                placeholder="Ana Pérez Soto\nLuis Mora Díaz, M3")
    rol_nuevo = c_b.selectbox("Rol", list(usuarios.ROLES), format_func=usuarios.ROLES.get, key="rol_nuevo",
                              help="Jefatura ve también la pestaña Admin y puede crear cuentas.")
    def _crear_cuentas():
        creadas, errores = [], []
        txt = st.session_state.get("nuevos_nombres", "")
        if not txt.strip():
            errores.append("Escribe al menos un nombre (uno por línea).")
        for linea in txt.splitlines():
            if not linea.strip():
                continue
            nom, _, mod = linea.partition(",")
            mod = mod.strip().upper()
            try:
                if mod and mod not in mods:
                    raise ValueError(f"módulo «{mod}» desconocido")
                u, clave = cuentas.crear(nom, rol=st.session_state.get("rol_nuevo", "instructor"), modulo=mod, por=yo["nombre"])
                creadas.append((u.nombre, clave))
            except ValueError as e:
                errores.append(f"{nom.strip() or '(vacío)'}: {e}")
        st.session_state["errores_alta"] = errores
        if creadas:
            st.session_state["claves_nuevas"] = creadas
            st.session_state["nuevos_nombres"] = ""
    c_b.button("➕ Crear cuentas", type="primary", width="stretch", on_click=_crear_cuentas)
    for e in st.session_state.pop("errores_alta", []):
        st.warning(e)
    if st.session_state.get("claves_nuevas"):
        cl = st.session_state["claves_nuevas"]
        st.success(f"{len(cl)} cuenta(s) creada(s). **Anota las claves ahora: no se vuelven a mostrar** (si se pierden, se reinician).")
        st.dataframe(pd.DataFrame(cl, columns=["Instructor", "Clave temporal"]), hide_index=True, width="stretch")
        d1, d2, d3 = st.columns(3)
        d1.download_button("🖨️ Tarjetas para imprimir", _tarjetas_html(cl), file_name="tarjetas_claves.html", mime="text/html", width="stretch")
        d2.download_button("⬇️ CSV", pd.DataFrame(cl, columns=["Instructor", "Clave temporal"]).to_csv(index=False).encode("utf-8-sig"),
                           file_name="claves_temporales.csv", mime="text/csv", width="stretch")
        if d3.button("Ocultar claves", width="stretch"):
            st.session_state.pop("claves_nuevas")
            st.rerun()
    if todos:
        st.markdown("**Cuentas**")
        st.dataframe(pd.DataFrame([{
            "Nombre": u.nombre, "Rol": usuarios.ROLES[u.rol], "Módulo": mods.get(u.modulo, u.modulo) if u.modulo else "—",
            "Estado": "Activa" if u.activo else "Desactivada",
            "Clave": "Temporal (falta cambiarla)" if u.debe_cambiar else "Personal",
            "Actualizada": u.actualizado[:16].replace("T", " ")} for u in sorted(todos, key=lambda x: x.nombre.lower())]),
            hide_index=True, width="stretch")
        st.markdown("**Gestionar una cuenta**")
        sel = st.selectbox("Cuenta", [u.id for u in sorted(todos, key=lambda x: x.nombre.lower())],
                           format_func=lambda i: next(u.nombre for u in todos if u.id == i), key="cuenta_sel")
        u = cuentas.get(sel)
        e1, e2, e3 = st.columns(3)
        nuevo_rol = e1.selectbox("Rol", list(usuarios.ROLES), index=list(usuarios.ROLES).index(u.rol), format_func=usuarios.ROLES.get,
                                 key=f"rol|{sel}")
        nuevo_mod = e2.selectbox("Módulo asignado", list(mods), index=list(mods).index(u.modulo) if u.modulo in mods else 0,
                                 format_func=mods.get, key=f"mod|{sel}")
        if e3.button("💾 Guardar cambios", width="stretch", disabled=(nuevo_rol, nuevo_mod) == (u.rol, u.modulo)):
            try:
                cuentas.editar(sel, rol=nuevo_rol, modulo=nuevo_mod, por=yo["nombre"])
                st.success("Cambios guardados.")
                st.rerun()
            except ValueError as err:
                st.error(str(err))
        f1, f2 = st.columns(2)
        if f1.button("🔑 Reiniciar clave", width="stretch", key=f"rst|{sel}"):
            clave = cuentas.reiniciar_clave(sel, por=yo["nombre"])
            st.session_state["claves_nuevas"] = [(u.nombre, clave)]
            st.rerun()
        if u.activo:
            if f2.button("⏸️ Desactivar cuenta", width="stretch", key=f"off|{sel}"):
                try:
                    cuentas.fijar_activo(sel, False, por=yo["nombre"])
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))
        elif f2.button("▶️ Activar cuenta", width="stretch", key=f"on|{sel}"):
            cuentas.fijar_activo(sel, True, por=yo["nombre"])
            st.rerun()
        st.caption("Desactivar no borra nada: lo registrado a su nombre se conserva y la persona pierde el acceso en segundos. "
                   "Las cuentas viajan en el respaldo a Google Sheets, así que se restauran solas si la app se reinicia.")


# ── 🧪 Modo prueba: cargar demostración y pasar a datos reales ────────────────────────────
with t9:
    cnt = ctx.store.contar()
    df_all = ctx.store.dataframe()
    n_oper = int((~df_all["tipo"].isin(["usuario", "reinicio"])).sum()) if len(df_all) else 0
    ui.kpis([("Eventos operativos", n_oper), ("Cuentas", len(cuentas.todos())), ("Webhook", "conectado" if AJUSTES.webhook_url else "local")])
    st.markdown("**Probar con datos de demostración**")
    st.caption("Escribe la asistencia del Grupo 1 en los turnos 1 a 8 (con algunos atrasos y ausencias) para que veas Panorama, "
               "regla de oro, hoja de vida y avance con información. Usa «Fecha operativa» (📅) para moverte entre días.")
    if st.button("🎬 Cargar demostración (Grupo 1, turnos 1–8)", disabled=n_oper > 0 and not st.session_state.get("conf_demo")):
        n = demo.cargar_asistencia(ctx, "1", 8)
        n2 = demo.cargar_practica(ctx, "1", 8)
        st.success(f"{n} registros de asistencia y {n2} de práctica diaria (AMO y retroalimentación) cargados a nombre de «{demo.INSTRUCTOR_DEMO}».")
    if n_oper > 0:
        st.checkbox("Ya hay datos: cargar la demostración encima de todos modos", key="conf_demo")
    st.divider()
    st.markdown("**Pasar a datos reales**")
    st.warning("Borra TODA la asistencia, evaluaciones, conducta, observaciones e incidentes registrados hasta ahora. "
               "Las cuentas de instructores se conservan. Si usas Google Sheets, el borrado queda marcado y una restauración "
               "futura ignorará lo anterior. No se puede deshacer.")
    conf = st.text_input("Escribe BORRAR para confirmar", key="conf_borrar", max_chars=10)
    if st.button("🧹 Borrar datos de prueba y empezar de cero", type="primary"):
        if conf.strip().upper() != "BORRAR":
            st.error("Para confirmar, escribe BORRAR en el recuadro (y toca fuera o presiona Enter) antes de este botón.")
        else:
            n = ctx.store.borrar_datos_operativos(instructor=sesion.usuario()["nombre"])
            st.session_state.pop("conf_borrar", None)
            st.success(f"Listo: {n} eventos borrados. Las cuentas siguen activas.")
