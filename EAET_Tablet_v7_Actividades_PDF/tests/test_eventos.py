from eaet_tablet import acciones
from eaet_tablet.eventos import Estado, Evento


def asist(ctx, est, estado, fecha="2027-01-04", **kw):
    acciones.registrar_asistencia(ctx, fecha=fecha, grupo="1", n=1, est_id=est, modulo="M1", estado=estado, instructor="T")


def test_id_duplicado_no_se_inserta(store):
    e = Evento("observacion", {"texto": "x"}, estudiante_id="G1-001")
    assert store.agregar(e) and not store.agregar(e)
    assert store.contar() == {"total": 1, "sin_enviar": 1}


def test_ultimo_por_clave_gana(ctx):
    asist(ctx, "G1-001", "presente"); asist(ctx, "G1-001", "atraso")
    est = Estado(ctx.store.dataframe())
    assert est.asistencia("G1-001", "2027-01-04") == "atraso"
    assert len(est.df) == 1


def test_borrar_un_estado_con_none(ctx):
    asist(ctx, "G1-001", "presente"); asist(ctx, "G1-001", None)
    assert Estado(ctx.store.dataframe()).asistencia("G1-001", "2027-01-04") is None


def test_anulacion_revierte_a_la_version_anterior(ctx):
    asist(ctx, "G1-001", "presente"); asist(ctx, "G1-001", "ausente")
    df = ctx.store.dataframe()
    ultimo = df[df["tipo"] == "asistencia"].iloc[-1]["event_id"]
    ctx.store.agregar(Evento("anulacion", {"anula": ultimo}))
    assert Estado(ctx.store.dataframe()).asistencia("G1-001", "2027-01-04") == "presente"


def test_quitar_anula_todas_las_versiones(ctx):
    acciones.confirmar_sin_novedad(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-001", modulo="M1", instructor="T")
    assert Estado(ctx.store.dataframe()).sin_novedad("G1-001", "2027-01-04")
    acciones.confirmar_sin_novedad(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-001", modulo="M1", instructor="T", valor=False)
    assert not Estado(ctx.store.dataframe()).sin_novedad("G1-001", "2027-01-04")


def test_registros_se_acumulan(ctx):
    for i in range(3):
        acciones.registrar_observacion(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-001", modulo="M1",
                                       categoria="mejora", chips=["Se distrae"], texto=f"n{i}", instructor="T")
    assert len(Estado(ctx.store.dataframe()).registros("observacion", "G1-001")) == 3


def test_base_vacia_no_rompe(store):
    est = Estado(store.dataframe())
    assert est.asistencia("x", "y") is None and est.finales() == []
