import json

import pandas as pd

from eaet_tablet import acciones, transporte
from eaet_tablet.eventos import Estado, EventStore


def poblar(ctx):
    for i in range(1, 6):
        acciones.registrar_asistencia(ctx, fecha="2027-01-04", grupo="1", n=1, est_id=f"G1-00{i}", modulo="M1",
                                      estado="presente" if i % 2 else "atraso", instructor="T")
    eid = "G1-001|M3|T2|P|1"
    for ind, v in (("M3.1.1", 3), ("M3.1.1", 2), ("M3.1.2", 1)):
        acciones.registrar_marca(ctx, eval_id=eid, indicador=ind, nivel=v, fecha="2027-01-05", grupo="1", n=2,
                                 est_id="G1-001", modulo="M3", instructor="T")
    acciones.registrar_observacion(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-002", modulo="M1",
                                   categoria="mejora", chips=["Se distrae"], texto="x", instructor="T")
    acciones.confirmar_sin_novedad(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-003", modulo="M1", instructor="T")
    acciones.registrar_conductual(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-004", modulo="M1", conducta_id="B03",
                                  nivel="ED", chips=["Se ausentó del puesto sin avisar."], texto="", instructor="T")


def test_compactar_reduce_filas(ctx):
    poblar(ctx)
    df = ctx.store.sin_enviar()
    filas, ids = transporte.compactar(df)
    assert len(ids) == len(df) == 11
    tipos = sorted(f.tipo for f in filas)
    assert tipos == ["asistencia_turno", "conductual_turno", "evaluacion_marcas", "observacion", "sin_novedad_turno"]
    assert len(filas) < len(df)


def test_compactar_conserva_solo_la_ultima_version(ctx):
    poblar(ctx)
    filas, _ = transporte.compactar(ctx.store.sin_enviar())
    marcas = next(f for f in filas if f.tipo == "evaluacion_marcas")
    items = marcas.payload["items"]
    assert len(items) == 2 and next(i for i in items if i["payload"]["indicador"] == "M3.1.1")["payload"]["nivel"] == 2


def test_ida_y_vuelta_via_csv_reproduce_el_estado(ctx, tmp_path):
    poblar(ctx)
    filas, _ = transporte.compactar(ctx.store.sin_enviar())
    csv = pd.DataFrame([f.a_fila() for f in filas]).to_csv(index=False)
    nuevo = EventStore(tmp_path / "otro.sqlite")
    r = transporte.restaurar_desde_csv(nuevo, csv)
    assert r["filas"] == 5 and r["eventos_nuevos"] > 0
    a, b = Estado(ctx.store.dataframe()), Estado(nuevo.dataframe())
    assert b.asistencia("G1-001", "2027-01-04") == "presente" and b.asistencia("G1-002", "2027-01-04") == "atraso"
    assert b.marcas("G1-001|M3|T2|P|1") == {"M3.1.1": 2, "M3.1.2": 1}
    assert b.sin_novedad("G1-003", "2027-01-04")
    assert [o["conducta_id"] for o in b.conductual("G1-004")] == ["B03"]
    assert len(b.registros("observacion", "G1-002")) == 1
    assert nuevo.contar()["sin_enviar"] == 0
    # idempotente
    assert transporte.restaurar_desde_csv(nuevo, csv)["eventos_nuevos"] == 0


def test_restaurar_csv_invalido(store):
    import pytest
    with pytest.raises(ValueError):
        transporte.restaurar_desde_csv(store, "a,b\n1,2\n")


def test_publicar_sin_url_no_falla():
    ok, det = transporte.publicar({"tipo": "prueba"})
    assert ok is False and "modo local" in det


class _Resp:
    status_code = 200


def test_publicar_envia_json_con_clave(monkeypatch):
    visto = {}
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/abc")
    monkeypatch.setenv("WEBHOOK_CLAVE", "secreta")
    monkeypatch.setattr(transporte.requests, "post", lambda url, json=None, timeout=None: visto.update(url=url, body=json) or _Resp())
    ok, det = transporte.publicar({"tipo": "prueba"})
    assert ok and visto["url"] == "https://hook.example/abc"
    assert visto["body"]["clave"] == "secreta" and visto["body"]["tipo"] == "prueba"


def test_enviar_lote_marca_enviados_solo_si_ok(ctx, monkeypatch):
    poblar(ctx)
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/abc")
    cuerpos = []
    estado = {"ok": False}

    class R:
        @property
        def status_code(self):
            return 200 if estado["ok"] else 500
    monkeypatch.setattr(transporte.requests, "post", lambda url, json=None, timeout=None: cuerpos.append(json) or R())
    ok, det, n = transporte.enviar_lote(ctx.store, tipo="cierre_turno", extra={"asunto": "A"})
    assert not ok and ctx.store.contar()["sin_enviar"] == 11
    estado["ok"] = True
    ok, det, n = transporte.enviar_lote(ctx.store, tipo="cierre_turno", extra={"asunto": "A"})
    assert ok and n == 5 and ctx.store.contar()["sin_enviar"] == 0
    cuerpo = cuerpos[-1]
    assert cuerpo["tipo"] == "cierre_turno" and "lote" not in cuerpo       # en el cable viaja como matriz JSON
    filas = json.loads(cuerpo["v_eventos"])
    assert len(filas) == 5 and all(len(f) == len(transporte.EVENTOS_COLS) for f in filas)
    assert all(isinstance(v, (str, int, float)) for f in filas for v in f)  # filas planas
    json.dumps(cuerpo)  # serializable


def test_para_sheets_arma_matrices_en_el_orden_de_las_columnas():
    ev = {c: "" for c in transporte.EVENTOS_COLS}
    ev.update(event_id="e1", tipo="x", turno=3, payload_json='{"a":1}')
    p = transporte.para_sheets({"tipo": "cierre_turno", "lote": [ev], "asunto": "A",
                                "hoja_vida": [{"nombre": "A", "nota": None, "n": 2}, {"nombre": "B", "nota": 5.5, "n": 3}]})
    assert "lote" not in p and "hoja_vida" not in p and p["asunto"] == "A"
    assert json.loads(p["v_eventos"]) == [["e1", "", "x", "", "", "", 3, "", "", "", '{"a":1}']]
    assert json.loads(p["v_hoja_vida"]) == [["A", "", 2], ["B", 5.5, 3]]
    # evaluación: fila + evento; incidente: fila + evento; lo demás no lleva matrices
    fila = {"fecha": "2027-01-05", "nota": 5.5, "pct": None}
    pe = transporte.para_sheets({"tipo": "evaluacion_final", "evento": ev, "fila": fila})
    assert json.loads(pe["v_evaluaciones"]) == [["2027-01-05", 5.5, ""]] and len(json.loads(pe["v_eventos"])) == 1
    assert "v_incidentes" not in pe
    pi = transporte.para_sheets({"tipo": "incidente", "evento": ev, "fila": fila, "alerta": "NO"})
    assert "v_incidentes" in pi and "v_evaluaciones" not in pi and pi["alerta"] == "NO"
    assert not any(k.startswith("v_") for k in transporte.para_sheets({"tipo": "prueba", "mensaje": "hola"}))
    assert "v_eventos" not in transporte.para_sheets({"tipo": "respaldo", "lote": []})   # sin filas, sin escritura


def test_incidente_grave_arma_alerta_inmediata(ctx, monkeypatch):
    enviados = []
    monkeypatch.setattr(transporte, "enviar_inmediato", lambda store, ev, extra=None, asincrono=True: enviados.append((ev, extra)))
    acciones.registrar_incidente(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-001", modulo="M1", nombre="Ana", cat_id="INC11",
                                 texto="Acoso", gravedad="gravisima", descripcion="detalle", conducta_id="B14", instructor="T")
    acciones.registrar_incidente(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-002", modulo="M1", nombre="Beto", cat_id="INC01",
                                 texto="Abandona el puesto", gravedad="leve", descripcion="", conducta_id="B03", instructor="T")
    (ev1, x1), (ev2, x2) = enviados
    assert x1["alerta"] == "SI" and "GRAVISIMA" in x1["alerta_asunto"] and x2["alerta"] == "NO" and "alerta_asunto" not in x2


def test_filas_compactas_caben_en_una_celda_de_sheets(ctx, tmp_path):
    """90 estudiantes × 14 conductas en un turno: ninguna fila supera el límite de celda de Google Sheets."""
    conds = [c.id for c in ctx.ins.conductas]
    for i in range(1, 91):
        for cid in conds:
            acciones.registrar_conductual(ctx, fecha="2027-01-04", grupo="1", n=1, est_id=f"G1-{i:03d}", modulo="M1",
                                          conducta_id=cid, nivel="ED", chips=["Comentario predefinido de ejemplo."],
                                          texto="", instructor="T")
    filas, ids = transporte.compactar(ctx.store.sin_enviar())
    cond = [f for f in filas if f.tipo == "conductual_turno"]
    assert len(cond) > 1                                            # se troceó
    assert all(len(f.a_fila()["payload_json"]) < 50_000 for f in filas)
    assert len({f.event_id for f in filas}) == len(filas)           # ids de fila distintos
    csv = pd.DataFrame([f.a_fila() for f in filas]).to_csv(index=False)
    nuevo = EventStore(tmp_path / "grande.sqlite")
    transporte.restaurar_desde_csv(nuevo, csv)
    assert len(Estado(nuevo.dataframe()).conductual("G1-090")) == len(conds)


def test_respaldo_automatico_respeta_intervalo_y_pendientes(ctx, monkeypatch):
    enviados = []
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/x")
    monkeypatch.setattr(transporte, "publicar", lambda payload, timeout=12.0: (enviados.append(payload) or True, "HTTP 200"))
    monkeypatch.setitem(transporte._ultimo_auto, "t", 0.0)
    # sin eventos pendientes: no envía
    assert transporte.respaldo_automatico(ctx.store, 30, "T", asincrono=False) is False
    # con eventos y pasado el intervalo: envía una vez
    monkeypatch.setitem(transporte._ultimo_auto, "t", 0.0)
    poblar(ctx)
    assert transporte.respaldo_automatico(ctx.store, 30, "T", asincrono=False) is True
    assert enviados and enviados[0]["tipo"] == "respaldo" and enviados[0]["lote"]
    assert ctx.store.contar()["sin_enviar"] == 0
    # dentro del intervalo: no vuelve a enviar
    acciones.registrar_observacion(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-005", modulo="M1",
                                   categoria="mejora", chips=[], texto="otra", instructor="T")
    assert transporte.respaldo_automatico(ctx.store, 30, "T", asincrono=False) is False
    # desactivado
    assert transporte.respaldo_automatico(ctx.store, 0, "T", asincrono=False) is False


def test_enviar_lote_en_varias_llamadas_y_reenviar_todo(ctx, monkeypatch):
    enviados = []
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/x")
    monkeypatch.setattr(transporte, "publicar", lambda payload, timeout=12.0: (enviados.append(payload) or True, "HTTP 200"))
    poblar(ctx)
    ok, det, n = transporte.enviar_lote(ctx.store, tipo="cierre_turno", extra={"instructor": "T", "informe_html": "x"}, max_filas=2)
    assert ok and n == 5 and [e["tipo"] for e in enviados] == ["cierre_turno", "respaldo", "respaldo"]
    assert sum(len(e["lote"]) for e in enviados) == 5 and "informe_html" in enviados[0] and "informe_html" not in enviados[1]
    assert ctx.store.contar()["sin_enviar"] == 0
    enviados.clear()
    ok, det, n = transporte.reenviar_todo(ctx.store, "T")
    assert ok and n == 5 and enviados[0]["recuperacion"] == "SI" and ctx.store.contar()["sin_enviar"] == 0
    # si una llamada falla, nada se marca como enviado
    poblar2 = lambda: acciones.registrar_observacion(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-005", modulo="M1",
                                                      categoria="mejora", chips=[], texto="z", instructor="T")
    poblar2()
    monkeypatch.setattr(transporte, "publicar", lambda payload, timeout=12.0: (False, "HTTP 500"))
    ok, det, n = transporte.enviar_lote(ctx.store, tipo="respaldo", extra={"instructor": "T"})
    assert not ok and ctx.store.contar()["sin_enviar"] == 1


def test_reenvio_de_inmediatos_conserva_fila_y_alerta(ctx, monkeypatch):
    """Si evaluación/incidente no salieron (sin red), el reenvío debe llevar la fila de Sheets y la alerta."""
    from eaet_tablet.puntajes import calcular_evaluacion
    from eaet_tablet.acciones import constructor_extra
    enviados = []
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/x")
    monkeypatch.setenv("CORREOS_CIERRE", "a@x.cl,b@x.cl")
    monkeypatch.setattr(transporte, "_pool", type("P", (), {"submit": staticmethod(lambda f, *a, **k: f(*a, **k))})())
    monkeypatch.setattr(transporte, "publicar", lambda payload, timeout=12.0: (False, "sin red"))   # todo falla al inicio
    transporte.fijar_constructor_extra(constructor_extra(ctx))
    a = ctx.plan.alumnos_del_turno("1", 16)
    ev_al = next(x for x in a if x["fase"] == "evaluacion")
    mod = ctx.ins.modulos[ev_al["modulo"]]
    marcas = {i.id: 3 for i in mod.indicadores(None)}
    res = calcular_evaluacion(ctx.ins, ev_al["modulo"], marcas, None)
    base = dict(fecha="2027-02-02", grupo="1", n=16, est_id=ev_al["id"], modulo=ev_al["modulo"], instructor="T")
    acciones.finalizar_evaluacion(ctx, eval_id=f"{ev_al['id']}|{ev_al['modulo']}|T16|E|1", resultado=res.a_dict(), marcas=marcas,
                                  rama=None, chips=["x"], texto="ok", resumen="r", nombre=ev_al["nombre"], **base)
    acciones.registrar_incidente(ctx, nombre=ev_al["nombre"], cat_id="INC07", texto="No acata una instrucción del instructor",
                                 gravedad="grave", descripcion="d", conducta_id="B13", **base)
    assert ctx.store.contar()["sin_enviar"] >= 2
    # vuelve la red
    monkeypatch.setattr(transporte, "publicar", lambda payload, timeout=12.0: (enviados.append(payload) or True, "HTTP 200"))
    assert transporte.reenviar_pendientes_inmediatos(ctx.store) == 2
    por_tipo = {e["tipo"]: e for e in enviados}
    assert por_tipo["evaluacion_final"]["fila"]["nombre"] == ev_al["nombre"] and por_tipo["evaluacion_final"]["fila"]["aprobado"] == "SI"
    inc = por_tipo["incidente"]
    assert inc["alerta"] == "SI" and inc["destinatarios"] == "a@x.cl,b@x.cl" and inc["fila"]["gravedad"] == "grave"


def test_lote_no_lleva_eventos_inmediatos(ctx, monkeypatch):
    """Evaluaciones e incidentes viajan solo por su ruta (con fila/alerta); el lote de cierre no los duplica."""
    enviados = []
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/x")
    monkeypatch.setattr(transporte, "publicar", lambda payload, timeout=12.0: (enviados.append(payload) or True, "HTTP 200"))
    transporte.fijar_constructor_extra(None)
    poblar(ctx)
    acciones.registrar_incidente(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-002", modulo="M1", nombre="X",
                                 cat_id="INC01", texto="Abandona el puesto sin autorización", gravedad="leve",
                                 descripcion="", conducta_id="B03", instructor="T")
    enviados.clear()
    transporte.enviar_lote(ctx.store, tipo="cierre_turno", extra={"instructor": "T"})
    lote = [f for e in enviados if e["tipo"] in ("cierre_turno", "respaldo") for f in e["lote"]]
    assert all(f["tipo"] != "incidente" for f in lote)
