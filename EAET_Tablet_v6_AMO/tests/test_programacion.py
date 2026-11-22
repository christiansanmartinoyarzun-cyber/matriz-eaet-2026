"""El plan sale del Excel de programación y cumple las reglas de negocio del proyecto."""
import json
from collections import Counter
from pathlib import Path

import openpyxl
import pytest

from eaet_tablet import programacion
from eaet_tablet.turnos import Plan

RAIZ = Path(__file__).resolve().parent.parent
EXCEL = RAIZ / "data" / "fuente" / "PROGRAMACION_EAET_2027_FINAL.xlsx"
LISTAS_G1 = "G1 LISTAS DIARIAS"


@pytest.fixture(scope="session")
def importado():
    return programacion.importar(EXCEL)


def test_el_excel_se_importa_sin_errores(importado):
    plan, inf = importado
    assert inf.errores == 0 and inf.avisos == 0 and len(inf.items) == 15
    assert plan["version"] == 2 and plan["turnos_por_estudiante"] == 29


def test_plan_json_es_el_que_sale_del_excel(importado):
    plan, _ = importado
    guardado = json.loads((RAIZ / "data" / "plan.json").read_text(encoding="utf-8"))
    for d in (plan, guardado):
        d["origen"].pop("generado")
    assert plan == guardado, "data/plan.json no corresponde al Excel: ejecute scripts/importar_excel_programacion.py"


def test_168_estudiantes_por_grupo_y_seccion(plan):
    assert (len(plan.estudiantes("1")), len(plan.estudiantes("2"))) == (82, 86)
    sec = {g: Counter(e["seccion"] for e in plan.estudiantes(g)) for g in plan.grupos}
    assert sec["1"] == {"1": 24, "2": 29, "4": 29} and sec["2"] == {"3": 23, "5": 32, "6": 31}
    assert len({e["nombre"] for e in plan.estudiantes()}) == 168
    assert all(set(e) == {"id", "nombre", "seccion", "n_lista", "turnos"} for e in plan.data["grupos"]["1"]["estudiantes"])  # sin RUT


def test_calendario_dia_dia_libre_libre(plan):
    from datetime import date
    assert plan.fechas("1")[:2] == [date(2027, 1, 4), date(2027, 1, 7)] and plan.fechas("1")[-1] == date(2027, 3, 1)
    assert plan.fechas("2")[:2] == [date(2027, 1, 5), date(2027, 1, 6)] and plan.fechas("2")[-1] == date(2027, 3, 2)
    assert not set(plan.fechas("1")) & set(plan.fechas("2"))


def test_estructura_de_turnos_por_modulo(plan):
    """Estándar = 2 prácticas + 1 evaluación · Ejercicios = 1+1 · PCS = 13+1 (evaluación desde el turno 11) · Fam. = turno 1."""
    esperado = {"M2": (2, 1), "M3": (2, 1), "M4": (2, 1), "M5": (2, 1), "M7": (1, 1), "M6": (13, 1)}
    for e in plan.estudiantes():
        assert e["turnos"][1]["modulo"] == "M1"
        for m, (p, ev) in esperado.items():
            ts = [t for t in e["turnos"].values() if t["modulo"] == m]
            assert (sum(t["fase"] == "practica" for t in ts), sum(t["fase"] == "evaluacion" for t in ts)) == (p, ev), (e["id"], m)
        pcs_ev = next(t for t in e["turnos"].values() if t["modulo"] == "M6" and t["fase"] == "evaluacion")
        assert pcs_ev["orden"] >= 11, e["id"]


def test_regla_de_oro_por_grupo(plan):
    for g in plan.grupos:
        for m in ("M2", "M3", "M4", "M5", "M7"):
            ult = max(n for e in plan.estudiantes(g) for n, t in e["turnos"].items() if t["modulo"] == m and t["fase"] == "practica")
            prim = min(n for e in plan.estudiantes(g) for n, t in e["turnos"].items() if t["modulo"] == m and t["fase"] == "evaluacion")
            assert ult < prim, (g, m)


def test_aforo_de_cada_modulo_en_cada_turno(plan):
    assert plan.aforo("1", "M4") == 10 and plan.aforo("2", "M7") == 7 and plan.aforo("2", "M6") == 44
    for g in plan.grupos:
        for n in range(1, 30):
            for m, c in Counter(a["modulo"] for a in plan.alumnos_del_turno(g, n)).items():
                if plan.aforo(g, m):
                    assert c <= plan.aforo(g, m), (g, n, m, c)


def test_topes_por_puesto_y_franja(plan):
    assert plan.tope_puesto("2", "M6", "INTERNACIONAL") == 12 and plan.tope_puesto("1", "M2", "FISCA T1") == 5
    assert plan.tope_puesto("1", "M5", "AVI T2") == 2
    for g in plan.grupos:
        for n in range(2, 30):
            for fr in ("am", "pm"):
                for (m, p), L in plan.puestos_del_turno(g, n, fr).items():
                    t = plan.tope_puesto(g, m, p)
                    assert t is None or len(L) <= t, (g, n, fr, p, len(L), t)


