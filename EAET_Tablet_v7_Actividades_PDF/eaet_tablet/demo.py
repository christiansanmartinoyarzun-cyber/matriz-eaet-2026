"""Datos de demostración para probar la tablet sin esperar a enero (se borran con «Pasar a datos reales»)."""
from __future__ import annotations

import hashlib

from . import acciones, amo

INSTRUCTOR_DEMO = "Demo"


def _azar(*partes) -> float:
    """Número estable en [0, 1) a partir de las partes (la demo siempre da lo mismo)."""
    h = hashlib.sha1("|".join(map(str, partes)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2**32


def cargar_asistencia(ctx, grupo: str = "1", hasta_turno: int = 8) -> int:
    """Asistencia de todo el grupo desde el turno 1 hasta `hasta_turno`: casi todos presentes, algunos atrasos y ausencias.
    Devuelve cuántos registros escribió."""
    plan, n_reg = ctx.plan, 0
    for e in plan.estudiantes(grupo):
        for n, t in sorted(e["turnos"].items()):
            if n > hasta_turno:
                continue
            r = _azar(e["id"], n)
            estado = "presente" if r < 0.90 else "atraso" if r < 0.95 else "ausente" if r < 0.975 else "justificado"
            acciones.registrar_asistencia(ctx, fecha=plan.fecha_de(grupo, n).isoformat(), grupo=grupo, n=n, est_id=e["id"],
                                          modulo=t["modulo"], estado=estado, instructor=INSTRUCTOR_DEMO)
            n_reg += 1
    return n_reg


def cargar_practica(ctx, grupo: str = "1", hasta_turno: int = 8) -> int:
    """RPD de demostración (AMO en R/S/O/NP y retroalimentación 1·1·1) para los turnos de práctica hasta `hasta_turno`.
    La mayoría de las AMO quedan en R o S; algunas en NP u O, para ver brechas y turnos «con brecha»."""
    from .eventos import Estado

    plan, cat, n_ev = ctx.plan, amo.catalogo(), 0
    for n in range(1, hasta_turno + 1):
        est = Estado(ctx.store.dataframe())          # una lectura por turno: las AMO previstas dependen de los turnos anteriores
        fecha = plan.fecha_de(grupo, n).isoformat()
        for e in plan.estudiantes(grupo):
            t = e["turnos"].get(n)
            if not t or t["fase"] != "practica" or t["modulo"] not in cat.modulos:
                continue
            clave = amo.clave_turno(cat, t["modulo"], t["fase"], t.get("orden"))
            base = dict(fecha=fecha, grupo=grupo, n=n, est_id=e["id"], modulo=t["modulo"], instructor=INSTRUCTOR_DEMO)
            for x in amo.previstas(cat, est, e["id"], t["modulo"], clave, n):
                r = _azar(e["id"], n, x.id)
                estado = "R" if r < 0.55 else "S" if r < 0.80 else "O" if r < 0.90 else "NP"
                acciones.registrar_amo(ctx, amo_id=x.id, estado=estado, puesto=t.get("puesto", ""), **base)
                n_ev += 1
            acciones.registrar_retro(ctx, fortaleza="Aplicó el procedimiento completo y comunicó con claridad.",
                                     mejora="Verificar todos los pasos antes de autorizar el paso.",
                                     compromiso="Revisará el listado completo antes de cada decisión.", chips=[], **base)
            n_ev += 1
    return n_ev
