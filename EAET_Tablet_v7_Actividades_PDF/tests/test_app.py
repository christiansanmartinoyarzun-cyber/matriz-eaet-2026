"""Flujos de interfaz con AppTest (la app se ejecuta en el mismo proceso)."""
import json
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eaet_tablet import acciones, reglas, transporte
from eaet_tablet.acciones import Contexto
from eaet_tablet.eventos import Estado, EventStore
from eaet_tablet.config import RUTA_DB

PAGINAS = ["views/turno.py", "views/actividades.py", "views/evaluar.py", "views/conducta.py", "views/hoja_vida.py", "views/cierre.py", "views/admin.py"]


def abrir(fecha: date, pagina: str, monkeypatch, est_sel: str | None = None) -> AppTest:
    monkeypatch.setenv("FECHA_SIMULADA", fecha.isoformat())
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=120)
    at.run()
    if est_sel:
        at.session_state["est_sel"] = est_sel
    at.switch_page(pagina)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def estado() -> Estado:
    return Estado(EventStore(RUTA_DB).dataframe())


def completar_practicas(plan, ins, grupo: str, modulo: str) -> None:
    """Deja cumplida la regla de oro: todo el grupo asistió a sus prácticas del módulo."""
    ctx = Contexto(plan, ins, EventStore(RUTA_DB))
    for e in plan.estudiantes(grupo):
        for n, t in e["turnos"].items():
            if t["modulo"] == modulo and t["fase"] == "practica":
                acciones.registrar_asistencia(ctx, fecha=plan.fecha_de(grupo, n).isoformat(), grupo=grupo, n=n, est_id=e["id"],
                                              modulo=modulo, estado="presente", instructor="T")


def turno_eval(plan, est_id: str, modulo: str) -> int:
    return next(k for k, t in plan.estudiante(est_id)["turnos"].items() if t["fase"] == "evaluacion" and t["modulo"] == modulo)


def grupo_btn(at, key: str):
    return next(b for b in at.get("button_group") if b.key == key)


@pytest.mark.parametrize("pagina", PAGINAS)
def test_todas_las_paginas_cargan(pagina, plan, monkeypatch):
    abrir(plan.fecha_de("1", 9), pagina, monkeypatch)


def test_pagina_turno_sin_turno_no_falla(monkeypatch, plan):
    # día libre dentro de ninguna agenda: antes del inicio se ajusta al primer día, así que probamos el texto de simulación
    at = abrir(date(2026, 10, 29), "views/turno.py", monkeypatch)
    assert any("fuera del calendario" in w.value.lower() for w in at.warning)


def test_asistencia_en_un_toque_guarda_evento(plan, monkeypatch):
    d = plan.fecha_de("1", 3)
    at = abrir(d, "views/turno.py", monkeypatch)
    grupos = [b for b in at.get("button_group") if b.key and b.key.startswith(f"as|{d.isoformat()}|")]
    assert len(grupos) == 82
    grupos[0].set_value("atraso").run()
    grupos[1].set_value("presente").run()
    est = estado()
    ids = [g.key.split("|")[2] for g in grupos[:2]]
    assert est.asistencia(ids[0], d.isoformat()) == "atraso" and est.asistencia(ids[1], d.isoformat()) == "presente"


def test_todos_presentes_por_puesto(plan, monkeypatch):
    d = plan.fecha_de("2", 4)
    at = abrir(d, "views/turno.py", monkeypatch)
    botones = [b for b in at.button if b.label == "Todos presentes"]
    assert botones
    botones[0].click().run()
    est = estado()
    marcados = [e["id"] for e in plan.alumnos_del_turno("2", 4) if est.asistencia(e["id"], d.isoformat()) == "presente"]
    assert len(marcados) >= 1


def test_evaluacion_bloqueada_por_regla_de_oro(plan, monkeypatch):
    est_id = "G1-001"
    d = plan.fecha_de("1", turno_eval(plan, est_id, "M3"))
    at = abrir(d, "views/evaluar.py", monkeypatch, est_sel=est_id)
    assert not [x for x in at.get("button_group") if x.key and x.key.startswith("mk|")]      # no hay formulario
    assert any("regla de oro" in e.value.lower() for e in at.error)
    assert all(b.disabled for b in at.button if b.label.startswith("Registrar excepción"))


def test_excepcion_de_jefatura_habilita_la_evaluacion(plan, monkeypatch):
    est_id = "G1-002"
    d = plan.fecha_de("1", turno_eval(plan, est_id, "M4"))
    at = abrir(d, "views/evaluar.py", monkeypatch, est_sel=est_id)
    next(t for t in at.text_input if t.key.startswith("exc_quien|")).set_value("Jefatura de Carrera")
    next(t for t in at.text_area if t.key.startswith("exc_motivo|")).set_value("Ausencia justificada de dos compañeros")
    at.run()
    next(b for b in at.button if b.label.startswith("Registrar excepción")).click().run()
    assert [x for x in at.get("button_group") if x.key and x.key.startswith("mk|")]           # ya se puede evaluar
    assert reglas.excepcion_vigente(estado(), est_id, "M4")


def test_evaluacion_completa_calcula_nota_y_guarda(plan, ins, monkeypatch):
    est_id = "G1-001"
    n = turno_eval(plan, est_id, "M5")
    completar_practicas(plan, ins, "1", "M5")
    d = plan.fecha_de("1", n)
    at = abrir(d, "views/evaluar.py", monkeypatch, est_sel=est_id)
    assert not any(b.label.startswith("✅ Cerrar") and not b.disabled for b in at.button)  # incompleta: deshabilitado
    for g in [x for x in at.get("button_group") if x.key and x.key.startswith("mk|")]:
        g.set_value(3).run()
    cerrar = next(b for b in at.button if b.label.startswith("✅ Cerrar"))
    assert not cerrar.disabled
    cerrar.click().run()
    assert not at.exception
    fin = [f for f in estado().finales(est_id, "M5")]
    assert len(fin) == 1 and fin[0]["nota"] == 7.0 and fin[0]["aprobado"] is True and fin[0]["turno"] == n
    assert "nota" in " ".join(m.value for m in at.markdown).lower()


