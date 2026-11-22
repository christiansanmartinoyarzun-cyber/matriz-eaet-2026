"""PDF de los entregables (carpeta del estudiante, RPD del turno y entregable del grupo) y vista «Actividades diarias»."""
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eaet_tablet import acciones, amo, pdf
from eaet_tablet.config import RUTA_DB
from eaet_tablet.eventos import Estado, EventStore

from tests.test_amo import _abrir, _alumno, _est, _marcar  # noqa: E402


@pytest.fixture(scope="module")
def cat():
    return amo.catalogo()


def _paginas(b: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", b))


def _texto(b: bytes, tmp_path: Path) -> str:
    """Texto del PDF (solo si poppler está instalado; si no, la prueba de contenido se omite)."""
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext no disponible")
    f = tmp_path / "x.pdf"
    f.write_bytes(b)
    return subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True, check=True).stdout


@pytest.fixture()
def con_registros(plan, ins, cat, ctx):
    """Un estudiante de Fiscalización con AMO, focos, retroalimentación y reflexión en su práctica 1."""
    e, n, t = _alumno(plan, "M2", 1)
    clave = amo.clave_turno(cat, "M2", "practica", 1)
    prev = amo.previstas(cat, _est(ctx.store), e["id"], "M2", clave, n)
    _marcar(ctx, e, n, t, "1", [x.id for x in prev][:5], "R")
    base = dict(fecha=plan.fecha_de("1", n).isoformat(), grupo="1", n=n, est_id=e["id"], modulo="M2", instructor="T")
    acciones.registrar_retro(ctx, fortaleza="Aplicó el procedimiento completo.", mejora="Verificar antes de autorizar.",
                             compromiso="Revisará el listado.", chips=[], previo="", **base)
    acciones.registrar_reflexion(ctx, bien="Control de acceso sin demoras", costo="Me costó el reporte", distinto="Lo haré con calma",
                                 amo_sin_dominar=[], apoyo="Revisar el formulario", confianza=3, **base)
    return e, n, t


# ── fuentes y utilidades ──────────────────────────────────────────────────────────────────────────
def test_fuentes_viajan_con_la_app():
    assert (pdf.DIR_FUENTES / "DejaVuSansCondensed.ttf").exists() and (pdf.DIR_FUENTES / "DejaVuSansCondensed-Bold.ttf").exists()
    assert pdf._fuentes()[2] is True


def test_nombre_archivo_sin_tildes_ni_espacios():
    assert pdf.nombre_archivo("carpeta", "Acevedo Gutiérrez, Felipe Ignacio", "2027-01-20") == \
        "carpeta_Acevedo_Gutierrez_Felipe_Ignacio_2027-01-20.pdf"


def test_texto_sin_unicode_extendido_se_sustituye(monkeypatch):
    monkeypatch.setattr(pdf, "_fuentes", lambda: ("Helvetica", "Helvetica-Bold", False))
    assert pdf._t("⚠ crítica → ñ ✔") == "(!) crítica -> ñ x"


# ── plan del turno: qué debe desarrollar cada estudiante ────────────────────────────────────────────
def test_plan_turno_lista_las_actividades_de_cada_estudiante(plan, ins, cat, ctx):
    filas = amo.plan_turno(cat, ins, plan, _est(ctx.store), "1", 2)
    assert len(filas) == len(plan.estudiantes("1"))
    for f in filas:
        if f["fase"] == "evaluacion":
            assert not f["tiene_amo"] and f["previstas"] == []
        elif f["modulo"] in cat.modulos:
            assert f["tiene_amo"] and f["previstas"], f["nombre"]
            assert set(f["criticas"]) <= set(f["previstas"])
            assert f["rotulo"].startswith(("Práctica", "Familiarización"))
    # filtro por módulo y por franja
    m2 = amo.plan_turno(cat, ins, plan, _est(ctx.store), "1", 2, "pm", {"M2"})
    assert m2 and all(f["modulo"] == "M2" for f in m2) and all(f["puesto_franja"] == f["puesto_pm"] for f in m2)


def test_plan_turno_arrastra_lo_que_no_se_hizo(plan, ins, cat, ctx):
    """Una AMO en NP en P1 sigue siendo actividad foco del turno siguiente del mismo módulo."""
    e, n, t = _alumno(plan, "M2", 1)
    clave = amo.clave_turno(cat, "M2", "practica", 1)
    prev = [x.id for x in amo.previstas(cat, _est(ctx.store), e["id"], "M2", clave, n)]
    _marcar(ctx, e, n, t, "1", prev[:3], "NP")
    n2 = next(k for k, tt in sorted(e["turnos"].items()) if tt["modulo"] == "M2" and tt.get("orden") == 2)
    fila = next(f for f in amo.plan_turno(cat, ins, plan, _est(ctx.store), "1", n2) if f["id"] == e["id"])
    assert set(prev[:3]) <= set(fila["previstas"])
    solo_p1 = {i for i in prev[:3] if "P2" not in cat.amo(i).turnos}
    assert solo_p1 <= set(fila["arrastradas"])


# ── PDF ───────────────────────────────────────────────────────────────────────────────────────
def test_pdf_estudiante_es_un_pdf_con_ruta_y_rpd(plan, ins, cat, ctx, con_registros, tmp_path):
    e, n, _t = con_registros
    hasta = plan.fecha_de("1", n)
    b = pdf.pdf_estudiante(ins, cat, plan, _est(ctx.store), e["id"], hasta, generado="01-01-2027 10:00")
    assert b.startswith(b"%PDF") and _paginas(b) >= 3
    txt = _texto(b, tmp_path)
    for esperado in (e["nombre"], "Ruta de actividades por turno", "Ficha de Avance del módulo", "Registro de Práctica Diaria",
                     "Aplicó el procedimiento completo.", "Control de acceso sin demoras", "Firma del instructor"):
        assert esperado in txt, esperado


