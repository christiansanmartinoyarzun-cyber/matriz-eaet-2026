import re

from eaet_tablet.instrumentos import TIPOS, validar

ESPERADO = {  # descriptores de las pautas originales que deben tener trazabilidad
    "P2": range(1, 13), "P3": range(1, 12), "P4": range(1, 16), "P5": range(1, 21), "P6": range(1, 15),
}


def test_validacion_limpia(ins):
    assert validar(ins) == []


def test_pesos_suman_100(ins):
    assert sum(ins.escalas["pesos_nota_final"].values()) == 100
    assert ins.escalas["pesos_nota_final"]["CONDUCTUAL"] == 15 and ins.escalas["pesos_nota_final"]["INFORME"] == 20


def test_trazabilidad_completa_a_las_pautas_originales(ins):
    cubiertos = set()
    for m in ins.modulos.values():
        for i in m.indicadores():
            cubiertos.update(i.origen)
        cubiertos.update(x["origen"] for x in m.migrados)
    faltan = [f"{p}-{k}" for p, rango in ESPERADO.items() for k in rango if f"{p}-{k}" not in cubiertos]
    assert faltan == [], f"descriptores sin trazabilidad: {faltan}"


def test_catorce_conductas_del_anexo_b(ins):
    assert sorted(c.anexo_b for c in ins.conductas) == list(range(1, 15))
    assert len(ins.dimensiones) == 5


def test_cada_indicador_tiene_tipo_y_anclas(ins):
    for m in ins.modulos.values():
        for i in m.indicadores():
            assert i.tipo in TIPOS
            assert len(i.texto) > 20
    assert all(len(ins.escalas["anclas"][t]) == 4 for t in TIPOS)


def test_modulo_vigente_vs_borrador(ins):
    assert ins.modulos["M2"].borrador
    assert not any(ins.modulos[m].borrador for m in ("M3", "M4", "M5", "M6", "M7"))


def test_m7_ramas_excluyen_pasos_no_simulados(ins):
    m7 = ins.modulos["M7"]
    todas = {i.id for i in m7.indicadores("ambas")}
    conf = {i.id for i in m7.indicadores("confirmada")}
    desc = {i.id for i in m7.indicadores("descartada")}
    assert "M7.4.4" in todas and "M7.4.4" not in conf and "M7.4.2" not in desc
    assert len(todas) == 15


def test_ids_con_prefijo_de_modulo(ins):
    for m in ins.modulos.values():
        assert all(re.fullmatch(rf"{m.id}\.\d+\.\d+", i.id) for i in m.indicadores())
