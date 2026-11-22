"""Genera los JSON de ejemplo que la app envía a Make (carpeta make/), con estudiantes FICTICIOS.

Sirve para dos cosas:
  1. Pegar un JSON real en Make («Redetermine data structure») y que el módulo detecte los campos.
  2. Probar el escenario de Make con «Run once» sin abrir la tablet.

Uso:  python scripts/generar_payloads_ejemplo.py
El script intercepta transporte.publicar(): nunca llama a la red.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
SALIDA = RAIZ / "make"

# ── plan reducido con nombres inventados (se fija ANTES de importar eaet_tablet) ─────────────
TMP = Path(tempfile.mkdtemp(prefix="eaet_payloads_"))
plan_real = json.loads((RAIZ / "data" / "plan.json").read_text(encoding="utf-8"))
mini = json.loads(json.dumps(plan_real))
G, N = "1", 16


def _elige_turno(plan_json) -> tuple[int, str, str, str]:
    """Primer turno >= 16 del grupo 1 donde alguien evalúa y al menos dos practican (ejemplo realista)."""
    ests = plan_json["grupos"][G]["estudiantes"]
    for n in range(N, 30):
        ev = [e["id"] for e in ests if e["turnos"][n - 1]["fase"] == "evaluacion"]
        pr = [e["id"] for e in ests if e["turnos"][n - 1]["fase"] == "practica"]
        if ev and len(pr) >= 2:
            return n, ev[0], pr[0], pr[1]
    raise SystemExit("El plan no tiene un turno con evaluación y práctica a la vez")


N, _id_ev, _id_p1, _id_p2 = _elige_turno(plan_real)
NOMBRES = {_id_ev: "ESTUDIANTE EJEMPLO UNO", _id_p1: "ESTUDIANTE EJEMPLO DOS", _id_p2: "ESTUDIANTE EJEMPLO TRES"}
for g, datos in mini["grupos"].items():
    ests = [e for e in datos["estudiantes"] if (g == G and e["id"] in NOMBRES)]
    for e in ests:
        e["nombre"] = NOMBRES[e["id"]]
        e["seccion"] = "A"
    datos["estudiantes"] = ests
(TMP / "plan.json").write_text(json.dumps(mini, ensure_ascii=False), encoding="utf-8")
os.environ.update(EAET_PLAN=str(TMP / "plan.json"), EAET_DB=str(TMP / "e.sqlite"), WEBHOOK_URL="https://hook.make.example/ejemplo",
                  WEBHOOK_CLAVE="CLAVE-DE-EJEMPLO", CORREOS_CIERRE="coordinacion@ejemplo.cl,jefatura@ejemplo.cl")

from eaet_tablet import acciones, hoja_vida, informes, transporte  # noqa: E402
from eaet_tablet.acciones import Contexto  # noqa: E402
from eaet_tablet.config import AJUSTES, RUTA_PLAN  # noqa: E402
from eaet_tablet.eventos import Evento, EventStore  # noqa: E402
from eaet_tablet.instrumentos import cargar  # noqa: E402
from eaet_tablet.puntajes import calcular_evaluacion  # noqa: E402
from eaet_tablet.turnos import Plan  # noqa: E402

capturados: list[dict] = []   # lo que viaja por el cable (con matrices v_*)
crudos: list[dict] = []       # el mismo envío antes de convertirlo (trae fila/evento para armar plantillas)


def _publicar(payload: dict, timeout: float = 12.0):
    crudos.append(payload)
    # igual que transporte.publicar: lo que realmente viaja por el cable (con las matrices v_* para la API de Sheets)
    capturados.append({"clave": AJUSTES.webhook_clave, "enviado_en": "2027-02-02T19:41:07-03:00", **transporte.para_sheets(payload)})
    return True, "HTTP 200"


transporte.publicar = _publicar

plan, ins = Plan.cargar(RUTA_PLAN), cargar()
store = EventStore(TMP / "e.sqlite")
ctx = Contexto(plan, ins, store)
INST = "Instructor Ejemplo"
FECHA = plan.fecha_de(G, N).isoformat()
alumnos = plan.alumnos_del_turno(G, N)
ev_al = next(a for a in alumnos if a["fase"] == "evaluacion")
otros = [a for a in alumnos if a["id"] != ev_al["id"]]


def base(a):
    return dict(fecha=FECHA, grupo=G, n=N, est_id=a["id"], modulo=a["modulo"], instructor=INST)


# 1) asistencia
for a, estado in zip(alumnos, ["presente", "atraso", "presente"]):
    acciones.registrar_asistencia(ctx, fecha=FECHA, grupo=G, n=N, est_id=a["id"], modulo=a["modulo"], estado=estado, instructor=INST)

# 2) evaluación completa del estudiante en turno de evaluación (marcas variadas)
mod = ins.modulos[ev_al["modulo"]]
eval_id = f"{ev_al['id']}|{ev_al['modulo']}|T{N}|E|1"
niveles = [3, 3, 2, 3, 2, 3, 3, 3, 1, 3, 3, 2, 3, 3]
marcas = {}
for i, ind in enumerate(mod.indicadores(None)):
    marcas[ind.id] = niveles[i % len(niveles)]
    acciones.registrar_marca(ctx, eval_id=eval_id, indicador=ind.id, nivel=marcas[ind.id], **base(ev_al))
chips = [mod.competencias[0].mejorar[0], "⭐ " + mod.competencias[0].destacar[0]]
acciones.registrar_comentarios(ctx, eval_id=eval_id, chips=chips, texto="Buen desempeño general.", rama=None, **base(ev_al))
res = calcular_evaluacion(ins, ev_al["modulo"], marcas, None)
fb = informes.texto_retroalimentacion(ins, ev_al["modulo"], res, chips)
resumen = "Fortalezas: " + (", ".join(fb["fortalezas"]) or "—") + ". A reforzar: " + (", ".join(fb["reforzar"]) or "—") + "."
acciones.finalizar_evaluacion(ctx, eval_id=eval_id, resultado=res.a_dict(), marcas=marcas, rama=None, chips=chips,
                              texto="Buen desempeño general.", resumen=resumen, nombre=ev_al["nombre"], **base(ev_al))

# 3) conducta, reconocimiento, incidente grave (genera alerta) y confirmación «sin novedades»
o1, o2 = otros[0], otros[1]
acciones.registrar_conductual(ctx, conducta_id="B03", nivel="ED", chips=["Se ausenta brevemente sin avisar."], texto="", **base(o1))
acciones.registrar_felicitacion(ctx, cat_id="FEL03", texto="Apoyo a compañeros", descripcion="Ayudó a un compañero con el equipo.", **base(o2))
acciones.registrar_incidente(ctx, nombre=o1["nombre"], cat_id="INC07", texto="No acata una instrucción del instructor",
                             gravedad="grave", descripcion="Se le indicó retomar el puesto y no lo hizo de inmediato.",
                             conducta_id="B13", **base(o1))
acciones.confirmar_sin_novedad(ctx, **base(o2))

# 4) cierre de turno (replica la lógica de views/cierre.py)
from eaet_tablet.eventos import Estado  # noqa: E402

est = Estado(store.dataframe())
from datetime import date  # noqa: E402

fichas = {a["id"]: hoja_vida.construir(ins, plan, est, a["id"], date.fromisoformat(FECHA)) for a in alumnos}
kpis = {"presentes": 2, "atrasos": 1, "ausentes": 0, "sin_marcar": 0, "evaluaciones": 1, "incidentes": 1, "felicitaciones": 1}
snaps = [hoja_vida.fila_snapshot(ins, fichas[a["id"]], FECHA) for a in alumnos]
store.agregar(Evento("cierre_turno", {"kpis": kpis, "pendientes": {"sin_marcar": 0, "evaluaciones_abiertas": 0}},
                     clave=f"cierre|{G}|{FECHA}", fecha=FECHA, grupo=G, turno=N, instructor=INST))
informe_html = "<html><body><h1>Informe de cierre (el HTML completo viaja aquí; recortado en este ejemplo)</h1></body></html>"
extra = {"asunto": f"[EAET] Cierre de turno {FECHA} · Grupo {G} · Turno {N}", "destinatarios": AJUSTES.correos_cierre,
         "informe_html": informe_html, "kpis": kpis, "grupo": G, "fecha": FECHA, "turno": N, "instructor": INST, "hoja_vida": snaps}
transporte.enviar_lote(store, tipo="cierre_turno", extra=extra)

# ── guardar ejemplos ─────────────────────────────────────────────────────────────────────────────
por_tipo, por_crudo = {}, {}
for p in capturados:
    por_tipo.setdefault(p["tipo"], p)
for p in crudos:
    por_crudo.setdefault(p["tipo"], p)
SALIDA.mkdir(exist_ok=True)
nombres = {"evaluacion_final": "payload_ejemplo_evaluacion_final.json", "incidente": "payload_ejemplo_incidente_alerta.json",
           "cierre_turno": "payload_ejemplo_cierre_turno.json"}
for tipo, archivo in nombres.items():
    (SALIDA / archivo).write_text(json.dumps(por_tipo[tipo], ensure_ascii=False, indent=2), encoding="utf-8")
    print("escrito", archivo, f"({len(json.dumps(por_tipo[tipo]))} bytes)")

# ── plantillas de Google Sheets (solo encabezados; se importan como CSV a cada pestaña) ──────────
import csv  # noqa: E402

from eaet_tablet.eventos import COLUMNAS  # noqa: E402

PLANT = SALIDA / "plantillas_sheets"
PLANT.mkdir(exist_ok=True)
cabeceras = {
    "eventos": [c if c != "payload" else "payload_json" for c in COLUMNAS],
    "evaluaciones": list(por_crudo["evaluacion_final"]["fila"].keys()),
    "incidentes": list(por_crudo["incidente"]["fila"].keys()),
    "hoja_vida": list(snaps[0].keys()),
}
for nombre, cols in cabeceras.items():
    with open(PLANT / f"{nombre}.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(cols)
    print("plantilla", nombre, len(cols), "columnas")

# ── muestra «unión» para crear la estructura de datos del webhook en Make (una sola vez) ─────────
cierre = por_tipo["cierre_turno"]
union = {
    "clave": "CLAVE-DE-EJEMPLO", "enviado_en": "2027-02-02T19:41:07-03:00", "tipo": "cierre_turno",
    "mensaje": "texto (solo en tipo=prueba)", "automatico": "SI", "recuperacion": "SI",
    "alerta": "SI", "alerta_asunto": por_tipo["incidente"]["alerta_asunto"], "alerta_html": por_tipo["incidente"]["alerta_html"],
    "destinatarios": AJUSTES.correos_cierre,
    "asunto": cierre["asunto"], "informe_html": "<html>…</html>", "kpis": cierre["kpis"],
    "grupo": "1", "fecha": FECHA, "turno": N, "instructor": INST,
    # matrices JSON (texto) que Make envía tal cual a la API de Google Sheets
    "v_eventos": cierre["v_eventos"], "v_evaluaciones": por_tipo["evaluacion_final"]["v_evaluaciones"],
    "v_incidentes": por_tipo["incidente"]["v_incidentes"], "v_hoja_vida": cierre["v_hoja_vida"],
}
(SALIDA / "payload_estructura_completa.json").write_text(json.dumps(union, ensure_ascii=False, indent=2), encoding="utf-8")
print("escrito payload_estructura_completa.json")
