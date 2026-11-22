from datetime import date


def test_estructura_del_plan(plan):
    assert plan.n_turnos == 29 and plan.grupos == ["1", "2"]
    assert len(plan.estudiantes("1")) == 82 and len(plan.estudiantes("2")) == 86
    assert all(len(e["turnos"]) == 29 for e in plan.estudiantes())


def test_cada_dia_trabaja_un_solo_grupo(plan):
    por_dia = {}
    for g in plan.grupos:
        for f in plan.fechas(g):
            por_dia.setdefault(f, []).append(g)
    assert all(len(v) == 1 for v in por_dia.values())
    assert plan.fecha_de("1", 1) == date(2027, 1, 4) and plan.fecha_de("2", 1) == date(2027, 1, 5)


def test_turno_de_fecha(plan):
    u = plan.turnos_de(date(2027, 1, 4))
    assert [(x.grupo, x.n) for x in u] == [("1", 1)]
    assert plan.turnos_de(date(2027, 1, 6))[0].grupo == "2"
    assert plan.turnos_de(date(2026, 12, 1)) == []


def test_fecha_operativa_fuera_de_rango(plan):
    f, sim = plan.fecha_operativa(date(2026, 10, 29))
    assert f == date(2027, 1, 4) and sim
    f, sim = plan.fecha_operativa(date(2027, 1, 4))
    assert f == date(2027, 1, 4) and not sim
    f, sim = plan.fecha_operativa(date(2027, 6, 1))
    assert sim and f == plan.rango()[1]


def test_primer_turno_es_familiarizacion_y_hay_evaluaciones(plan):
    for e in plan.estudiantes():
        assert e["turnos"][1]["modulo"] == "M1"
    cuenta = {m: 0 for m in ("M2", "M3", "M4", "M5", "M6", "M7")}
    for t in plan.estudiante("G1-001")["turnos"].values():
        if t["fase"] == "evaluacion":
            cuenta[t["modulo"]] += 1
    assert all(v == 1 for v in cuenta.values())


def test_aforo_carga_no_supera_10(plan):
    for g in plan.grupos:
        for n in range(1, 30):
            carga = [a for a in plan.alumnos_del_turno(g, n) if a["modulo"] == "M4"]
            assert len(carga) <= 10


def test_asignacion_vigente(plan):
    a = plan.asignacion("G1-001", date(2027, 1, 7))
    assert a["n"] == 2 and a["modulo"] == "M2" and a["puesto_am"] == "FISCA T2" and a["puesto_pm"] == "FISCA T1"
    assert plan.asignacion("G1-001", date(2027, 1, 5))["n"] == 1
    assert plan.asignacion("G1-001", date(2026, 1, 1))["n"] == 1
