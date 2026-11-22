"""Hoja de vida digital: métricas acumuladas, semáforo, alertas y línea de tiempo por estudiante."""
from __future__ import annotations

from datetime import date

from . import amo as amo_mod
from .eventos import Estado
from .instrumentos import Instrumentos
from .puntajes import (calcular_evaluacion, nota_final, notas_por_modulo, resumen_asistencia, resumen_conductual)
from .turnos import Plan

ORDEN_GRAVEDAD = {"leve": 1, "grave": 2, "gravisima": 3}


def _practica_promedio(ins: Instrumentos, est: Estado, est_id: str, modulo: str) -> float | None:
    """Porcentaje promedio de logro en los turnos de práctica (formativos) del módulo."""
    pcts = []
    for eid in est.eval_ids_de(est_id, modulo):
        if "|P|" not in eid:
            continue
        r = calcular_evaluacion(ins, modulo, est.marcas(eid), rama=None)
        if r.pct is not None:
            pcts.append(r.pct)
    return sum(pcts) / len(pcts) if pcts else None


def construir(ins: Instrumentos, plan: Plan, est: Estado, est_id: str, hasta: date) -> dict:
    e = plan.estudiante(est_id)
    sem = ins.escalas["semaforo"]
    asis = resumen_asistencia(ins, est, est_id)
    cond = resumen_conductual(ins, est, est_id)
    notas = notas_por_modulo(ins, est, est_id)

    # progreso por módulo (turnos programados hasta la fecha y asistidos)
    progr = plan.turnos_programados(est_id, hasta)
    reg = est.asistencias_de(est_id)
    cfg = {x["clave"]: x for x in ins.conductual["asistencia_estados"]}
    por_modulo = {}
    for m in ins.modulos:
        turnos_m = [(n, f, t) for n, f, t in progr if t["modulo"] == m]
        hechos = [x for x in turnos_m if cfg.get(reg.get(x[1].isoformat(), ""), {}).get("cuenta_asistencia")]
        prac = [x for x in hechos if x[2]["fase"] == "practica"]
        total = [t for t in e["turnos"].values() if t["modulo"] == m]
        por_modulo[m] = {
            "turnos_total": len(total),
            "turnos_transcurridos": len(turnos_m),
            "turnos_asistidos": len(hechos),
            "practicas_asistidas": len(prac),
            "practicas_total": sum(1 for t in total if t["fase"] == "practica"),
            "nota": (notas.get(m) or {}).get("nota"),
            "aprobado": (notas.get(m) or {}).get("aprobado"),
            "intentos": (notas.get(m) or {}).get("intento", 0),
            "practica_pct": _practica_promedio(ins, est, est_id, m),
            "criticos_en_cero": (notas.get(m) or {}).get("criticos_en_cero", []),
        }
    turnos_prog = len(progr)
    turnos_asist = sum(1 for _n, f, _t in progr if cfg.get(reg.get(f.isoformat(), ""), {}).get("cuenta_asistencia"))
    sin_registro = sum(1 for _n, f, _t in progr if f < hasta and f.isoformat() not in reg)

    inc = est.registros("incidente", est_id)
    fel = est.registros("felicitacion", est_id)
    obs = est.registros("observacion", est_id)
    graves = [i for i in inc if ORDEN_GRAVEDAD.get(i.get("gravedad"), 1) >= 2]
    leves = [i for i in inc if ORDEN_GRAVEDAD.get(i.get("gravedad"), 1) == 1]

    informe = est.nota_manual(est_id, "INFORME")
    comp = {m: v["nota"] for m, v in notas.items()}
    comp["CONDUCTUAL"] = cond["nota"]
    comp["INFORME"] = informe
    final = nota_final(ins, comp)

    # ── alertas y semáforo ────────────────────────────────────────────────────────────────
    alertas_rojas, alertas_amarillas = [], []
    r, a = sem["rojo"], sem["amarillo"]
    if graves:
        alertas_rojas.append(f"{len(graves)} incidente(s) grave(s) o gravísimo(s)")
    if r["evaluacion_reprobada"]:
        for m, v in notas.items():
            if v.get("aprobado") is False:
                motivo = "indicador crítico en 0" if v.get("criticos_en_cero") else f"nota {v['nota']:.1f}"
                alertas_rojas.append(f"{m} reprobado ({motivo})")
    if asis["atrasos"] >= r["atrasos_desde"]:
        alertas_rojas.append(f"{asis['atrasos']} atrasos")
    if asis["ausencias"] >= r["ausencias_injustificadas_desde"]:
        alertas_rojas.append(f"{asis['ausencias']} ausencias injustificadas")
    if True:  # las alertas amarillas se muestran siempre (también con semáforo rojo)
        if asis["atrasos"] >= a["atrasos_desde"] and asis["atrasos"] < r["atrasos_desde"]:
            alertas_amarillas.append(f"{asis['atrasos']} atrasos")
        if asis["ausencias"] >= a["ausencias_injustificadas_desde"] and asis["ausencias"] < r["ausencias_injustificadas_desde"]:
            alertas_amarillas.append(f"{asis['ausencias']} ausencia(s) injustificada(s)")
        if len(leves) >= a["incidentes_leves_desde"]:
            alertas_amarillas.append(f"{len(leves)} incidente(s) leve(s)")
        if a["critico_en_alerta"]:
            for f in est.finales(est_id):
                if f.get("criticos_alerta"):
                    alertas_amarillas.append(f"{f['modulo']}: indicador crítico en «En desarrollo»")
                    break
        bajas = [c for c, v in cond["por_conducta"].items()
                 if v["puntaje"] is not None and v["puntaje"] <= a["conducta_anexo_b_hasta"]]
        if bajas:
            alertas_amarillas.append("conducta a reforzar: " + ", ".join(sorted(bajas)))
        for m, v in por_modulo.items():
            if v["practica_pct"] is not None and v["practica_pct"] < a["practica_pct_bajo"] and not v["nota"]:
                alertas_amarillas.append(f"{m}: práctica con bajo logro ({v['practica_pct']:.0%})")
    semaforo = "rojo" if alertas_rojas else ("amarillo" if alertas_amarillas else "verde")
    cat_amo = amo_mod.catalogo()
    cob_amo = {m: amo_mod.cobertura(cat_amo, est, est_id, m) for m in cat_amo.modulos}

    return {
        "id": est_id, "nombre": e["nombre"], "seccion": e["seccion"], "grupo": e["grupo"],
        "turnos_programados": turnos_prog, "turnos_asistidos": turnos_asist, "turnos_total": plan.n_turnos,
        "sin_registro": sin_registro,
        "asistencia": asis, "conductual": cond, "notas": notas, "por_modulo": por_modulo,
        "incidentes": inc, "felicitaciones": fel, "observaciones": obs,
        "nota_final": final, "nota_informe": informe,
        "amo": cob_amo,
        "semaforo": semaforo, "alertas": alertas_rojas + alertas_amarillas,
        "alertas_rojas": alertas_rojas, "alertas_amarillas": alertas_amarillas,
    }