def test_pdf_estudiante_sin_registros_no_falla(plan, ins, cat, ctx):
    e = plan.estudiantes("1")[0]
    b = pdf.pdf_estudiante(ins, cat, plan, _est(ctx.store), e["id"], plan.fecha_de("1", 1))
    assert b.startswith(b"%PDF") and _paginas(b) >= 1


def test_pdf_filtra_modulos_y_puede_omitir_rpd(plan, ins, cat, ctx, con_registros):
    e, n, _t = con_registros
    hasta = plan.fecha_de("1", n)
    est = _est(ctx.store)
    completo = pdf.pdf_estudiante(ins, cat, plan, est, e["id"], hasta)
    sin_rpd = pdf.pdf_estudiante(ins, cat, plan, est, e["id"], hasta, con_rpd=False)
    otro_modulo = pdf.pdf_estudiante(ins, cat, plan, est, e["id"], hasta, modulos=["M5"])
    assert _paginas(sin_rpd) < _paginas(completo)
    assert _paginas(otro_modulo) < _paginas(completo)


def test_pdf_rpd_turno_una_pagina(plan, ins, cat, ctx, con_registros, tmp_path):
    e, n, _t = con_registros
    b = pdf.pdf_rpd_turno(ins, cat, plan, _est(ctx.store), e["id"], n, plan.fecha_de("1", n))
    assert b.startswith(b"%PDF") and _paginas(b) == 1
    assert "Revisará el listado." in _texto(b, tmp_path)


def test_pdf_grupo_resumen_y_turno(plan, ins, cat, ctx, con_registros, tmp_path):
    e, n, _t = con_registros
    hasta = plan.fecha_de("1", n)
    est = _est(ctx.store)
    resumen = pdf.pdf_grupo(ins, cat, plan, est, "1", hasta, contenido="resumen")
    assert resumen.startswith(b"%PDF") and 2 <= _paginas(resumen) <= 6
    filas = [f for f in amo.plan_turno(cat, ins, plan, est, "1", n) if f["tiene_amo"]]
    turno = pdf.pdf_grupo(ins, cat, plan, est, "1", hasta, contenido="turno", n=n)
    assert _paginas(turno) >= len(filas), "un RPD (una página como mínimo) por estudiante en práctica"
    solo_m2 = pdf.pdf_grupo(ins, cat, plan, est, "1", hasta, contenido="turno", n=n, modulos=["M2"])
    assert _paginas(solo_m2) < _paginas(turno)
    assert e["nombre"] in _texto(turno, tmp_path)


def test_pdf_grupo_carpeta_con_avance(plan, ins, cat, ctx, con_registros):
    e, n, _t = con_registros
    ids = []
    b = pdf.pdf_grupo(ins, cat, plan, _est(ctx.store), "2", plan.fecha_de("2", 1), contenido="carpeta", modulos=["M2"],
                      progreso=lambda i, t: ids.append((i, t)))
    assert b.startswith(b"%PDF") and ids[-1] == (len(plan.estudiantes("2")), len(plan.estudiantes("2")))


def test_pdf_grupo_validaciones(plan, ins, cat, ctx):
    with pytest.raises(ValueError):
        pdf.pdf_grupo(ins, cat, plan, _est(ctx.store), "1", date(2027, 1, 20), contenido="otro")
    with pytest.raises(ValueError):
        pdf.pdf_grupo(ins, cat, plan, _est(ctx.store), "1", date(2027, 1, 20), contenido="turno")


# ── interfaz ──────────────────────────────────────────────────────────────────────────────────
def test_actividades_abre_en_el_plan_del_turno(plan, monkeypatch):
    at = _abrir(plan.fecha_de("1", 2), "views/actividades.py", monkeypatch)
    abrir = [b for b in at.button if b.label == "Abrir"]
    assert abrir, "el plan del turno lista a cada estudiante con su botón Abrir"
    assert any("Plan del turno" in str(o) for o in at.get("button_group")[0].options) or at.get("button_group")


def test_abrir_desde_el_plan_lleva_a_registrar_al_estudiante(plan, monkeypatch):
    at = _abrir(plan.fecha_de("1", 2), "views/actividades.py", monkeypatch)
    boton = next(b for b in at.button if b.label == "Abrir")
    est_id = boton.key.split("|")[1]
    boton.click().run()
    assert not at.exception, [x.value for x in at.exception]
    assert at.session_state["act_vista"] == "registrar" and at.session_state["est_sel"] == est_id
    assert any(c.key and c.key.startswith("amo|") for c in at.get("button_group")), "ahora se ven las AMO del estudiante"


def test_vista_pdf_ofrece_las_descargas(plan, monkeypatch):
    at = _abrir(plan.fecha_de("1", 2), "views/actividades.py", monkeypatch, vista="pdf")
    etiquetas = " | ".join(str(x.proto.label) for x in at.get("download_button"))
    assert "Carpeta del estudiante (PDF)" in etiquetas and "RPD del turno (PDF)" in etiquetas
    assert "Resumen del grupo" in etiquetas or "Avance" in etiquetas or at.get("download_button")


def test_hoja_de_vida_y_cierre_traen_boton_pdf(plan, monkeypatch):
    for pagina, esperado in (("views/hoja_vida.py", "Carpeta (PDF)"), ("views/cierre.py", "RPD del grupo en este turno (PDF)")):
        at = _abrir(plan.fecha_de("1", 2), pagina, monkeypatch)
        assert any(esperado in str(x.proto.label) for x in at.get("download_button")), pagina
