"""Informes HTML: cierre de turno (para coordinación), ficha del estudiante y retroalimentación inmediata."""
from __future__ import annotations

from html import escape as h

from .instrumentos import Instrumentos

CSS = """
<style>
 body{font-family:Arial,Helvetica,sans-serif;color:#14213d;margin:0;padding:16px;background:#fff}
 h1{font-size:20px;margin:0 0 4px} h2{font-size:15px;margin:18px 0 6px;border-bottom:2px solid #0b5cab;padding-bottom:3px}
 .sub{color:#5b6b83;font-size:12px;margin-bottom:10px}
 .kpis{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
 .kpi{border:1px solid #d5dbe5;border-radius:8px;padding:6px 12px;min-width:92px}
 .kpi b{display:block;font-size:20px} .kpi span{font-size:11px;color:#5b6b83}
 table{border-collapse:collapse;width:100%;font-size:12px} th,td{border:1px solid #d5dbe5;padding:4px 6px;text-align:left}
 th{background:#eef2f8} .r{color:#b42318;font-weight:bold} .y{color:#a15c00;font-weight:bold} .g{color:#17803d;font-weight:bold}
 .pill{display:inline-block;border-radius:10px;padding:1px 8px;font-size:11px;color:#fff}
 .foot{margin-top:16px;font-size:11px;color:#5b6b83} .nota{font-size:34px;font-weight:bold}
 @media print{body{padding:0}}
</style>
"""
SEM = {"rojo": ("#d64545", "Atención"), "amarillo": ("#e0a100", "Seguimiento"), "verde": ("#1f9d55", "Sin alertas")}
EST_TXT = {"presente": "Presente", "atraso": "Atraso", "ausente": "Ausente", "justificado": "Justificado",
           "retirado": "Retiro anticipado", None: "Sin marcar"}


def _pill(sem: str) -> str:
    c, t = SEM[sem]
    return f'<span class="pill" style="background:{c}">{t}</span>'


def _nota(n) -> str:
    return "—" if n is None else f"{n:.1f}"


