"""Convierte PROGRAMACION_EAET_*.xlsx en data/plan.json (v2) y escribe el informe de verificación.

Uso:
  python3 scripts/importar_excel_programacion.py RUTA.xlsx [--salida data/plan.json] [--informe docs/VERIFICACION_PLAN.md]
                                                  [--previo data/plan.json]   # conserva los id de estudiantes ya usados
Termina con código 1 (y no escribe el plan) si alguna regla falla.
"""
import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from eaet_tablet import programacion  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("excel")
    ap.add_argument("--salida", default=str(RAIZ / "data" / "plan.json"))
    ap.add_argument("--informe", default=str(RAIZ / "docs" / "VERIFICACION_PLAN.md"))
    ap.add_argument("--previo", default="")
    a = ap.parse_args()
    previo = json.loads(Path(a.previo).read_text(encoding="utf-8")) if a.previo and Path(a.previo).exists() else None
    plan, inf = programacion.importar(a.excel, previo)
    Path(a.informe).write_text(inf.markdown(), encoding="utf-8")
    print(inf.markdown())
    if inf.errores:
        print(f"✖ {inf.errores} regla(s) fallan: el plan NO se escribió.", file=sys.stderr)
        return 1
    programacion.escribir(plan, a.salida)
    n = {g: len(v["estudiantes"]) for g, v in plan["grupos"].items()}
    print(f"✔ plan escrito en {a.salida} · estudiantes {n} · {plan['turnos_por_estudiante']} turnos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
