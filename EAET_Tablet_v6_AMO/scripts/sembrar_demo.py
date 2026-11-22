"""Siembra una base de DEMOSTRACIÓN con datos ficticios (asistencia, prácticas, evaluaciones, conducta, incidentes).

Uso:
    python scripts/sembrar_demo.py --hasta-turno 14 --db data/demo.sqlite
    EAET_DB=data/demo.sqlite FECHA_SIMULADA=2027-01-30 streamlit run app.py

Nunca apunte esta herramienta a la base real: los datos son inventados.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eaet_tablet import acciones  # noqa: E402
from eaet_tablet.acciones import Contexto  # noqa: E402
from eaet_tablet.config import RUTA_PLAN  # noqa: E402
from eaet_tablet.eventos import EventStore  # noqa: E402
from eaet_tablet.instrumentos import cargar  # noqa: E402
from eaet_tablet.puntajes import calcular_evaluacion  # noqa: E402
from eaet_tablet.turnos import Plan  # noqa: E402


class _Buffer:
    """Acumula eventos y los inserta de una vez (mucho más rápido que uno por uno)."""
    def __init__(self, store): self.store, self.eventos = store, []
    def agregar(self, ev, **_): self.eventos.append(ev); return True
    def marcar_enviados(self, ids): pass
    def dataframe(self): self.flush(); return self.store.dataframe()
    def flush(self): self.store.agregar_muchos(self.eventos); self.eventos = []
    def __getattr__(self, k): return getattr(self.store, k)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/demo.sqlite")
    ap.add_argument("--hasta-turno", type=int, default=14)
    ap.add_argument("--semilla", type=int, default=7)
    a = ap.parse_args()
    rnd = random.Random(a.semilla)
    plan, ins = Plan.cargar(RUTA_PLAN), cargar()
    store = EventStore(a.db)
    if store.contar()["total"]:
        raise SystemExit(f"{a.db} ya tiene datos; bórrela primero si quiere volver a sembrar.")
    buf = _Buffer(store)
    ctx = Contexto(plan, ins, buf)
    ctx.store = buf
    inst = "Instructor Demo"
    conds = [c.id for c in ins.conductas]
    for g in plan.grupos:
        for n in range(1, a.hasta_turno + 1):
            fecha = plan.fecha_de(g, n).isoformat()
            for al in plan.alumnos_del_turno(g, n):
                r = rnd.random()
                estado = "presente" if r < 0.90 else "atraso" if r < 0.96 else "ausente" if r < 0.985 else "justificado"
                base = dict(fecha=fecha, grupo=g, n=n, est_id=al["id"], modulo=al["modulo"], instructor=inst)
                acciones.registrar_asistencia(ctx, fecha=fecha, grupo=g, n=n, est_id=al["id"], modulo=al["modulo"], estado=estado, instructor=inst)
                if estado in ("ausente", "justificado"):
                    continue
                m, fase = al["modulo"], al["fase"]
                if m in ins.modulos and (fase == "evaluacion" or rnd.random() < 0.35):
                    suf = "E" if fase == "evaluacion" else "P"
                    eid = f"{al['id']}|{m}|T{n}|{suf}|1"
                    habilidad = rnd.choice([0.55, 0.7, 0.8, 0.9, 0.95])
                    marcas = {}
                    for i in ins.modulos[m].indicadores():
                        x = rnd.random()
                        v = 3 if x < habilidad * 0.7 else 2 if x < habilidad else 1 if x < 0.97 else 0
                        if i.situacional and rnd.random() < 0.3:
                            v = "NA"
                        marcas[i.id] = v
                        acciones.registrar_marca(ctx, eval_id=eid, indicador=i.id, nivel=v, **base)
                    if fase == "evaluacion":
                        res = calcular_evaluacion(ins, m, marcas)
                        acciones.finalizar_evaluacion(ctx, eval_id=eid, resultado=res.a_dict(), marcas=marcas, rama=None, chips=[],
                                                      texto="", resumen="(demo)", nombre=al["nombre"], **base)
                if rnd.random() < 0.85:
                    acciones.confirmar_sin_novedad(ctx, **{k: v for k, v in base.items() if k != "fecha"}, fecha=fecha)
                if rnd.random() < 0.12:
                    c = rnd.choice(conds)
                    acciones.registrar_conductual(ctx, conducta_id=c, nivel=rnd.choice(["ED", "ED", "NL"]),
                                                  chips=[], texto="", **{k: v for k, v in base.items()})
                if rnd.random() < 0.04:
                    cat = rnd.choice(ins.conductual["felicitaciones"][:-1])
                    acciones.registrar_felicitacion(ctx, cat_id=cat["id"], texto=cat["texto"], descripcion="(demo)", **base)
                if rnd.random() < 0.015:
                    cat = rnd.choice(ins.conductual["incidentes"][:-1])
                    grav = "grave" if rnd.random() < 0.15 else "leve"
                    acciones.registrar_incidente(ctx, nombre=al["nombre"], cat_id=cat["id"], texto=cat["texto"], gravedad=grav,
                                                 descripcion="(demo)", conducta_id=cat.get("conducta"), **base)
    buf.flush()
    print(f"Base demo creada en {a.db}: {store.contar()['total']} eventos hasta el turno {a.hasta_turno}.")


if __name__ == "__main__":
    main()
