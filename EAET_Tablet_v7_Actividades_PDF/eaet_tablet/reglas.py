"""Reglas de negocio del EAET que la app vigila en terreno (el Excel ya las cumple en el papel; aquí se miran con la asistencia real).

* Regla de oro: nadie se evalúa en un módulo estándar (FIS, PCA, Carga, BHS, Ejercicios) hasta que TODO el grupo
  completó sus prácticas en ese módulo. «Completó» = asistió (presente / atraso / retiro) a cada turno de práctica.
* PCS: la evaluación se habilita desde el turno PCS n.º 11 de cada estudiante (no espera al resto del grupo).
"""
from __future__ import annotations

from datetime import date

from .eventos import Estado
from .instrumentos import Instrumentos
from .turnos import Plan

EXCEPCION = "excepcion_regla_oro"       # categoría de la observación que deja constancia de una excepción


def _cuentan(ins: Instrumentos) -> set[str]:
    return {e["clave"] for e in ins.conductual["asistencia_estados"] if e.get("cuenta_asistencia")}


def _motivo(estado: str | None, f: date, n: int) -> str:
    base = f"T{n} ({f:%d-%m})"
    return f"{base} {'sin registro' if not estado else estado}"


def estado_regla_de_oro(plan: Plan, ins: Instrumentos, est: Estado, grupo: str, modulo: str,
                        est_id: str | None = None) -> dict:
    """Situación de la regla de oro del módulo para el grupo (o, en PCS, para el estudiante `est_id`)."""
    meta = plan.modulo(modulo)
    if not meta or meta.get("evaluaciones", 0) == 0:
        return {"aplica": False, "bloqueado": False, "pendientes": []}
    cuentan = _cuentan(ins)
    asis = est.asistencias_todas()
    desde = meta.get("evaluacion_desde")

    if desde:                                    # PCS: regla propia, por estudiante
        previos = 0
        if est_id:
            e = plan.estudiante(est_id)
            reg = asis.get(est_id, {})
            previos = sum(1 for n, t in e["turnos"].items()
                          if t["modulo"] == modulo and t["fase"] == "practica"
                          and reg.get(plan.fecha_de(grupo, n).isoformat()) in cuentan)
        faltan = max(0, desde - 1 - previos)
        return {"aplica": True, "modo": "individual", "bloqueado": False, "desde": desde, "asistidos": previos,
                "aviso": (f"Asistió a {previos} de los {desde - 1} turnos PCS previos a la evaluación."
                          if est_id and faltan else ""), "pendientes": []}

    pend, completos = [], 0
    for e in plan.estudiantes(grupo):
        reg = asis.get(e["id"], {})
        prac = [(n, plan.fecha_de(grupo, n)) for n, t in sorted(e["turnos"].items())
                if t["modulo"] == modulo and t["fase"] == "practica"]
        faltan = [(n, f) for n, f in prac if reg.get(f.isoformat()) not in cuentan]
        if faltan:
            pend.append({"id": e["id"], "nombre": e["nombre"], "faltan": len(faltan),
                         "detalle": "; ".join(_motivo(reg.get(f.isoformat()), f, n) for n, f in faltan)})
        else:
            completos += 1
    total = len(plan.estudiantes(grupo))
    return {"aplica": True, "modo": "grupo", "bloqueado": bool(pend), "requeridas": meta.get("practicas"),
            "completos": completos, "total": total, "pendientes": pend}


def excepcion_vigente(est: Estado, est_id: str, modulo: str) -> bool:
    """¿Jefatura dejó constancia de una excepción a la regla de oro para este estudiante y módulo?"""
    return any(r.get("categoria") == EXCEPCION and r.get("modulo") == modulo for r in est.registros("observacion", est_id))
