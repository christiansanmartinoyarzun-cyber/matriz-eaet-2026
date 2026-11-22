import re
from datetime import date

from eaet_tablet import acciones, hoja_vida, informes
from eaet_tablet.eventos import Estado

RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")


def test_informe_turno_escapa_html_y_no_contiene_rut(ctx, ins, plan):
    acciones.registrar_asistencia(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-001", modulo="M1", estado="presente", instructor="T")
    acciones.registrar_observacion(ctx, fecha="2027-01-04", grupo="1", n=1, est_id="G1-001", modulo="M1", categoria="mejora",
                                   chips=[], texto="<script>alert(1)</script>", instructor="<b>T</b>")
    est = Estado(ctx.store.dataframe())
    alumnos = plan.alumnos_del_turno("1", 1)
    filas = [{**a, "estado": est.asistencia(a["id"], "2027-01-04")} for a in alumnos]
    fichas = {a["id"]: hoja_vida.construir(ins, plan, est, a["id"], date(2027, 1, 4)) for a in alumnos}
    obs = [{"nombre": "G1-001", **r} for r in est.registros("observacion")]
    kp = {"presentes": 1, "atrasos": 0, "ausentes": 0, "sin_marcar": 89, "evaluaciones": 0, "incidentes": 0, "felicitaciones": 0}
    html = informes.html_turno(ins, fecha="2027-01-04", grupo="1", n=1, n_total=29, instructor="<b>T</b>", filas=filas, fichas=fichas,
                               evaluaciones=[], incidentes=[], felicitaciones=[], observaciones=obs, kpis=kp, generado="ahora")
    assert "<script>" not in html and "&lt;script&gt;" in html and "<b>T</b>" not in html
    assert not RUT.search(html)
    assert "Cierre de turno 2027-01-04" in html and html.count("<tr>") > 90


def test_ficha_html(ctx, ins, plan):
    est = Estado(ctx.store.dataframe())
    f = hoja_vida.construir(ins, plan, est, "G1-001", date(2027, 1, 4))
    html = informes.html_ficha(ins, f, [], "ahora")
    assert f["nombre"] in html and "Hoja de vida" in html and not RUT.search(html)


def test_plan_json_sin_rut(plan):
    import json
    from pathlib import Path
    texto = (Path(__file__).resolve().parent.parent / "data" / "plan.json").read_text(encoding="utf-8")
    assert not RUT.search(texto)