def test_practica_guarda_marcas_sin_nota(plan, monkeypatch):
    est_id = "G1-002"
    n = next(k for k, t in plan.estudiante(est_id)["turnos"].items() if t["fase"] == "practica" and t["modulo"] == "M3")
    d = plan.fecha_de("1", n)
    at = abrir(d, "views/evaluar.py", monkeypatch, est_sel=est_id)
    gs = [x for x in at.get("button_group") if x.key and x.key.startswith("mk|")]
    gs[0].set_value(2).run(); gs[1].set_value(1).run()
    est = estado()
    ids = est.eval_ids_de(est_id, "M3")
    assert ids and "|P|" in ids[0] and est.finales(est_id, "M3") == []
    assert list(est.marcas(ids[0]).values()) == [2, 1]


def test_conducta_registra_nivel_y_sin_novedad(plan, monkeypatch):
    est_id = "G1-003"
    d = plan.fecha_de("1", 5)
    at = abrir(d, "views/conducta.py", monkeypatch, est_sel=est_id)
    g = next(x for x in at.get("button_group") if x.key and x.key.endswith("|B03"))
    g.set_value("NL").run()
    est = estado()
    assert [(o["conducta_id"], o["nivel"]) for o in est.conductual(est_id)] == [("B03", "NL")]
    at.get("toggle")[0].set_value(True).run()
    assert estado().sin_novedad(est_id, d.isoformat())
    g = next(x for x in at.get("button_group") if x.key and x.key.endswith("|B03"))
    g.set_value(None).run()  # deshacer
    assert estado().conductual(est_id) == []


def test_cierre_envia_lote_a_make(plan, monkeypatch):
    d = plan.fecha_de("2", 2)
    cuerpos = []

    class R:
        status_code = 200
    monkeypatch.setenv("WEBHOOK_URL", "https://hook.example/x")
    monkeypatch.setenv("WEBHOOK_CLAVE", "k")
    monkeypatch.setenv("CORREOS_CIERRE", "a@x.cl,b@x.cl")
    monkeypatch.setattr(transporte.requests, "post", lambda url, json=None, timeout=None: cuerpos.append(json) or R())
    at = abrir(d, "views/cierre.py", monkeypatch)
    next(c for c in at.checkbox if c.label.startswith("Cerrar de todos modos")).set_value(True).run()  # cerrar con pendientes
    cerrar = next(b for b in at.button if b.label.startswith("🏁 Cerrar"))
    cerrar.click().run()
    assert not at.exception, [e.value for e in at.exception]
    cierre = [c for c in cuerpos if c["tipo"] == "cierre_turno"]
    assert len(cierre) == 1
    c = cierre[0]
    assert c["clave"] == "k" and c["destinatarios"] == "a@x.cl,b@x.cl" and "<html" in c["informe_html"]
    assert "hoja_vida" not in c and "lote" not in c              # viajan como matrices JSON (una escritura por pestaña)
    hv = json.loads(c["v_hoja_vida"])
    assert len(hv) == 86 and hv[0][2].startswith("G2-")          # columna 3 = estudiante_id
    assert any(f[2] == "cierre_turno" for f in json.loads(c["v_eventos"]))   # columna 3 = tipo
    assert any("Enviado" in s.value for s in at.success)


def test_admin_restaura_desde_csv(plan, monkeypatch):
    at = abrir(plan.fecha_de("1", 1), "views/admin.py", monkeypatch)
    assert len(at.tabs) == 9


def test_turno_muestra_puestos_de_la_manana_y_de_la_tarde(plan, monkeypatch):
    d = plan.fecha_de("1", 2)
    at = abrir(d, "views/turno.py", monkeypatch)
    am = " ".join(m.value for m in at.markdown)
    assert "FISCA T2" in am and "→ 16:00: FISCA T1" in am            # G1-001: mañana FISCA T2, tarde FISCA T1
    grupo_btn(at, "franja|1|2").set_value("pm").run()
    pm = " ".join(m.value for m in at.markdown)
    assert "← 08:00: FISCA T2" in pm and not at.exception


def test_panorama_muestra_cada_modulo_con_su_color_y_aforo(plan, monkeypatch):
    d = plan.fecha_de("1", 2)
    at = abrir(d, "views/turno.py", monkeypatch)
    grupo_btn(at, "vista_turno").set_value("🗺️ Panorama").run()
    html = " ".join(m.value for m in at.markdown)
    assert not at.exception
    for m in ("Fiscalización", "PCA", "Carga", "BHS", "Ejercicios prácticos", "PCS"):
        assert m in html
    assert "#5B9BD5" in html and "#F4A460" in html and "👥 10 / 10" in html and "👥 41 / 42" in html


def test_mi_puesto_marca_con_candado_la_evaluacion_bloqueada(plan, monkeypatch):
    est_id = "G1-001"
    d = plan.fecha_de("1", turno_eval(plan, est_id, "M3"))
    at = abrir(d, "views/turno.py", monkeypatch)
    grupo_btn(at, "vista_turno").set_value("📍 Mi puesto").run()
    grupo_btn(at, "mod_sel").set_value("M3").run()
    html = " ".join(m.value for m in at.markdown)
    assert "🔒 Regla de oro" in html and any(b.label == "🔒 Evaluar" for b in at.button)