def html_turno(ins: Instrumentos, *, fecha: str, grupo: str, n: int, n_total: int, instructor: str,
               filas: list[dict], fichas: dict[str, dict], evaluaciones: list[dict], incidentes: list[dict],
               felicitaciones: list[dict], observaciones: list[dict], kpis: dict, generado: str,
               amo_resumen: dict | None = None, bitacoras: list[dict] | None = None) -> str:
    """`filas`: alumnos del turno con estado de asistencia ('estado'). `fichas`: hoja de vida por estudiante.
    `amo_resumen`: salida de amo.resumen_grupo (práctica diaria). `bitacoras`: bitácoras de instructor guardadas para el turno."""
    k = kpis
    top = "".join(
        f'<div class="kpi"><b>{h(str(v))}</b><span>{h(t)}</span></div>'
        for t, v in (("Presentes", k["presentes"]), ("Atrasos", k["atrasos"]), ("Ausentes", k["ausentes"]),
                     ("Sin marcar", k["sin_marcar"]), ("Evaluaciones", k["evaluaciones"]),
                     ("Incidentes", k["incidentes"]), ("Felicitaciones", k["felicitaciones"])))
    filas_html = []
    for a in sorted(filas, key=lambda x: (x["modulo"], x["puesto"], x["nombre"])):
        f = fichas[a["id"]]
        fase = {"practica": "Práctica", "evaluacion": "Evaluación", "familiarizacion": "Familiarización"}.get(a["fase"], a["fase"])
        est_cls = {"ausente": "r", "atraso": "y", "presente": "g"}.get(a["estado"], "")
        filas_html.append(
            f"<tr><td>{h(a['nombre'])}</td><td>{h(ins.nombre_modulo(a['modulo'], True))}</td><td>{h(a['puesto'])}</td>"
            f"<td>{fase}</td><td class='{est_cls}'>{EST_TXT.get(a['estado'], a['estado'])}</td>"
            f"<td>{_pill(f['semaforo'])}</td></tr>")
    ev_html = "".join(
        f"<tr><td>{h(e['nombre'])}</td><td>{h(ins.nombre_modulo(e['modulo'], True))}</td>"
        f"<td><b>{_nota(e.get('nota'))}</b></td><td>{'Aprobado' if e.get('aprobado') else 'No aprobado'}</td>"
        f"<td>{h(e.get('resumen', ''))}</td></tr>" for e in evaluaciones) or "<tr><td colspan=5>Sin evaluaciones en este turno.</td></tr>"
    inc_html = "".join(
        f"<tr><td>{h(i['nombre'])}</td><td>{h(i.get('texto', ''))}</td><td class='r'>{h(i.get('gravedad', ''))}</td>"
        f"<td>{h(i.get('descripcion', ''))}</td></tr>" for i in incidentes) or "<tr><td colspan=4>Sin incidentes.</td></tr>"
    fel_html = "".join(
        f"<tr><td>{h(i['nombre'])}</td><td>{h(i.get('texto', ''))}</td><td>{h(i.get('descripcion', ''))}</td></tr>"
        for i in felicitaciones) or "<tr><td colspan=3>Sin reconocimientos.</td></tr>"
    obs_html = "".join(
        f"<tr><td>{h(i['nombre'])}</td><td>{h(', '.join(i.get('chips', [])))}</td><td>{h(i.get('texto', ''))}</td></tr>"
        for i in observaciones) or "<tr><td colspan=3>Sin observaciones.</td></tr>"
    seg = [f for f in fichas.values() if f["semaforo"] != "verde" and any(a["id"] == f["id"] for a in filas)]
    seg_html = "".join(
        f"<tr><td>{h(f['nombre'])}</td><td>{_pill(f['semaforo'])}</td><td>{h('; '.join(f['alertas']))}</td></tr>"
        for f in sorted(seg, key=lambda x: (x["semaforo"] != "rojo", x["nombre"]))) or "<tr><td colspan=3>Ninguno.</td></tr>"
    amo_html = _html_practica_diaria(amo_resumen, bitacoras or [])
    return (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>Cierre de turno {h(fecha)}</title>{CSS}</head><body>"
            f"<h1>EAET · Cierre de turno {h(fecha)} · Grupo {h(grupo)}</h1>"
            f"<div class='sub'>Turno {n} de {n_total} · Instructor: {h(instructor)} · Generado {h(generado)}</div>"
            f"<div class='kpis'>{top}</div>"
            f"<h2>Estudiantes que requieren seguimiento</h2><table><tr><th>Estudiante</th><th>Estado</th><th>Motivos</th></tr>{seg_html}</table>"
            f"{amo_html}"
            f"<h2>Evaluaciones del turno</h2><table><tr><th>Estudiante</th><th>Módulo</th><th>Nota</th><th>Resultado</th><th>Síntesis</th></tr>{ev_html}</table>"
            f"<h2>Incidentes</h2><table><tr><th>Estudiante</th><th>Tipo</th><th>Gravedad</th><th>Detalle</th></tr>{inc_html}</table>"
            f"<h2>Reconocimientos</h2><table><tr><th>Estudiante</th><th>Tipo</th><th>Detalle</th></tr>{fel_html}</table>"
            f"<h2>Observaciones</h2><table><tr><th>Estudiante</th><th>Rápidas</th><th>Detalle</th></tr>{obs_html}</table>"
            f"<h2>Asistencia y asignación</h2><table><tr><th>Estudiante</th><th>Módulo</th><th>Puesto</th><th>Fase</th><th>Asistencia</th><th>Semáforo</th></tr>{''.join(filas_html)}</table>"
            f"<div class='foot'>Documento generado por el sistema EAET-Tablet. Contiene datos de estudiantes: uso institucional.</div>"
            f"</body></html>")