def test_rotacion_de_las_16_horas(plan):
    for e in plan.estudiantes():
        for t in e["turnos"].values():
            if t["modulo"] in ("M4", "M7", "M1"):
                assert t["puesto_am"] == t["puesto_pm"]
            if t["modulo"] == "M2":
                assert t["terminal_am"] != t["terminal_pm"]
            if t["modulo"] in ("M5", "M6"):
                assert t["terminal_am"] == t["terminal_pm"]


def test_dotacion_de_instructores_y_colores(plan):
    assert sum(plan.instructores(m) for m in plan.meta) == 10
    assert [plan.instructores(m) for m in ("M2", "M3", "M4", "M5", "M7", "M6")] == [1, 1, 1, 2, 1, 4]
    assert plan.color("M2") == ("#5B9BD5", "#FFFFFF") and plan.color("M6")[0] == "#F4A460" and plan.color("M5")[0] == "#FFE066"
    assert plan.orden_modulos == ["M1", "M2", "M3", "M4", "M5", "M7", "M6"]
    assert not any("CCTV" in t["puesto"] for e in plan.estudiantes() for t in e["turnos"].values())


# ── el verificador detecta errores de verdad (se altera una copia del Excel) ────────────────────────────
def _fila_turno(wb, hoja, turno, k=0):
    activo, i = False, 0
    for r in wb[hoja].iter_rows():
        a = r[0].value
        if isinstance(a, str) and a.startswith("ENTRENAMIENTO"):
            activo, i = f"TURNO {turno} de" in a, 0
        elif activo and isinstance(a, (int, float)):
            if i == k:
                return r
            i += 1


def _evaluacion_temprana(wb):
    r = _fila_turno(wb, LISTAS_G1, 3)
    r[3].value, r[4].value, r[5].value = "FISCALIZACIÓN  [E]", "FISCA T1", "FISCA T2"


def _carga_excedida(wb):
    for i in range(12):
        r = _fila_turno(wb, LISTAS_G1, 5, i)
        r[3].value, r[4].value, r[5].value = "CARGA", "CARGA (todo el turno)", "CARGA (todo el turno)"


def _sin_rotar(wb):
    r = _fila_turno(wb, LISTAS_G1, 2)
    r[5].value = r[4].value


def _rut(wb):
    w = wb["GRUPO 1 (Secc. 1-2-4)"]
    w["C3"].value = f"{w['C3'].value} 12.345.678-5"


def _cctv(wb):
    _fila_turno(wb, LISTAS_G1, 4)[4].value = "CCTV T1"


def _nombre_cambiado(wb):
    for r in wb[LISTAS_G1].iter_rows():
        if r[1].value == "Acevedo Gutiérrez, Felipe Ignacio":
            r[1].value = "Acevedo Gutiérrez, Felipe Ignacio Zeta"


@pytest.mark.parametrize("alterar,regla", [
    (_evaluacion_temprana, "Regla de oro"), (_carga_excedida, "Aforo por módulo"), (_sin_rotar, "Rotación"),
    (_rut, "RUT"), (_cctv, "CCTV"), (_nombre_cambiado, "coinciden con PANORAMA")])
def test_el_verificador_detecta_alteraciones(alterar, regla, tmp_path):
    wb = openpyxl.load_workbook(EXCEL)
    alterar(wb)
    ruta = tmp_path / "alterado.xlsx"
    wb.save(ruta)
    plan, inf = programacion.importar(ruta)
    assert plan == {} and inf.errores >= 1
    assert any(regla in i["regla"] and not i["ok"] for i in inf.items), [i["regla"] for i in inf.items if not i["ok"]]


def test_los_id_de_estudiantes_se_conservan_al_reimportar(importado):
    plan, _ = importado
    previo = json.loads(json.dumps(plan))
    g1 = previo["grupos"]["1"]["estudiantes"]
    g1[0]["id"], g1[1]["id"] = "G1-901", "G1-902"                 # ids previos «raros» deben respetarse
    nuevo, inf = programacion.importar(EXCEL, previo)
    assert inf.errores == 0
    ids = [e["id"] for e in nuevo["grupos"]["1"]["estudiantes"]]
    assert ids[:2] == ["G1-901", "G1-902"] and len(set(ids)) == 82


def test_franja_segun_la_hora():
    from datetime import time
    from eaet_tablet.turnos import franja_de
    assert [franja_de(time(h, m)) for h, m in ((8, 0), (15, 59), (16, 0), (19, 30))] == ["am", "am", "pm", "pm"]
