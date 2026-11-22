import pytest

from eaet_tablet.puntajes import NA, calcular_evaluacion, nota_desde_porcentaje, nota_final

KW = dict(exigencia=0.6)


@pytest.mark.parametrize("pct,esperado", [(0.0, 1.0), (0.6, 4.0), (1.0, 7.0), (0.3, 2.5), (0.8, 5.5), (0.9, 6.3)])
def test_nota_desde_porcentaje(pct, esperado):
    assert nota_desde_porcentaje(pct, **KW) == esperado


def test_redondeo_half_up():
    assert nota_desde_porcentaje(0.65, **KW) == 4.4  # 4.375 → 4.4 (no 4.4 por banquero ni 4.3)


def marcas_todas(ins, modulo, nivel, rama=None):
    return {i.id: nivel for i in ins.modulos[modulo].indicadores(rama)}


def test_todo_logrado_es_siete(ins):
    r = calcular_evaluacion(ins, "M6", marcas_todas(ins, "M6", 3))
    assert r.completo and r.nota == 7.0 and r.aprobado and not r.criticos_en_cero


def test_todo_en_desarrollo_reprueba(ins):
    r = calcular_evaluacion(ins, "M6", marcas_todas(ins, "M6", 1))
    assert r.nota is not None and r.nota < 4.0 and r.aprobado is False


def test_critico_en_cero_topa_la_nota(ins):
    m = marcas_todas(ins, "M3", 3)
    crit = next(i for i in ins.modulos["M3"].indicadores() if i.critico and not i.situacional)
    m[crit.id] = 0
    r = calcular_evaluacion(ins, "M3", m)
    assert r.nota_sin_tope > 3.9 and r.nota == 3.9 and r.aprobado is False and r.criticos_en_cero == [crit.id]


def test_critico_en_uno_solo_alerta(ins):
    m = marcas_todas(ins, "M3", 3)
    crit = next(i for i in ins.modulos["M3"].indicadores() if i.critico and not i.situacional)
    m[crit.id] = 1
    r = calcular_evaluacion(ins, "M3", m)
    assert r.criticos_alerta == [crit.id] and r.nota == r.nota_sin_tope and r.aprobado


def test_incompleto_no_define_aprobacion(ins):
    m = marcas_todas(ins, "M4", 3)
    quitado = next(iter(m))
    m[quitado] = None
    r = calcular_evaluacion(ins, "M4", m)
    assert not r.completo and r.faltan == [quitado] and r.aprobado is None


def test_situacional_na_se_excluye_y_queda_pendiente(ins):
    m = marcas_todas(ins, "M3", 3)
    sit = next(i for i in ins.modulos["M3"].indicadores() if i.situacional)
    m[sit.id] = NA
    r = calcular_evaluacion(ins, "M3", m)
    assert r.completo and r.nota == 7.0 and r.situacionales_pendientes == [sit.id]


def test_na_en_indicador_no_situacional_no_vale(ins):
    m = marcas_todas(ins, "M4", 3)
    k = next(i.id for i in ins.modulos["M4"].indicadores() if not i.situacional)
    m[k] = NA
    r = calcular_evaluacion(ins, "M4", m)
    assert k in r.faltan and not r.completo


def test_peso_critico_doble(ins):
    # un solo crítico en 0 baja más que un no crítico en 0
    inds = ins.modulos["M5"].indicadores()
    crit = next(i for i in inds if i.critico)
    norm = next(i for i in inds if not i.critico and not i.situacional)
    a = marcas_todas(ins, "M5", 3); a[norm.id] = 0
    b = marcas_todas(ins, "M5", 3); b[crit.id] = 1
    ra, rb = calcular_evaluacion(ins, "M5", a), calcular_evaluacion(ins, "M5", b)
    assert ra.maximo == rb.maximo and ra.puntos == rb.maximo - 3 and rb.puntos == rb.maximo - 2 * 2


def test_m7_rama_confirmada_ignora_paso_de_amenaza_descartada(ins):
    m = marcas_todas(ins, "M7", 3, "confirmada")
    r = calcular_evaluacion(ins, "M7", m, "confirmada")
    assert r.completo and r.n_aplicables == 14 and "M7.4.4" not in m


def test_nota_final_ponderada_y_pendientes(ins):
    r = nota_final(ins, {"M2": 6.0, "M3": 5.0, "M6": 7.0})
    esperado = round((10 * 6 + 10 * 5 + 15 * 7) / 35, 1)
    assert r["nota"] == esperado and r["peso_cubierto"] == 35 and not r["completa"]
    assert set(r["pendientes"]) == {"M4", "M5", "M7", "CONDUCTUAL", "INFORME"}
    full = nota_final(ins, {k: 5.0 for k in ins.escalas["pesos_nota_final"]})
    assert full["completa"] and full["nota"] == 5.0
