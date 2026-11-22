"""AMO, RPD y ficha de avance (Manual del Entrenamiento en Terreno 2027)."""
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from eaet_tablet import acciones, amo, demo, transporte
from eaet_tablet.acciones import Contexto
from eaet_tablet.eventos import Estado, EventStore
from eaet_tablet.config import RUTA_DB


@pytest.fixture(scope="module")
def cat():
    return amo.catalogo()


def _est(store) -> Estado:
    return Estado(store.dataframe())


def _alumno(plan, modulo: str, orden: int | None = None, grupo: str = "1"):
    """Primer estudiante del grupo con una práctica del módulo (y orden dado); devuelve (estudiante, n, turno)."""
    for e in plan.estudiantes(grupo):
        for n, t in sorted(e["turnos"].items()):
            if t["modulo"] == modulo and t["fase"] == "practica" and (orden is None or t.get("orden") == orden):
                return e, n, t
    raise AssertionError(modulo)


def _marcar(ctx, e, n, t, grupo, ids, estado, instructor="T"):
    for i in ids:
        acciones.registrar_amo(ctx, fecha=ctx.plan.fecha_de(grupo, n).isoformat(), grupo=grupo, n=n, est_id=e["id"],
                               modulo=t["modulo"], amo_id=i, estado=estado, puesto="P", instructor=instructor)


# ── catálogo ──────────────────────────────────────────────────────────────────────────────────
def test_catalogo_coincide_con_el_manual(cat):
    cuentas = {m: (len(v.amo), len(v.criticas)) for m, v in cat.modulos.items()}
    assert cuentas == {"M1": (8, 0), "M2": (13, 4), "M3": (13, 7), "M4": (14, 2), "M5": (16, 5), "M6": (20, 9), "M7": (16, 7)}
    assert sum(n for n, _ in cuentas.values()) == 100


def test_ids_unicos_y_prefijos(cat):
    ids = [a.id for m in cat.modulos.values() for a in m.amo]
    assert len(ids) == len(set(ids))
    for m in cat.modulos.values():
        assert all(a.id.startswith(m.clave + "-") for a in m.amo)


def test_indicadores_de_las_amo_existen_en_las_pautas(cat, ins):
    todos = {i.id for mod in ins.modulos.values() for i in mod.indicadores()}
    for m in cat.modulos.values():
        for a in m.amo:
            assert set(a.indicadores) <= todos, a.id


def test_amo_criticas_son_consistentes_con_los_indicadores_criticos(cat, ins):
    """Una AMO crítica debe apoyarse en al menos un indicador crítico de la pauta (salvo las que vienen del Programa)."""
    crit = {i.id for mod in ins.modulos.values() for i in mod.indicadores() if i.critico}
    for m in cat.modulos.values():
        for a in m.criticas:
            assert set(a.indicadores) & crit or not a.indicadores, a.id


def test_cada_amo_tiene_turno_y_evidencia(cat):
    for m in cat.modulos.values():
        for a in m.amo:
            assert a.turnos and a.evidencia and a.texto


def test_claves_de_turno(cat):
    assert amo.clave_turno(cat, "M1", "familiarizacion", 1) == "T1"
    assert [amo.clave_turno(cat, "M2", "practica", o) for o in (1, 2)] == ["P1", "P2"]
    assert amo.clave_turno(cat, "M2", "evaluacion", 3) == "E"
    assert amo.clave_turno(cat, "M7", "practica", 1) == "P" and amo.clave_turno(cat, "M7", "evaluacion", 2) == "E"
    assert [amo.clave_turno(cat, "M6", "practica", o) for o in (1, 3, 4, 7, 8, 10, 11, 14)] == list("AABBCCDD")