def linea_de_tiempo(ins: Instrumentos, est: Estado, est_id: str) -> list[dict]:
    """Eventos relevantes del estudiante, del más reciente al más antiguo."""
    out = []
    for tipo, icono in (("incidente", "⚠️"), ("felicitacion", "🌟"), ("observacion", "📝")):
        for r in est.registros(tipo, est_id):
            txt = r.get("texto") or ", ".join(r.get("chips", [])) or r.get("descripcion", "")
            extra = f" · {r['gravedad']}" if tipo == "incidente" and r.get("gravedad") else ""
            out.append({"ts": r["ts"], "fecha": r["fecha"], "icono": icono, "tipo": tipo,
                        "texto": f"{txt}{extra}".strip(), "instructor": r.get("instructor")})
    for f in est.finales(est_id):
        nota = "—" if f.get("nota") is None else f"{f['nota']:.1f}"
        out.append({"ts": f["ts"], "fecha": f["fecha"], "icono": "✅" if f.get("aprobado") else "❌",
                    "tipo": "evaluacion", "texto": f"Evaluación {f['modulo']} · nota {nota}",
                    "instructor": f.get("instructor")})
    for o in est.conductual(est_id):
        if o["nivel"] == "L":
            continue
        c = ins.conducta(o["conducta_id"])
        extra = ", ".join(o.get("chips", [])) or o.get("texto", "")
        out.append({"ts": o["ts"], "fecha": o["fecha"], "icono": "🟡" if o["nivel"] == "ED" else "🔴",
                    "tipo": "conductual", "texto": f"{c.texto} → {o['nivel']}" + (f" · {extra}" if extra else ""),
                    "instructor": o.get("instructor")})
    for fecha, estado in est.asistencias_de(est_id).items():
        if estado in ("atraso", "ausente", "justificado", "retirado"):
            out.append({"ts": fecha + "T00:00:00", "fecha": fecha, "icono": "⏱️", "tipo": "asistencia",
                        "texto": estado.capitalize(), "instructor": None})
    return sorted(out, key=lambda x: x["ts"], reverse=True)


def fila_snapshot(ins: Instrumentos, ficha: dict, fecha: str) -> dict:
    """Fila plana para Google Sheets (una por estudiante en cada cierre de turno)."""
    a, c, nf = ficha["asistencia"], ficha["conductual"], ficha["nota_final"]
    fila = {
        "fecha": fecha, "grupo": ficha["grupo"], "estudiante_id": ficha["id"], "nombre": ficha["nombre"],
        "seccion": ficha["seccion"], "turnos_asistidos": ficha["turnos_asistidos"],
        "turnos_programados": ficha["turnos_programados"], "turnos_total": ficha["turnos_total"],
        "asistencia_pct": "" if a["pct"] is None else round(a["pct"], 1),
        "atrasos": a["atrasos"], "ausencias": a["ausencias"], "justificadas": a["justificadas"],
        "incidentes_leves": sum(1 for i in ficha["incidentes"] if i.get("gravedad") == "leve"),
        "incidentes_graves": sum(1 for i in ficha["incidentes"] if i.get("gravedad") in ("grave", "gravisima")),
        "felicitaciones": len(ficha["felicitaciones"]), "observaciones": len(ficha["observaciones"]),
    }
    for m in ins.modulos:
        n = ficha["notas"].get(m)
        fila[f"nota_{m}"] = "" if not n else n["nota"]
    fila["nota_conductual_prov"] = "" if c["nota"] is None else c["nota"]
    fila["nota_final_proyectada"] = "" if nf["nota"] is None else nf["nota"]
    fila["peso_cubierto"] = nf["peso_cubierto"]
    fila["semaforo"] = ficha["semaforo"]
    fila["alertas"] = "; ".join(ficha["alertas"])
    return fila