def _html_practica_diaria(res: dict | None, bitacoras: list[dict]) -> str:
    """Bloque del informe de cierre: cobertura de AMO del turno, RPD completos y bitácoras de los instructores."""
    if not res or not res.get("estudiantes"):
        return ""
    pct = "—" if res["pct"] is None else f"{res['pct']:.0f} %"
    top = "".join(f'<div class="kpi"><b>{h(str(v))}</b><span>{h(t)}</span></div>' for t, v in (
        ("AMO foco cubiertas (R o S)", f"{res['cubiertas']}/{res['previstas']} · {pct}"),
        ("Turnos de práctica cumplidos", f"{res['turnos_cumplidos']}/{res['estudiantes']}"),
        ("RPD completos", f"{res['rpd_completos']}/{res['estudiantes']}"),
        ("Retroalimentación 1·1·1", f"{res['retro_completas']}/{res['estudiantes']}")))
    brecha = [d for d in res["detalle"] if d["marcadas"] and not d["cumplido"]]
    br_html = "".join(f"<tr><td>{h(d['nombre'])}</td><td>{h(d['modulo'])}</td><td>{d['cubiertas']}/{d['previstas']}</td>"
                      f"<td class='r'>{h(', '.join(d['criticas_faltan']) or '—')}</td></tr>" for d in brecha) \
        or "<tr><td colspan=4>Ninguno.</td></tr>"
    bit = ""
    for b in bitacoras:
        bit += (f"<tr><td>{h(b.get('instructor') or '')}</td><td>{h(', '.join(b.get('modulos', [])))}</td>"
                f"<td>{'Sí' if b.get('briefing') else 'No'} / {'Sí' if b.get('cierre') else 'No'}</td>"
                f"<td>{b.get('casos_ejecutados', 0)}/{b.get('casos_previstos', 0)}</td>"
                f"<td>{h(b.get('apoyo', ''))}</td></tr>")
    bit = bit or "<tr><td colspan=5>Sin bitácora guardada.</td></tr>"
    return (f"<h2>Práctica diaria · AMO y RPD</h2><div class='kpis'>{top}</div>"
            f"<table><tr><th>Práctica con brecha</th><th>Módulo</th><th>AMO foco en R o S</th><th>Críticas sin R o S</th></tr>{br_html}</table>"
            f"<h2>Bitácoras de los instructores</h2>"
            f"<table><tr><th>Instructor</th><th>Módulos</th><th>Briefing / cierre</th><th>Casos simulados</th><th>Apoyo requerido</th></tr>{bit}</table>")


def html_ficha(ins: Instrumentos, ficha: dict, linea: list[dict], generado: str) -> str:
    a, c, nf = ficha["asistencia"], ficha["conductual"], ficha["nota_final"]
    mods = "".join(
        f"<tr><td>{h(ins.nombre_modulo(m, True))}</td><td>{v['practicas_asistidas']}/{v['practicas_total']}</td>"
        f"<td>{_nota(v['nota'])}</td><td>{'' if v['aprobado'] is None else ('Aprobado' if v['aprobado'] else 'No aprobado')}</td></tr>"
        for m, v in ficha["por_modulo"].items() if m != "M1")
    tl = "".join(f"<tr><td>{h(x['fecha'] or '')}</td><td>{x['icono']}</td><td>{h(x['texto'])}</td><td>{h(x.get('instructor') or '')}</td></tr>"
                 for x in linea[:60]) or "<tr><td colspan=4>Sin registros.</td></tr>"
    al = "".join(f"<li>{h(x)}</li>" for x in ficha["alertas"]) or "<li>Sin alertas.</li>"
    return (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>Hoja de vida {h(ficha['nombre'])}</title>{CSS}</head><body>"
            f"<h1>Hoja de vida · {h(ficha['nombre'])}</h1><div class='sub'>{h(ficha['seccion'])} · Grupo {h(ficha['grupo'])} · "
            f"{_pill(ficha['semaforo'])} · Generada {h(generado)}</div>"
            f"<div class='kpis'>"
            f"<div class='kpi'><b>{'—' if a['pct'] is None else f'{a['pct']:.0f}%'}</b><span>Asistencia</span></div>"
            f"<div class='kpi'><b>{a['atrasos']}</b><span>Atrasos</span></div>"
            f"<div class='kpi'><b>{ficha['turnos_asistidos']}/{ficha['turnos_total']}</b><span>Turnos cumplidos</span></div>"
            f"<div class='kpi'><b>{len(ficha['felicitaciones'])}</b><span>Reconocimientos</span></div>"
            f"<div class='kpi'><b>{len(ficha['incidentes'])}</b><span>Incidentes</span></div>"
            f"<div class='kpi'><b>{_nota(c['nota'])}</b><span>Conductual (prov.)</span></div>"
            f"<div class='kpi'><b>{_nota(nf['nota'])}</b><span>Nota final proyectada</span></div></div>"
            f"<h2>Alertas</h2><ul>{al}</ul>"
            f"<h2>Módulos</h2><table><tr><th>Módulo</th><th>Prácticas</th><th>Nota</th><th>Resultado</th></tr>{mods}</table>"
            f"<h2>Línea de tiempo</h2><table><tr><th>Fecha</th><th></th><th>Detalle</th><th>Instructor</th></tr>{tl}</table>"
            f"<div class='foot'>Nota final proyectada sobre {nf['peso_cubierto']} % del peso evaluado hasta ahora.</div>"
            f"</body></html>")


