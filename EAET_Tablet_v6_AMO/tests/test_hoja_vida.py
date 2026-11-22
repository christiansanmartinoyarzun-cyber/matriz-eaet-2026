from datetime import date

from eaet_tablet import acciones, hoja_vida
from eaet_tablet.eventos import Estado
from eaet_tablet.puntajes import banda_asistencia, banda_atrasos, resumen_asistencia, resumen_conductual

EST = "G1-001"


def asistir(ctx, estados: dict):
    for fecha, estado in estados.items():
        acciones.registrar_asistencia(ctx, fecha=fecha, grupo="1", n=1, est_id=EST, modulo="M1", estado=estado, instructor="T")


def E(ctx):
    return Estado(ctx.store.dataframe())


def test_bandas_asistencia_y_atrasos_del_anexo_b(ins):
    assert [banda_asistencia(ins, p) for p in (100, 99, 80, 79, 10)] == [3, 2, 2, 1, 1]
    assert banda_asistencia(ins, 0, ningun_dia=True) == 0
    assert [banda_atrasos(ins, n) for n in (0, 1, 4, 5, 7, 8)] == [3, 2, 2, 1, 1, 0]


def test_resumen_asistencia(ctx, ins):
    asistir(ctx, {"2027-01-04": "presente", "2027-01-05": "atraso", "2027-01-08": "ausente", "2027-01-09": "justificado"})
    r = resumen_asistencia(ins, E(ctx), EST)
    assert r["marcados"] == 4 and r["asistidos"] == 2 and r["pct"] == 50.0
    assert r["atrasos"] == 1 and r["ausencias"] == 1 and r["justificadas"] == 1
    assert r["puntaje_asistencia"] == 1 and r["puntaje_atrasos"] == 2


def obs(ctx, fecha, conducta, nivel):
    acciones.registrar_conductual(ctx, fecha=fecha, grupo="1", n=1, est_id=EST, modulo="M1", conducta_id=conducta,
                                  nivel=nivel, chips=[], texto="", instructor="T")


def test_conductual_siempre_logrado_con_dias_confirmados(ctx, ins):
    for d in ("2027-01-04", "2027-01-05", "2027-01-08"):
        acciones.confirmar_sin_novedad(ctx, fecha=d, grupo="1", n=1, est_id=EST, modulo="M1", instructor="T")
    r = resumen_conductual(ins, E(ctx), EST)
    assert all(v["puntaje"] == 3 for v in r["por_conducta"].values())


def test_conductual_un_no_logrado_baja_la_equivalencia(ctx, ins):
    for d in ("2027-01-04", "2027-01-05", "2027-01-08", "2027-01-09"):
        acciones.confirmar_sin_novedad(ctx, fecha=d, grupo="1", n=1, est_id=EST, modulo="M1", instructor="T")
    obs(ctx, "2027-01-05", "B03", "NL")
    r = resumen_conductual(ins, E(ctx), EST)
    b03 = r["por_conducta"]["B03"]
    assert b03["n_nl"] == 1 and b03["puntaje"] < 3
    assert r["por_conducta"]["B01"]["puntaje"] == 3


def test_sin_datos_no_inventa_notas(ctx, ins):
    r = resumen_conductual(ins, E(ctx), EST)
    assert r["nota"] is None and all(v["puntaje"] is None for v in r["por_conducta"].values())


def test_incidente_grave_marca_conducta_y_deja_semaforo_rojo(ctx, ins, plan):
    asistir(ctx, {"2027-01-04": "presente"})
    acciones.registrar_incidente(ctx, fecha="2027-01-04", grupo="1", n=1, est_id=EST, modulo="M1", nombre="X", cat_id="INC07",
                                 texto="No acata una instrucción del instructor", gravedad="grave", descripcion="",
                                 conducta_id="B13", instructor="T")
    est = E(ctx)
    assert any(o["conducta_id"] == "B13" and o["nivel"] == "NL" and o["origen"] == "incidente" for o in est.conductual(EST))
    f = hoja_vida.construir(ins, plan, est, EST, date(2027, 1, 4))
    assert f["semaforo"] == "rojo" and any("incidente" in a for a in f["alertas"])


def test_semaforo_verde_y_amarillo_por_atrasos(ctx, ins, plan):
    asistir(ctx, {"2027-01-04": "presente"})
    assert hoja_vida.construir(ins, plan, E(ctx), EST, date(2027, 1, 4))["semaforo"] == "verde"
    asistir(ctx, {"2027-01-05": "atraso", "2027-01-08": "atraso"})
    assert hoja_vida.construir(ins, plan, E(ctx), EST, date(2027, 1, 9))["semaforo"] == "amarillo"


def test_ficha_progreso_y_snapshot(ctx, ins, plan):
    asistir(ctx, {"2027-01-04": "presente", "2027-01-07": "presente"})       # turnos 1 y 2 del grupo 1
    f = hoja_vida.construir(ins, plan, E(ctx), EST, date(2027, 1, 7))
    assert f["turnos_programados"] == 2 and f["turnos_asistidos"] == 2 and f["por_modulo"]["M2"]["practicas_asistidas"] == 1
    fila = hoja_vida.fila_snapshot(ins, f, "2027-01-07")
    assert fila["estudiante_id"] == EST and fila["asistencia_pct"] == 100.0 and "nota_M3" in fila
    assert all(not isinstance(v, (dict, list)) for v in fila.values())  # fila plana para Sheets


def test_linea_de_tiempo_ordenada(ctx, ins):
    acciones.registrar_felicitacion(ctx, fecha="2027-01-04", grupo="1", n=1, est_id=EST, modulo="M1", cat_id="FEL01",
                                    texto="Detección destacada", descripcion="", instructor="T")
    acciones.registrar_observacion(ctx, fecha="2027-01-05", grupo="1", n=2, est_id=EST, modulo="M3", categoria="mejora",
                                   chips=["Se distrae"], texto="", instructor="T")
    tl = hoja_vida.linea_de_tiempo(ins, E(ctx), EST)
    assert [x["tipo"] for x in tl] == ["observacion", "felicitacion"]