# ── cobertura y cumplimiento del turno ────────────────────────────────────────────────────────
def test_previstas_p1_son_las_del_turno_y_criticas_primero(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M2", 1)
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    assert prev and all("P1" in a.turnos for a in prev)
    assert [a.critico for a in prev] == sorted([a.critico for a in prev], reverse=True)


def test_turno_cumplido_con_80_por_ciento_y_criticas(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M2", 1)
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    crit = [a.id for a in prev if a.critico]
    normales = [a.id for a in prev if not a.critico]
    _marcar(ctx, e, n, t, "1", crit, "R")                       # todas las críticas en R
    _marcar(ctx, e, n, t, "1", normales[:-1], "S")              # y casi todas las demás (7 de 8 = 87,5 %)
    _marcar(ctx, e, n, t, "1", normales[-1:], "NP")
    c = amo.cumplimiento_turno(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    assert c["pct"] >= 80 and not c["criticas_faltan"] and c["cumplido"] and not c["con_brecha"]


def test_critica_sin_r_o_s_deja_practica_con_brecha_aunque_pase_el_80(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M2", 1)
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    for a in prev:
        _marcar(ctx, e, n, t, "1", [a.id], "O" if a.critico else "R")     # las críticas solo observadas
    c = amo.cumplimiento_turno(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    assert c["criticas_faltan"] and c["con_brecha"] and not c["cumplido"]


def test_observada_cuenta_en_p1_pero_no_en_p2_ni_en_cobertura(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M2", 1)
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    normales = [a for a in prev if not a.critico]
    _marcar(ctx, e, n, t, "1", [a.id for a in prev if a.critico], "R")
    _marcar(ctx, e, n, t, "1", [a.id for a in normales], "O")
    est = _est(ctx.store)
    assert amo.cumplimiento_turno(cat, est, e["id"], "M2", "P1", n)["cumplido"]          # en P1 se admite O
    assert amo.cumplimiento_turno(cat, est, e["id"], "M2", "P2", n)["pct"] < 100         # en P2 no cuenta
    cob = amo.cobertura(cat, est, e["id"], "M2")
    assert cob["cubiertas"] == len([a for a in prev if a.critico])                       # la cobertura solo cuenta R o S


def test_lo_pendiente_se_arrastra_al_turno_siguiente(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M2", 1)
    prev1 = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    _marcar(ctx, e, n, t, "1", [a.id for a in prev1[1:]], "R")
    _marcar(ctx, e, n, t, "1", [prev1[0].id], "NP")
    prev2 = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P2", n + 1)
    assert prev1[0].id in [a.id for a in prev2]
    assert not {a.id for a in prev1[1:]} & {a.id for a in prev2}


def test_cobertura_y_meta_antes_de_evaluar(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M4", 1)
    todas = [a.id for a in cat.modulo("M4").amo]
    assert amo.cobertura(cat, _est(ctx.store), e["id"], "M4")["pct"] == 0
    _marcar(ctx, e, n, t, "1", todas, "R")
    cob = amo.cobertura(cat, _est(ctx.store), e["id"], "M4")
    assert cob["pct"] == 100 and cob["pct_criticas"] == 100 and cob["cumple_meta"] and not cob["brechas"]


def test_limpiar_una_marca_la_quita(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M4", 1)
    _marcar(ctx, e, n, t, "1", ["CAR-01"], "R")
    _marcar(ctx, e, n, t, "1", ["CAR-01"], None)
    assert "CAR-01" not in amo.estado_por_amo(_est(ctx.store), e["id"], "M4")


def test_cuota_pcs(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M6", 1)
    assert not amo.cuota_pcs(cat, _est(ctx.store), e["id"])["cumple"]
    todas = [a.id for a in cat.modulo("M6").amo]
    _marcar(ctx, e, n, t, "1", todas, "R")
    q = amo.cuota_pcs(cat, _est(ctx.store), e["id"])
    assert not q["falta_min"] and q["falta_criticas"]            # las críticas necesitan dos R o S
    _marcar(ctx, e, n + 3, t, "1", [a.id for a in cat.modulo("M6").criticas], "S")
    assert amo.cuota_pcs(cat, _est(ctx.store), e["id"])["cumple"]


def test_bloque_final_de_pcs_pide_todo_lo_pendiente(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M6", 11)
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M6", "D", n)
    assert {a.id for a in prev} == {a.id for a in cat.modulo("M6").amo}


# ── tres focos, ficha de avance y recomendación ───────────────────────────────────────────────
def test_focos_sugeridos_empiezan_por_un_critico_y_priorizan_lo_mas_bajo(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M3", 1)
    foc = amo.focos_sugeridos(cat, ins, _est(ctx.store), e["id"], "M3", n)
    assert len(foc) == 3 and ins.indicador(foc[0]).critico
    # el crítico con peor nivel anterior pasa primero
    crit = [i.id for i in ins.modulos["M3"].indicadores() if i.critico]
    acciones.registrar_marca(ctx, eval_id=f"{e['id']}|M3|T{n}|P|1", indicador=crit[2], nivel=0, fecha="2027-01-05", grupo="1",
                             n=n, est_id=e["id"], modulo="M3", instructor="T")
    for c in crit[:2] + crit[3:]:
        acciones.registrar_marca(ctx, eval_id=f"{e['id']}|M3|T{n}|P|1", indicador=c, nivel=3, fecha="2027-01-05", grupo="1",
                                 n=n, est_id=e["id"], modulo="M3", instructor="T")
    foc2 = amo.focos_sugeridos(cat, ins, _est(ctx.store), e["id"], "M3", n + 1)
    assert foc2[0] == crit[2]


def test_ficha_de_avance_y_recomendacion(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M3", 1)
    n2 = next(k for k, x in sorted(e["turnos"].items()) if x["modulo"] == "M3" and x["fase"] == "practica" and k > n)
    inds = ins.modulos["M3"].indicadores()
    for k, nivel in ((n, 1), (n2, 3)):
        for i in inds:
            acciones.registrar_marca(ctx, eval_id=f"{e['id']}|M3|T{k}|P|1", indicador=i.id, nivel=nivel, fecha="2027-01-05",
                                     grupo="1", n=k, est_id=e["id"], modulo="M3", instructor="T")
    _marcar(ctx, e, n, t, "1", [a.id for a in cat.modulo("M3").amo], "R")
    fa = amo.ficha_avance(cat, ins, _est(ctx.store), e["id"], "M3")
    assert fa["n_practicas"] == 2 and all(x["tendencia"] == "mejora" for x in fa["tendencias"])
    assert not fa["criticos_alerta"] and fa["sugerida"] == "listo"
    assert all(c["p_ultima"] > c["p_inicial"] for c in fa["competencias"])


def test_recomendacion_no_listo_con_critico_en_cero(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M3", 1)
    crit = [i for i in ins.modulos["M3"].indicadores() if i.critico][0]
    acciones.registrar_marca(ctx, eval_id=f"{e['id']}|M3|T{n}|P|1", indicador=crit.id, nivel=0, fecha="2027-01-05", grupo="1",
                             n=n, est_id=e["id"], modulo="M3", instructor="T")
    fa = amo.ficha_avance(cat, ins, _est(ctx.store), e["id"], "M3")
    assert fa["criticos_alerta"][0]["nivel"] == 0 and fa["sugerida"] == "no_listo"


def test_aviso_antes_de_evaluar(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M4", 1)
    av = amo.evaluacion_permitida(cat, _est(ctx.store), e["id"], "M4")
    assert av["hay_aviso"] and set(av["criticas_faltan"]) == {a.id for a in cat.modulo("M4").criticas} and not av["bloquea"]
    _marcar(ctx, e, n, t, "1", [a.id for a in cat.modulo("M4").criticas], "R")
    assert not amo.evaluacion_permitida(cat, _est(ctx.store), e["id"], "M4")["hay_aviso"]


def test_estado_rpd_y_partes(plan, ins, cat, ctx):
    e, n, t = _alumno(plan, "M2", 1)
    base = dict(fecha="2027-01-05", grupo="1", n=n, est_id=e["id"], modulo="M2", instructor="T")
    assert not amo.estado_rpd(cat, ins, _est(ctx.store), e["id"], "M2", "P1", n)["hay_algo"]
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M2", "P1", n)
    _marcar(ctx, e, n, t, "1", [a.id for a in prev], "R")
    foc = amo.focos_sugeridos(cat, ins, _est(ctx.store), e["id"], "M2", n)
    acciones.registrar_focos(ctx, indicadores=foc, **base)
    for i in foc:
        acciones.registrar_marca(ctx, eval_id=f"{e['id']}|M2|T{n}|P|1", indicador=i, nivel=2, **base)
    acciones.registrar_retro(ctx, fortaleza="a", mejora="b", compromiso="c", chips=[], **base)
    r = amo.estado_rpd(cat, ins, _est(ctx.store), e["id"], "M2", "P1", n)
    assert r["partes"] == {"C": True, "D": True, "E": True, "F": False} and not r["completo"]
    acciones.registrar_reflexion(ctx, bien="x", costo="y", distinto="z", amo_sin_dominar=[], apoyo="", confianza=3, **base)
    assert amo.estado_rpd(cat, ins, _est(ctx.store), e["id"], "M2", "P1", n)["completo"]


# ── transporte: compactación y restauración ───────────────────────────────────────────────────
def test_las_amo_viajan_compactas_y_se_restauran(plan, ins, ctx, store, tmp_path):
    e, n, t = _alumno(plan, "M2", 1)
    base = dict(fecha="2027-01-05", grupo="1", n=n, est_id=e["id"], modulo="M2", instructor="T")
    _marcar(ctx, e, n, t, "1", ["FIS-01", "FIS-02", "FIS-03"], "R")
    acciones.registrar_retro(ctx, fortaleza="a", mejora="b", compromiso="c", chips=[], **base)
    acciones.registrar_bitacora(ctx, fecha="2027-01-05", grupo="1", n=n, datos={"briefing": True}, instructor="T")
    filas, ids = transporte.compactar(store.dataframe())
    tipos = sorted(f.tipo for f in filas)
    assert "amo_turno" in tipos and "rpd_turno" in tipos and "bitacora" in tipos and "amo" not in tipos
    assert len(filas) < len(ids)
    csv = pd.DataFrame([f.a_fila() for f in filas]).to_csv(index=False)
    nuevo = EventStore(tmp_path / "restaurado.sqlite")
    transporte.restaurar_desde_csv(nuevo, csv)
    est = Estado(nuevo.dataframe())
    assert est.amo_turno(e["id"], "M2", n) == {"FIS-01": "R", "FIS-02": "R", "FIS-03": "R"}
    assert est.retro(e["id"], "M2", n)["compromiso"] == "c" and est.bitacora("2027-01-05", "1", "T")["briefing"]


# ── demostración y resúmenes ──────────────────────────────────────────────────────────────────
def test_demostracion_y_tablero(plan, ins, cat, ctx):
    demo.cargar_asistencia(ctx, "1", 4)
    assert demo.cargar_practica(ctx, "1", 4) > 500
    est = _est(ctx.store)
    tb = {(r["grupo"], r["modulo"]): r for r in amo.tablero(cat, ins, plan, est)}
    assert tb[("1", "M2")]["con_registro"] > 0 and tb[("2", "M2")]["con_registro"] == 0
    res = amo.resumen_grupo(cat, ins, plan, est, "1", 2, plan.fecha_de("1", 2).isoformat())
    assert res["estudiantes"] > 0 and res["retro_completas"] == res["estudiantes"] and 0 <= res["pct"] <= 100


# ── interfaz ──────────────────────────────────────────────────────────────────────────────────
def _abrir(fecha: date, pagina: str, monkeypatch, vista: str | None = None) -> AppTest:
    monkeypatch.setenv("FECHA_SIMULADA", fecha.isoformat())
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=120)
    at.run()
    if vista:
        at.session_state["act_vista"] = vista
    at.switch_page(pagina)
    at.run()
    assert not at.exception, [x.value for x in at.exception]
    return at


def test_pantalla_practica_registra_amo_y_retroalimentacion(plan, ins, cat, monkeypatch):
    at = _abrir(plan.fecha_de("1", 2), "views/actividades.py", monkeypatch, vista="registrar")
    ctrl = [c for c in at.get("button_group") if c.key and c.key.startswith("amo|")]
    assert ctrl, "la pestaña C debe listar las AMO foco"
    ctrl[0].set_value("R").run()
    assert not at.exception, [x.value for x in at.exception]
    est = Estado(EventStore(RUTA_DB).dataframe())
    assert any(r.tipo == "amo" and r.p.get("estado") == "R" for r in est.df.itertuples())
    # retroalimentación 1·1·1
    for campo, texto in (("fortaleza", "Aplicó el procedimiento completo."), ("mejora", "Revisar antes de autorizar."),
                         ("compromiso", "Revisará todo el listado.")):
        ta = next(t for t in at.text_area if t.key.startswith(f"rf_{campo}|"))
        ta.set_value(texto).run()
    assert not at.exception, [x.value for x in at.exception]
    est = Estado(EventStore(RUTA_DB).dataframe())
    assert any(r.tipo == "retro" and r.p.get("compromiso") for r in est.df.itertuples())


def test_hoja_de_vida_muestra_pestana_amo(plan, monkeypatch):
    at = _abrir(plan.fecha_de("1", 3), "views/hoja_vida.py", monkeypatch)
    assert len(at.tabs) == 6 and "AMO" in at.tabs[5].label


def test_cierre_guarda_bitacora(plan, monkeypatch):
    at = _abrir(plan.fecha_de("1", 2), "views/cierre.py", monkeypatch)
    next(c for c in at.checkbox if c.label.startswith("Briefing")).set_value(True).run()
    next(b for b in at.button if b.label.startswith("💾 Guardar bitácora")).click().run()
    assert not at.exception, [x.value for x in at.exception]
    est = Estado(EventStore(RUTA_DB).dataframe())
    assert any(r.tipo == "bitacora" and r.p.get("briefing") for r in est.df.itertuples())