def texto_retroalimentacion(ins: Instrumentos, modulo_id: str, res, chips: list[str]) -> dict:
    """Fortalezas y aspectos a reforzar a partir del resultado (para mostrar al estudiante)."""
    mod = ins.modulos[modulo_id]
    fort, mejora = [], []
    for pc, comp in zip(res.por_competencia, mod.competencias):
        if pc["pct"] is None:
            continue
        if pc["pct"] >= 0.85:
            fort.append(comp.nombre)
        elif pc["pct"] < 0.6:
            mejora.append(comp.nombre)
    crit = []
    for i in res.criticos_en_cero + res.criticos_alerta:
        crit.append(ins.indicador(i).texto)
    return {"fortalezas": fort, "reforzar": mejora, "criticos": crit, "comentarios": chips}


# ── Manual EAET: RPD (Anexo A) y Ficha de Avance del módulo (Anexo C) ────────────────────────────────────────────
ESTADO_AMO_TXT = {"R": "Realizada", "S": "Simulada", "O": "Observada", "NP": "No se presentó"}


def _marca(ok: bool) -> str:
    return "✔" if ok else ""


def html_rpd(ins: Instrumentos, cat, est, a: dict, clave: str, n: int, fecha: str, instructor: str, puesto: str,
             generado: str) -> str:
    """Registro de Práctica Diaria del estudiante en el turno (para imprimir, firmar y guardar en el portafolio)."""
    from . import amo as amo_  # import local: evita ciclos al cargar los informes

    modulo, est_id = a["modulo"], a["id"]
    prev = amo_.previstas(cat, est, est_id, modulo, clave, n)
    hoy = est.amo_turno(est_id, modulo, n)
    extra = [x for x in (cat.modulo(modulo).amo if cat.modulo(modulo) else []) if hoy.get(x.id) and x not in prev]
    filas = "".join(
        f"<tr><td>{h(x.id)}{' ⚠' if x.critico else ''}</td><td>{h(x.texto)}</td>"
        + "".join(f'<td style="text-align:center">{_marca(hoy.get(x.id) == k)}</td>' for k in ("R", "S", "O", "NP")) + "</tr>"
        for x in [*prev, *extra])
    cum = amo_.cumplimiento_turno(cat, est, est_id, modulo, clave, n, prev)
    mod = ins.modulos.get(modulo)
    focos = est.focos(est_id, modulo, n)
    marcas = est.marcas(f"{est_id}|{modulo}|T{n}|P|1")
    antes = amo_.niveles_previos(est, est_id, modulo, n)
    f_html = ""
    if mod and focos:
        todos = {i.id: i for i in mod.indicadores()}
        f_html = "".join(
            f"<tr><td>{h(i)}{' ⚠' if todos[i].critico else ''}</td><td>{h(todos[i].texto)}</td>"
            f"<td>{'' if i not in antes else antes[i]}</td>"
            + "".join(f'<td style="text-align:center">{_marca(marcas.get(i) == v)}</td>' for v in (3, 2, 1, 0)) + "</tr>"
            for i in focos if i in todos)
    r = est.retro(est_id, modulo, n) or {}
    x = est.reflexion(est_id, modulo, n) or {}
    asis = EST_TXT.get(est.asistencia(est_id, fecha), "Sin marcar")
    cab = (f"<table><tr><th>Estudiante</th><td>{h(a['nombre'])}</td><th>Grupo / sección</th><td>{h(str(a['grupo']))}</td></tr>"
           f"<tr><th>Módulo</th><td>{h(ins.nombre_modulo(modulo))}</td><th>Turno N.º / fecha</th><td>{n} · {h(fecha)}</td></tr>"
           f"<tr><th>Puesto</th><td>{h(puesto)}</td><th>Tipo de turno</th><td>Práctica ({h(clave)})</td></tr>"
           f"<tr><th>Instructor</th><td>{h(instructor)}</td><th>Asistencia</th><td>{h(asis)}</td></tr></table>")
    estado_t = ("Turno cumplido" if cum["cumplido"] and cum["marcadas"] else "Práctica con brecha" if cum["con_brecha"] else "—")
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>RPD · {h(a['nombre'])} · T{n}</title>{CSS}</head><body>
<h1>Registro de Práctica Diaria (RPD)</h1><div class="sub">EAET 2027 · Escuela Técnica Aeronáutica · Unidad Académica AVSEC · generado {h(generado)}</div>
{cab}
<h2>C. Checklist de AMO foco del turno <span class="sub">(R realizada · S simulada · O observada · NP no se presentó) · {h(estado_t)}: {cum['cubiertas']} de {cum['previstas']} en R o S</span></h2>
<table><tr><th>Código</th><th>Actividad mínima obligatoria</th><th>R</th><th>S</th><th>O</th><th>NP</th></tr>{filas or '<tr><td colspan=6>Sin AMO foco</td></tr>'}</table>
<h2>D. Nivel de autonomía en los tres indicadores foco (⚠ = crítico)</h2>
<table><tr><th>Indicador</th><th>Descripción</th><th>Antes</th><th>3</th><th>2</th><th>1</th><th>0</th></tr>{f_html or '<tr><td colspan=7>Sin indicadores foco registrados</td></tr>'}</table>
<h2>E. Retroalimentación 1·1·1</h2>
<table><tr><th style="width:22%">Una fortaleza</th><td>{h(r.get('fortaleza', ''))}</td></tr><tr><th>Un aspecto a mejorar</th><td>{h(r.get('mejora', ''))}</td></tr>
<tr><th>Compromiso para el próximo turno</th><td>{h(r.get('compromiso', ''))}</td></tr></table>
<h2>F. Reflexión del estudiante</h2>
<table><tr><th style="width:38%">¿Qué hice bien hoy?</th><td>{h(x.get('bien', ''))}</td></tr><tr><th>¿Qué me costó o en qué me equivoqué?</th><td>{h(x.get('costo', ''))}</td></tr>
<tr><th>¿Qué haré distinto?</th><td>{h(x.get('distinto', ''))}</td></tr><tr><th>AMO que aún no domino</th><td>{h(', '.join(x.get('amo_sin_dominar', [])))}</td></tr>
<tr><th>Apoyo que necesito</th><td>{h(x.get('apoyo', ''))}</td></tr><tr><th>Nivel de confianza en el puesto (1 a 4)</th><td>{h(str(x.get('confianza') or ''))}</td></tr></table>
<table style="margin-top:28px"><tr><td style="height:46px">Firma del estudiante:</td><td>Firma del instructor:</td></tr></table>
</body></html>"""


def html_ficha_avance(ins: Instrumentos, cat, plan_est: dict, modulo: str, fa: dict, generado: str) -> str:
    """Ficha de Avance del Módulo (Anexo C): cobertura, nivel por competencia, tendencia, críticos, brechas y recomendación."""
    cob = fa["cobertura"]
    g = fa["guardada"] or {}
    reco = g.get("recomendacion") or fa["sugerida"]
    from . import amo as amo_  # noqa: PLC0415
    comp = "".join(
        f"<tr><td>{h(c['nombre'])}</td><td>{'—' if c['p_inicial'] is None else f'{c['p_inicial']:.1f}'}</td>"
        f"<td>{'—' if c['p_ultima'] is None else f'{c['p_ultima']:.1f}'}</td></tr>" for c in fa["competencias"])
    tend = {"mejora": "▲ mejora", "estable": "● estable", "retroceso": "▼ retroceso"}
    t_html = "".join(f"<tr><td>{h(t['id'])}</td><td>{h(t['texto'])}</td><td>{t['inicial']}</td><td>{t['ultima']}</td>"
                     f"<td>{tend[t['tendencia']]}</td></tr>" for t in fa["tendencias"])
    crit = "".join(f"<li>{h(c['id'])} · {h(c['texto'])} (nivel {c['nivel']})</li>" for c in fa["criticos_alerta"]) or "<li>Ninguno</li>"
    brechas = ", ".join(cob.get("brechas", [])) or "Ninguna"
    comp_c = "".join(f"<li>T{n}: {h(t)}</li>" for n, t in fa["compromisos"]) or "<li>Sin compromisos registrados</li>"
    cumpl = ", ".join(f"{k}: {v}" for k, v in fa["cumplimiento_compromisos"].items()) or "—"
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Ficha de avance · {h(plan_est['nombre'])} · {h(modulo)}</title>{CSS}</head><body>
<h1>Ficha de Avance del Módulo</h1><div class="sub">EAET 2027 · {h(plan_est['nombre'])} · Grupo {h(str(plan_est['grupo']))} · {h(ins.nombre_modulo(modulo))} · generado {h(generado)}</div>
<div class="kpis"><div class="kpi"><b>{cob['pct']:.0f} %</b><span>Cobertura de AMO (meta {cob['meta_total']} %)</span></div>
<div class="kpi"><b>{cob['pct_criticas']:.0f} %</b><span>AMO críticas (meta {cob['meta_criticas']} %)</span></div>
<div class="kpi"><b>{len(cob.get('brechas', []))}</b><span>Brechas de AMO</span></div></div>
<h2>Nivel promedio por competencia (0 a 3)</h2><table><tr><th>Competencia</th><th>Primera práctica</th><th>Última práctica</th></tr>{comp}</table>
<h2>Tendencia por indicador</h2><table><tr><th>Código</th><th>Indicador</th><th>Inicial</th><th>Última</th><th>Tendencia</th></tr>{t_html or '<tr><td colspan=5>Se requieren al menos dos prácticas con marcas</td></tr>'}</table>
<h2>Críticos en nivel 0 o 1</h2><ul>{crit}</ul>
<h2>Brechas</h2><p>AMO sin R o S: {h(brechas)}</p>
<h2>Compromisos de mejora</h2><ul>{comp_c}</ul><p class="sub">Cumplimiento del compromiso anterior · {h(cumpl)}</p>
<h2>Recomendación del instructor</h2><p><b>{h(amo_.RECOMENDACIONES.get(reco, reco))}</b>{' (sugerida por la tablet)' if not g.get('recomendacion') else ''}</p>
<p>Tareas de refuerzo antes de la evaluación: {h(g.get('tareas', '') or '—')}</p>
<table style="margin-top:28px"><tr><td style="height:46px">Firma del instructor:</td><td>Firma del estudiante:</td><td>Visado Unidad Académica:</td></tr></table>
</body></html>"""
