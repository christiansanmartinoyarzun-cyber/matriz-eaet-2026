"""PDF de los entregables de la práctica diaria (Manual del Entrenamiento en Terreno).

Tres productos, todos calculados desde los eventos registrados (nada se guarda aparte):

* **Carpeta del estudiante** — resumen, ruta de actividades por turno, cobertura de AMO y Ficha de Avance por módulo y el
  RPD de cada turno de práctica.
* **RPD de un turno** — el Registro de Práctica Diaria de un estudiante (para firmar y entregar copia).
* **Entregable del grupo** — tres contenidos: *resumen* (matriz de cobertura por estudiante y módulo), *turno* (plan del turno
  y un RPD por estudiante, para imprimir o archivar) y *carpeta* (carpeta completa de cada estudiante).

Se usa reportlab (solo Python, sin dependencias del sistema). La fuente DejaVu Sans Condensed viaja en `assets/fonts`
para que las tildes, la «ñ» y los símbolos (⚠ ✔ ▲ ▼ →) salgan bien en cualquier servidor.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

from . import amo as amo_
from . import hoja_vida
from .eventos import Estado
from .instrumentos import Instrumentos
from .turnos import Plan

DIR_FUENTES = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_FUENTES_SISTEMA = Path("/usr/share/fonts/truetype/dejavu")

MARGEN = 15 * mm
ANCHO = LETTER[0] - 2 * MARGEN
AZUL = colors.HexColor("#0b5cab")
TINTA = colors.HexColor("#14213d")
GRIS = colors.HexColor("#5b6b83")
LINEA = colors.HexColor("#cbd5e1")
CABECERA = colors.HexColor("#eef2f8")
ZEBRA = colors.HexColor("#f8fafc")
COLOR_ESTADO = {"R": "#17803d", "S": "#0b5cab", "O": "#a15c00", "NP": "#b42318"}
TXT_ESTADO = {"R": "Realizada", "S": "Simulada", "O": "Observada", "NP": "No se presentó"}
SEMAFORO = {"rojo": ("#d64545", "Atención"), "amarillo": ("#e0a100", "Seguimiento"), "verde": ("#1f9d55", "Sin alertas")}
ASIST_TXT = {"presente": "Presente", "atraso": "Atraso", "ausente": "Ausente", "justificado": "Justificado",
             "retirado": "Retiro anticipado", None: "Sin marcar"}
CONTENIDOS = {"resumen": "Resumen del grupo (matriz de avance)", "turno": "RPD del turno (un RPD por estudiante)",
              "carpeta": "Carpeta completa (todos los estudiantes)"}


# ── fuentes y estilos ─────────────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _fuentes() -> tuple[str, str, bool]:
    """(normal, negrita, es_unicode). DejaVu Sans Condensed del repositorio o del sistema; si no existe, Helvetica."""
    for base in (DIR_FUENTES, _FUENTES_SISTEMA):
        n, b = base / "DejaVuSansCondensed.ttf", base / "DejaVuSansCondensed-Bold.ttf"
        if n.exists() and b.exists():
            pdfmetrics.registerFont(TTFont("EAET", str(n)))
            pdfmetrics.registerFont(TTFont("EAET-B", str(b)))
            pdfmetrics.registerFontFamily("EAET", normal="EAET", bold="EAET-B", italic="EAET", boldItalic="EAET-B")
            return "EAET", "EAET-B", True
    return "Helvetica", "Helvetica-Bold", False


_SUSTITUTOS = {"⚠": "(!)", "✔": "x", "▲": "^", "▼": "v", "●": "=", "→": "->", "≥": ">=", "☐": "[ ]"}


def _t(s) -> str:
    """Texto seguro para la fuente en uso (sin Unicode extendido solo se sustituyen los símbolos)."""
    s = "" if s is None else str(s)
    if _fuentes()[2]:
        return s
    for a, b in _SUSTITUTOS.items():
        s = s.replace(a, b)
    return s.encode("cp1252", "replace").decode("cp1252")


def _e(s) -> str:
    return escape(_t(s))


@lru_cache(maxsize=1)
def _estilos() -> dict[str, ParagraphStyle]:
    n, b, _ = _fuentes()
    base = dict(fontName=n, textColor=TINTA)
    return {
        "t": ParagraphStyle("t", fontSize=8.8, leading=11.4, **base),
        "peq": ParagraphStyle("peq", fontSize=7.4, leading=9.4, **{**base, "textColor": GRIS}),
        "c": ParagraphStyle("c", fontSize=7.9, leading=9.6, **base),
        "cc": ParagraphStyle("cc", fontSize=7.9, leading=9.6, alignment=TA_CENTER, **base),
        "ch": ParagraphStyle("ch", fontSize=7.8, leading=9.4, **{**base, "fontName": b}),
        "chc": ParagraphStyle("chc", fontSize=7.8, leading=9.4, alignment=TA_CENTER, **{**base, "fontName": b}),
        "h1": ParagraphStyle("h1", fontSize=17, leading=21, spaceAfter=3, **{**base, "fontName": b, "textColor": AZUL}),
        "h2": ParagraphStyle("h2", fontSize=11.5, leading=14, spaceBefore=9, spaceAfter=4,
                             **{**base, "fontName": b, "textColor": AZUL}),
        "h3": ParagraphStyle("h3", fontSize=9.2, leading=11.5, spaceBefore=6, spaceAfter=2, **{**base, "fontName": b}),
        "sub": ParagraphStyle("sub", fontSize=8.6, leading=11, spaceAfter=4, **{**base, "textColor": GRIS}),
        "nombre": ParagraphStyle("nombre", fontSize=20, leading=24, spaceAfter=2, **{**base, "fontName": b}),
    }


def _p(txt, estilo: str = "t") -> Paragraph:
    return Paragraph(_e(txt).replace("\n", "<br/>"), _estilos()[estilo])


def _px(markup: str, estilo: str = "c") -> Paragraph:
    """Párrafo con marcado propio (el texto debe venir escapado con `_e`)."""
    return Paragraph(markup, _estilos()[estilo])


def _fecha(d: date | str) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.strftime("%d-%m-%Y")


# ── documento con encabezado, pie y marcadores ────────────────────────────────────────────────────
class _Marca(Flowable):
    """No dibuja nada: fija el título corrido del encabezado y, si lleva nivel, un marcador del índice del PDF."""

    def __init__(self, texto: str, nivel: int | None = None):
        super().__init__()
        self.texto, self.nivel = texto, nivel

    def wrap(self, *_):
        return 0, 0

    def draw(self):
        pass


def _lienzo(generado: str):
    class _Numerado(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._paginas: list[dict] = []

        def showPage(self):
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._paginas)
            for st in self._paginas:
                self.__dict__.update(st)
                self.saveState()
                n, _b, _u = _fuentes()
                self.setFont(n, 7.4)
                self.setFillColor(GRIS)
                self.drawString(MARGEN, 9 * mm, _t(f"Generado {generado} · Documento de trabajo de la Unidad Académica AVSEC"))
                self.drawRightString(LETTER[0] - MARGEN, 9 * mm, f"Página {self._pageNumber} de {total}")
                self.restoreState()
                super().showPage()
            super().save()

    return _Numerado


class _Doc(BaseDocTemplate):
    def __init__(self, buf, titulo: str):
        super().__init__(buf, pagesize=LETTER, leftMargin=MARGEN, rightMargin=MARGEN, topMargin=19 * mm, bottomMargin=16 * mm,
                         title=_t(titulo), author="Unidad Académica AVSEC · EAET", creator="EAET Tablet")
        marco = Frame(MARGEN, 16 * mm, ANCHO, LETTER[1] - 35 * mm, id="m", leftPadding=0, rightPadding=0, topPadding=0,
                      bottomPadding=0)
        self.addPageTemplates([PageTemplate(id="p", frames=[marco], onPageEnd=self._decorar)])
        self.seccion = titulo
        self._k = 0

    def _decorar(self, canv, _doc):
        n, _b, _u = _fuentes()
        w, h = LETTER
        canv.saveState()
        canv.setStrokeColor(AZUL)
        canv.setLineWidth(0.8)
        canv.line(MARGEN, h - 13 * mm, w - MARGEN, h - 13 * mm)
        canv.setFont(n, 7.4)
        canv.setFillColor(GRIS)
        canv.drawString(MARGEN, h - 11 * mm, _t("EAET 2027 · Escuela Técnica Aeronáutica · Unidad Académica AVSEC"))
        canv.drawRightString(w - MARGEN, h - 11 * mm, _t(self.seccion)[:95])
        canv.setStrokeColor(LINEA)
        canv.setLineWidth(0.5)
        canv.line(MARGEN, 13 * mm, w - MARGEN, 13 * mm)
        canv.restoreState()

    def afterFlowable(self, fl):
        if isinstance(fl, _Marca):
            self.seccion = fl.texto
            if fl.nivel is not None:
                self._k += 1
                clave = f"m{self._k}"
                self.canv.bookmarkPage(clave)
                self.canv.addOutlineEntry(_t(fl.texto), clave, fl.nivel, closed=True)


def _construir(titulo: str, generado: str, flujo: list) -> bytes:
    buf = io.BytesIO()
    doc = _Doc(buf, titulo)
    doc.build(flujo, canvasmaker=_lienzo(generado))
    return buf.getvalue()


# ── piezas ───────────────────────────────────────────────────────────────────────────────────
def _tabla(filas: list[list], anchos_mm: list[float], *, cab: bool = True, zebra: bool = True, extra: Iterable = (),
           repetir: bool = True) -> Table:
    t = Table(filas, colWidths=[a * mm for a in anchos_mm], repeatRows=1 if cab and repetir else 0)
    est = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.4, LINEA),
           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
           ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]
    if cab:
        est.append(("BACKGROUND", (0, 0), (-1, 0), CABECERA))
    if zebra and len(filas) > 2:
        est.append(("ROWBACKGROUNDS", (0, 1 if cab else 0), (-1, -1), [colors.white, ZEBRA]))
    t.setStyle(TableStyle(est + list(extra)))
    return t


def _cab(*textos: str, centrar: Iterable[int] = ()) -> list[Paragraph]:
    cen = set(centrar)
    return [_p(x, "chc" if i in cen else "ch") for i, x in enumerate(textos)]


def _kpis(items: list[tuple[str, str]]) -> Table:
    n = len(items)
    celdas = [[_px(f'<font size="14"><b>{_e(v)}</b></font><br/><font size="7" color="#5b6b83">{_e(e)}</font>', "cc")
               for v, e in items]]
    t = Table(celdas, colWidths=[ANCHO / n] * n)
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, LINEA), ("INNERGRID", (0, 0), (-1, -1), 0.5, LINEA),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7f9fc")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def _texto_sobre(bg: str) -> str:
    """Negro o blanco según la luminosidad del fondo (los colores del Excel no siempre contrastan)."""
    c = colors.HexColor(bg)
    return "#14213d" if (0.299 * c.red + 0.587 * c.green + 0.114 * c.blue) > 0.55 else "#ffffff"


def _barra_modulo(plan: Plan, ins: Instrumentos, m: str, extra: str = "") -> Table:
    bg, _ = plan.color(m)
    fg = _texto_sobre(bg)
    txt = f'<font color="{fg}"><b>{_e(ins.nombre_modulo(m, True))}</b></font>'
    if extra:
        txt += f'<font color="{fg}" size="7.6">  ·  {_e(extra)}</font>'
    t = Table([[_px(txt, "t")]], colWidths=[ANCHO])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _marca_estado(estado: str | None, fila_estado: str) -> Paragraph:
    if estado == fila_estado:
        return _px(f'<font color="{COLOR_ESTADO[fila_estado]}"><b>✔</b></font>' if _fuentes()[2]
                   else f'<font color="{COLOR_ESTADO[fila_estado]}"><b>X</b></font>', "cc")
    return _px("", "cc")


def _firmas() -> Table:
    t = Table([[_p("Firma del estudiante", "peq"), _p("Firma del instructor", "peq"), _p("Visado Unidad Académica", "peq")]],
              colWidths=[ANCHO / 3] * 3, rowHeights=[15 * mm])
    t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.5, GRIS), ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 4)]))
    return t


@dataclass
class _Datos:
    ins: Instrumentos
    cat: amo_.Catalogo
    plan: Plan
    est: Estado
    hasta: date
    generado: str
    instructor: str = ""


def _ids_txt(ids: list[str], vacio: str = "—") -> str:
    return ", ".join(ids) if ids else vacio


# ── RPD de un turno ──────────────────────────────────────────────────────────────────────────
def _rpd(d: _Datos, e: dict, n: int, *, firmas: bool = True) -> list:
    """Registro de Práctica Diaria del estudiante `e` (fila del plan) en el turno `n`."""
    ins, cat, est = d.ins, d.cat, d.est
    t = d.plan.turno_estudiante(e["id"], n)
    modulo = t["modulo"]
    clave = amo_.clave_turno(cat, modulo, t["fase"], t.get("orden"))
    fecha = d.plan.fecha_de(e["grupo"], n)
    mod_amo = cat.modulo(modulo)
    prev = amo_.previstas(cat, est, e["id"], modulo, clave, n) if mod_amo else []
    hoy = est.amo_turno(e["id"], modulo, n)
    extra = [x for x in (mod_amo.amo if mod_amo else ()) if hoy.get(x.id) and x not in prev]
    cum = amo_.cumplimiento_turno(cat, est, e["id"], modulo, clave, n, prev) if mod_amo else None
    rotulo = amo_.rotulo_turno(modulo, t["fase"], t.get("orden"), clave)
    puesto = t.get("puesto", "")
    flujo: list = [_p(f"Registro de Práctica Diaria (RPD) · turno {n}", "h2")]
    cab = [[_p("Estudiante", "ch"), _p(e["nombre"], "c"), _p("Grupo / sección", "ch"), _p(f"{e['grupo']} / {e['seccion']}", "c")],
           [_p("Módulo", "ch"), _p(ins.nombre_modulo(modulo), "c"), _p("Turno N.º / fecha", "ch"), _p(f"{n} · {_fecha(fecha)}", "c")],
           [_p("Puesto", "ch"), _p(puesto, "c"), _p("Tipo de turno", "ch"), _p(rotulo, "c")],
           [_p("Asistencia", "ch"), _p(ASIST_TXT.get(est.asistencia(e["id"], fecha.isoformat()), "Sin marcar"), "c"),
            _p("Cobertura del módulo", "ch"),
            _p(f"{amo_.cobertura(cat, est, e['id'], modulo)['pct']:.0f} % de las AMO con R o S" if mod_amo else "—", "c")]]
    flujo.append(_tabla(cab, [26, 67, 32, 58], cab=False, zebra=False,
                        extra=[("BACKGROUND", (0, 0), (0, -1), CABECERA), ("BACKGROUND", (2, 0), (2, -1), CABECERA)]))
    flujo.append(Spacer(1, 4))

    # C. AMO
    if mod_amo:
        if cum and cum["marcadas"]:
            estado_t = "Turno cumplido" if cum["cumplido"] else "Práctica con brecha"
            resumen = f"{estado_t}: {cum['cubiertas']} de {cum['previstas']} AMO foco en R o S"
        else:
            resumen = f"{len(prev)} AMO foco previstas para el turno"
        flujo.append(_px(f'<b>C. AMO foco del turno</b>  <font color="#5b6b83" size="7.4">{_e(resumen)} · R realizada · '
                         f'S simulada · O observada · NP no se presentó · ⚠ crítica</font>', "t"))
        filas = [_cab("Código", "Actividad mínima obligatoria", "R", "S", "O", "NP", centrar=(2, 3, 4, 5))]
        for x in [*prev, *extra]:
            arr = " (arrastrada)" if x in prev and clave not in x.turnos else ""
            crit = '<font color="#b42318"><b>⚠ </b></font>' if x.critico else ""
            filas.append([_p(x.id, "c"), _px(f"{crit}{_e(x.texto)}<font color='#5b6b83' size='6.8'>{_e(arr)}</font>"),
                          *[_marca_estado(hoy.get(x.id), k) for k in ("R", "S", "O", "NP")]])
        if len(filas) == 1:
            filas.append([_p("—", "c"), _p("Sin AMO foco pendientes para este turno", "c"), "", "", "", ""])
        flujo.append(_tabla(filas, [17, 126, 10, 10, 10, 10]))
    else:
        flujo.append(_p("Este módulo no tiene AMO definidas.", "peq"))

    # D. focos
    mod_ind = ins.modulos.get(modulo)
    if mod_ind:
        focos = est.focos(e["id"], modulo, n)
        sugeridos = False
        if not focos and fecha >= d.hasta:
            focos = amo_.focos_sugeridos(cat, ins, est, e["id"], modulo, n)
            sugeridos = bool(focos)
        marcas = est.marcas(f"{e['id']}|{modulo}|T{n}|P|1")
        antes = amo_.niveles_previos(est, e["id"], modulo, n)
        todos = {i.id: i for i in mod_ind.indicadores()}
        flujo.append(Spacer(1, 4))
        flujo.append(_px(f'<b>D. Nivel de autonomía en los tres indicadores foco</b>  <font color="#5b6b83" size="7.4">'
                         f'{"sugeridos por la tablet · " if sugeridos else ""}3 logrado · 2 con apoyo · 1 en desarrollo · 0 no logrado</font>', "t"))
        filas = [_cab("Indicador", "Descripción", "Antes", "3", "2", "1", "0", centrar=(2, 3, 4, 5, 6))]
        for i in focos:
            if i not in todos:
                continue
            ind = todos[i]
            crit = '<font color="#b42318"><b>⚠ </b></font>' if ind.critico else ""
            filas.append([_p(i, "c"), _px(crit + _e(ind.texto)), _p("" if i not in antes else str(antes[i]), "cc"),
                          *[_px(f'<b>{"✔" if marcas.get(i) == v else ""}</b>' if _fuentes()[2]
                                else ("<b>X</b>" if marcas.get(i) == v else ""), "cc") for v in (3, 2, 1, 0)]])
        if len(filas) == 1:
            filas.append([_p("—", "c"), _p("Sin indicadores foco registrados", "c"), "", "", "", "", ""])
        flujo.append(_tabla(filas, [17, 109, 11, 9, 9, 9, 9]))

    # E. retroalimentación y F. reflexión
    r = est.retro(e["id"], modulo, n) or {}
    x = est.reflexion(e["id"], modulo, n) or {}
    flujo.append(Spacer(1, 4))
    flujo.append(_p("E. Retroalimentación 1·1·1", "h3"))
    filas_e = [[_p("Una fortaleza", "ch"), _p(r.get("fortaleza", ""), "c")],
               [_p("Un aspecto a mejorar", "ch"), _p(r.get("mejora", ""), "c")],
               [_p("Compromiso para el próximo turno", "ch"), _p(r.get("compromiso", ""), "c")]]
    if r.get("previo"):
        filas_e.append([_p("¿Cumplió el compromiso anterior?", "ch"), _p(r["previo"], "c")])
    flujo.append(_tabla(filas_e, [48, 135], cab=False, zebra=False, extra=[("BACKGROUND", (0, 0), (0, -1), CABECERA)]))
    flujo.append(_p("F. Reflexión del estudiante", "h3"))
    filas_f = [[_p("¿Qué hice bien hoy?", "ch"), _p(x.get("bien", ""), "c")],
               [_p("¿Qué me costó o en qué me equivoqué?", "ch"), _p(x.get("costo", ""), "c")],
               [_p("¿Qué haré distinto en el próximo turno?", "ch"), _p(x.get("distinto", ""), "c")],
               [_p("AMO que aún no domino", "ch"), _p(_ids_txt(x.get("amo_sin_dominar", []), ""), "c")],
               [_p("Apoyo que necesito del instructor", "ch"), _p(x.get("apoyo", ""), "c")],
               [_p("Nivel de confianza en el puesto (1 a 4)", "ch"), _p(str(x.get("confianza") or ""), "c")]]
    flujo.append(_tabla(filas_f, [62, 121], cab=False, zebra=False, extra=[("BACKGROUND", (0, 0), (0, -1), CABECERA)]))
    if firmas:
        flujo.append(Spacer(1, 5))
        flujo.append(_firmas())
    return [KeepTogether(flujo)]      # el RPD se mantiene en una sola página (si cabe), con sus firmas


# ── ficha del módulo ─────────────────────────────────────────────────────────────────────────
def _modulo(d: _Datos, e: dict, m: str, *, con_rpd: bool) -> list:
    ins, cat, est = d.ins, d.cat, d.est
    cob = amo_.cobertura(cat, est, e["id"], m)
    if not cob.get("aplica"):
        return []
    fa = amo_.ficha_avance(cat, ins, est, e["id"], m) if m != "M1" and m in ins.modulos else None
    reco = ""
    if fa:
        g = fa["guardada"] or {}
        reco = amo_.RECOMENDACIONES.get(g.get("recomendacion") or fa["sugerida"])
        reco += "" if g.get("recomendacion") else " (sugerida)"
    flujo: list = [PageBreak(), _Marca(f"{e['nombre']} · {ins.nombre_modulo(m, True)}", 1),
                   _barra_modulo(d.plan, ins, m, f"cobertura {cob['pct']:.0f} % · críticas {cob['pct_criticas']:.0f} %"
                                                  + (f" · {reco}" if reco else "")), Spacer(1, 4)]
    flujo.append(_kpis([(f"{cob['pct']:.0f} %", f"Cobertura de AMO (meta {cob['meta_total']} %)"),
                        (f"{cob['pct_criticas']:.0f} %", f"AMO críticas (meta {cob['meta_criticas']} %)"),
                        (f"{cob['registradas']}/{cob['total']}", "AMO con registro"), (str(len(cob["brechas"])), "Brechas (sin R o S)")]))
    flujo.append(Spacer(1, 4))
    regs = est.amo_registros(e["id"], m)
    filas = [_cab("Código", "Actividad mínima obligatoria", "Estado", "Historial por turno")]
    for x in cat.modulo(m).amo:
        mejor = cob["estados"].get(x.id)
        hist = ", ".join(f"T{t}: {r['estado']}" for t, r in sorted(regs.get(x.id, {}).items()))
        crit = '<font color="#b42318"><b>⚠ </b></font>' if x.critico else ""
        est_txt = (f'<font color="{COLOR_ESTADO[mejor]}"><b>{_e(TXT_ESTADO[mejor])}</b></font>' if mejor
                   else '<font color="#94a3b8">—</font>')
        filas.append([_p(x.id, "c"), _px(crit + _e(x.texto)), _px(est_txt), _p(hist or "", "c")])
    flujo.append(_tabla(filas, [17, 100, 22, 44]))
    cuota = cob.get("cuota")
    if m == "M6" and cuota:
        if cuota["cumple"]:
            flujo.append(_p("Cuota mínima de PCS: cumplida.", "peq"))
        else:
            flujo.append(_p(f"Cuota mínima de PCS pendiente · AMO sin R o S: {len(cuota['falta_min'])} · críticas con menos de dos "
                            f"R o S: {len(cuota['falta_criticas'])} · situacionales sin simular: {_ids_txt(cuota['falta_situacionales'])}", "peq"))
    if cob["criticas_faltan"]:
        flujo.append(_px(f'<font color="#b42318"><b>AMO críticas sin R o S:</b> {_e(_ids_txt(cob["criticas_faltan"]))}</font>', "t"))

    # Ficha de Avance
    if fa:
        flujo.append(_p("Ficha de Avance del módulo", "h3"))
        if fa["n_practicas"]:
            fil = [_cab("Competencia", "Primera práctica", "Última práctica", centrar=(1, 2))]
            for c in fa["competencias"]:
                fil.append([_p(c["nombre"], "c"), _p("—" if c["p_inicial"] is None else f"{c['p_inicial']:.1f}", "cc"),
                            _p("—" if c["p_ultima"] is None else f"{c['p_ultima']:.1f}", "cc")])
            flujo.append(_tabla(fil, [123, 30, 30]))
            if fa["tendencias"]:
                sim = {"mejora": "▲ mejora", "estable": "● estable", "retroceso": "▼ retroceso"}
                ft = [_cab("Código", "Indicador", "Inicial", "Última", "Tendencia", centrar=(2, 3))]
                for t in fa["tendencias"]:
                    ft.append([_p(t["id"], "c"), _p(t["texto"], "c"), _p(str(t["inicial"]), "cc"), _p(str(t["ultima"]), "cc"),
                               _p(sim[t["tendencia"]], "c")])
                flujo.append(Spacer(1, 3))
                flujo.append(_tabla(ft, [17, 97, 14, 14, 41]))
        else:
            flujo.append(_p("Aún no hay marcas de indicadores en prácticas de este módulo.", "peq"))
        if fa["criticos_alerta"]:
            flujo.append(_px('<font color="#b42318"><b>Críticos en nivel 0 o 1:</b> '
                             + _e("; ".join(f"{c['id']} (nivel {c['nivel']})" for c in fa["criticos_alerta"])) + "</font>", "t"))
        if fa["compromisos"]:
            flujo.append(_p("Compromisos de mejora: " + " · ".join(f"T{n}: {c}" for n, c in fa["compromisos"]), "t"))
            if fa["cumplimiento_compromisos"]:
                flujo.append(_p("Cumplimiento del compromiso anterior: " + ", ".join(f"{k}: {v}" for k, v in
                                                                                   fa["cumplimiento_compromisos"].items()), "peq"))
        g = fa["guardada"] or {}
        flujo.append(_px(f"<b>Recomendación del instructor:</b> {_e(reco)}"
                         + (f" · Tareas de refuerzo: {_e(g['tareas'])}" if g.get("tareas") else ""), "t"))

    # RPD de cada turno con registro
    if con_rpd:
        for n in est.turnos_con_rpd(e["id"], m):
            if n in d.plan.estudiante(e["id"])["turnos"] and d.plan.fecha_de(e["grupo"], n) <= d.hasta:
                flujo.extend(_rpd(d, e, n))
    return flujo


# ── ruta de actividades y portada del estudiante ───────────────────────────────────────────────
def _ruta(d: _Datos, e: dict) -> list:
    ins, cat, est = d.ins, d.cat, d.est
    filas = [_cab("T", "Fecha", "Módulo", "Tipo de turno", "Puesto (mañana → tarde)", "AMO foco del turno", "RPD / resultado")]
    finales = {f["modulo"]: f for f in est.finales(e["id"])}
    extra = []
    for n, t in sorted(e["turnos"].items()):
        fecha = d.plan.fecha_de(e["grupo"], n)
        m = t["modulo"]
        clave = amo_.clave_turno(cat, m, t["fase"], t.get("orden"))
        tipo = amo_.rotulo_turno(m, t["fase"], t.get("orden"), clave)
        if t["fase"] != "evaluacion" and m in cat.modulos:
            prev = amo_.previstas(cat, est, e["id"], m, clave, n)
            amo_txt = _ids_txt([x.id + ("⚠" if x.critico else "") for x in prev], "Sin AMO pendientes")
            if fecha <= d.hasta:
                r = amo_.estado_rpd(cat, ins, est, e["id"], m, clave, n)
                res = "RPD completo" if r["completo"] else ("RPD parcial" if r["hay_algo"] else "Sin registro")
            else:
                res = "Programado"
        elif t["fase"] == "evaluacion":
            amo_txt = "Evaluación del módulo"
            f = finales.get(m)
            res = (f"Nota {f['nota']:.1f}" if f and f.get("nota") is not None else "Evaluación") if fecha <= d.hasta else "Programado"
        else:
            amo_txt, res = "—", "Programado" if fecha > d.hasta else ""
        if fecha > d.hasta:
            extra.append(("BACKGROUND", (0, len(filas)), (-1, len(filas)), colors.HexColor("#f1f5f9")))
        filas.append([_p(str(n), "c"), _p(_fecha(fecha), "c"), _p(ins.nombre_modulo(m, True), "c"), _p(tipo, "c"),
                      _p(f"{t.get('puesto_am', '')} → {t.get('puesto_pm', '')}" if t.get("puesto_am") != t.get("puesto_pm")
                         else t.get("puesto_am", ""), "c"), _p(amo_txt, "c"), _p(res, "c")])
    return [_p("Ruta de actividades por turno", "h2"),
            _p("Qué debe desarrollar el estudiante en cada turno: las AMO foco son las del turno más las que aún no tienen R o S "
               "(⚠ = crítica). Los turnos posteriores a la fecha de corte aparecen sombreados.", "sub"),
            _tabla(filas, [7, 17, 21, 28, 34, 54, 22], zebra=False, extra=extra)]


def _portada(d: _Datos, e: dict, ficha: dict) -> list:
    ins = d.ins
    a, cd, nf = ficha["asistencia"], ficha["conductual"], ficha["nota_final"]
    nota = lambda x: "—" if x is None else f"{x:.1f}"  # noqa: E731
    col, txt = SEMAFORO[ficha["semaforo"]]
    flujo: list = [_Marca(e["nombre"], 0), _p("Carpeta de avance del estudiante · Entrenamiento en Terreno AVSEC 2027", "sub"),
                   _p(e["nombre"], "nombre"),
                   _px(f'Grupo {_e(e["grupo"])} · sección {_e(e["seccion"])} · N.º de lista {_e(e.get("n_lista") or "—")}'
                       f' · corte {_e(_fecha(d.hasta))}  <font color="{col}"><b>●  {_e(txt)}</b></font>', "t"),
                   Spacer(1, 6)]
    flujo.append(_kpis([("—" if a["pct"] is None else f"{a['pct']:.0f} %", "Asistencia"), (str(a["atrasos"]), "Atrasos"),
                        (f"{ficha['turnos_asistidos']}/{ficha['turnos_total']}", "Turnos cumplidos"),
                        (str(len(ficha["felicitaciones"])), "Reconocimientos"), (str(len(ficha["incidentes"])), "Incidentes"),
                        (nota(cd["nota"]), "Conducta (prov.)"), (nota(nf["nota"]), "Nota final proy.")]))
    if ficha["alertas"]:
        flujo += [Spacer(1, 4), _px('<font color="#b42318"><b>Alertas:</b></font> ' + _e(" · ".join(ficha["alertas"])), "t")]
    if nf.get("peso_cubierto"):
        flujo.append(_p(f"La nota final proyectada considera el {nf['peso_cubierto']} % del peso evaluado hasta ahora. "
                        f"Pendientes: {', '.join(nf['pendientes']) or 'ninguno'}.", "peq"))
    filas = [_cab("Módulo", "Peso", "Prácticas", "Logro en práctica", "AMO (cobertura)", "Nota", "Resultado", centrar=(1, 2, 3, 4, 5))]
    for m, v in ficha["por_modulo"].items():
        if m == "M1":
            continue
        cob = ficha["amo"].get(m, {})
        filas.append([_p(ins.nombre_modulo(m, True), "c"), _p(f"{ins.escalas['pesos_nota_final'][m]} %", "cc"),
                      _p(f"{v['practicas_asistidas']}/{v['practicas_total']}", "cc"),
                      _p("—" if v["practica_pct"] is None else f"{v['practica_pct'] * 100:.0f} %", "cc"),
                      _p(f"{cob['pct']:.0f} %" if cob.get("aplica") and cob["registradas"] else "—", "cc"),
                      _p(nota(v["nota"]), "cc"),
                      _p("—" if v["aprobado"] is None else ("Aprobado" if v["aprobado"] else "No aprobado"), "c")])
    filas.append([_p("Conductual (provisoria)", "c"), _p(f"{ins.escalas['pesos_nota_final']['CONDUCTUAL']} %", "cc"), "", "", "",
                  _p(nota(cd["nota"]), "cc"), ""])
    filas.append([_p("Informe EAET", "c"), _p(f"{ins.escalas['pesos_nota_final']['INFORME']} %", "cc"), "", "", "",
                  _p(nota(ficha["nota_informe"]), "cc"), ""])
    flujo += [_p("Resumen por módulo", "h2"), _tabla(filas, [48, 14, 20, 28, 28, 18, 27])]
    return flujo


def carpeta_estudiante(d: _Datos, e: dict, modulos: Iterable[str] | None = None, con_rpd: bool = True) -> list:
    ficha = hoja_vida.construir(d.ins, d.plan, d.est, e["id"], d.hasta)
    flujo = _portada(d, e, ficha)
    flujo += _ruta(d, e)
    mods = [m for m in d.cat.modulos if modulos is None or m in set(modulos)]
    con_datos = [m for m in mods if ficha["amo"].get(m, {}).get("registradas") or d.est.turnos_con_rpd(e["id"], m)]
    if con_datos:
        for m in con_datos:          # cada módulo parte en una página nueva
            flujo += _modulo(d, e, m, con_rpd=con_rpd)
    else:
        flujo += [Spacer(1, 6), _p("Aún no hay registros de práctica diaria (AMO, focos, retroalimentación o reflexión) en los "
                                    "módulos seleccionados.", "peq")]
    return flujo


# ── API pública ──────────────────────────────────────────────────────────────────────────────
def _datos(ins, cat, plan, est, hasta: date, generado: str, instructor: str = "") -> _Datos:
    _fuentes()
    return _Datos(ins=ins, cat=cat, plan=plan, est=est, hasta=hasta, generado=generado, instructor=instructor)


def pdf_estudiante(ins: Instrumentos, cat, plan: Plan, est: Estado, est_id: str, hasta: date, *,
                   modulos: Iterable[str] | None = None, con_rpd: bool = True, generado: str = "") -> bytes:
    """Carpeta del estudiante: resumen, ruta de actividades, cobertura y Ficha de Avance por módulo y RPD de cada turno."""
    d = _datos(ins, cat, plan, est, hasta, generado)
    e = plan.estudiante(est_id)
    return _construir(f"Carpeta de avance · {e['nombre']}", generado, carpeta_estudiante(d, e, modulos, con_rpd))


def pdf_rpd_turno(ins: Instrumentos, cat, plan: Plan, est: Estado, est_id: str, n: int, hasta: date, *,
                  generado: str = "") -> bytes:
    """RPD de un estudiante en un turno (una página, lista para firmar)."""
    d = _datos(ins, cat, plan, est, hasta, generado)
    e = plan.estudiante(est_id)
    return _construir(f"RPD · {e['nombre']} · T{n}", generado, _rpd(d, e, n))


def _matriz(d: _Datos, grupo: str, mods: list[str]) -> tuple[list, dict]:
    """Matriz estudiante × módulo con la cobertura de AMO y resumen por módulo. Devuelve (flujo, cobs)."""
    cat, est, plan, ins = d.cat, d.est, d.plan, d.ins
    ests = plan.estudiantes(grupo)
    cobs = {e["id"]: {m: amo_.cobertura(cat, est, e["id"], m) for m in mods} for e in ests}
    meta_t = cat.reglas["cobertura_meta_total_pct"]
    nm = {m: cat.modulo(m).clave for m in mods}
    ancho_m = (ANCHO / mm - 78) / max(1, len(mods))
    filas = [_cab("N.º", "Estudiante", *[nm[m] for m in mods], centrar=range(2, 2 + len(mods)))]
    extra = []
    for e in ests:
        fila = [_p(str(e.get("n_lista") or ""), "c"), _p(e["nombre"], "c")]
        for j, m in enumerate(mods):
            c = cobs[e["id"]][m]
            if not c.get("registradas"):
                fila.append(_px('<font color="#94a3b8">—</font>', "cc"))
                continue
            marca = f" ⚠{len(c['criticas_faltan'])}" if c["criticas_faltan"] else ""
            fila.append(_p(f"{c['pct']:.0f} %{marca}", "cc"))
            bg = "#dcfce7" if c["pct"] >= meta_t and not c["criticas_faltan"] else ("#fef3c7" if c["pct"] >= 50 else "#fee2e2")
            extra.append(("BACKGROUND", (2 + j, len(filas)), (2 + j, len(filas)), colors.HexColor(bg)))
        filas.append(fila)
    flujo = [_p("Cobertura de AMO por estudiante y módulo", "h2"),
             _p(f"Porcentaje de AMO con R o S. Verde: cumple la meta ({meta_t} % del total y todas las críticas) · amarillo: 50 % o más "
                "· rojo: menos de 50 % · ⚠n = AMO críticas sin R o S · — sin registros. Módulos: "
                + " · ".join(f"{cat.modulo(m).clave} {ins.nombre_modulo(m, True)}" for m in mods) + ".", "sub"),
             _tabla(filas, [8, 70, *[ancho_m] * len(mods)], zebra=False, extra=extra)]
    return flujo, cobs


def _resumen_modulos(d: _Datos, grupo: str, mods: list[str], cobs: dict) -> list:
    cat, ins, est = d.cat, d.ins, d.est
    ests = d.plan.estudiantes(grupo)
    filas = [_cab("Módulo", "Con registro", "Cobertura media", "Críticas media", "Cumplen la meta", "Con críticas pendientes",
                  "Ficha: Listo · Refuerzo · No listo", centrar=range(1, 7))]
    for m in mods:
        con = [cobs[e["id"]][m] for e in ests if cobs[e["id"]][m].get("registradas")]
        reco = [(est.ficha_reco(e["id"], m) or {}).get("recomendacion") for e in ests]
        if not con:
            filas.append([_p(ins.nombre_modulo(m, True), "c"), _p(f"0/{len(ests)}", "cc"), *[_p("—", "cc")] * 5])
            continue
        filas.append([_p(ins.nombre_modulo(m, True), "c"), _p(f"{len(con)}/{len(ests)}", "cc"),
                      _p(f"{sum(c['pct'] for c in con) / len(con):.0f} %", "cc"),
                      _p(f"{sum(c['pct_criticas'] for c in con) / len(con):.0f} %", "cc"),
                      _p(str(sum(1 for c in con if c["cumple_meta"])), "cc"),
                      _p(str(sum(1 for c in con if c["criticas_faltan"])), "cc"),
                      _p(f"{reco.count('listo')} · {reco.count('refuerzo')} · {reco.count('no_listo')}", "cc")])
    return [_p("Resumen por módulo", "h2"), _tabla(filas, [38, 22, 24, 24, 24, 24, 27])]


def _portada_grupo(d: _Datos, grupo: str, titulo: str, subtitulo: str) -> list:
    ests = d.plan.estudiantes(grupo)
    nombre = d.plan.nombres_grupo.get(grupo, f"Grupo {grupo}")
    return [_Marca(titulo, 0), _p(subtitulo, "sub"), _p(f"{nombre}", "nombre"),
            _p(f"{len(ests)} estudiantes · fecha de corte {_fecha(d.hasta)}", "t"), Spacer(1, 6)]


def _plan_turno_tabla(d: _Datos, grupo: str, n: int, mods: set[str] | None) -> list:
    filas_plan = amo_.plan_turno(d.cat, d.ins, d.plan, d.est, grupo, n, None, mods)
    fecha = d.plan.fecha_de(grupo, n)
    filas = [_cab("Estudiante", "Módulo · tipo de turno", "Puesto (mañana → tarde)", "AMO foco del turno", "RPD", centrar=(4,))]
    for f in filas_plan:
        if f["tiene_amo"]:
            amo_txt = _ids_txt([i + ("⚠" if i in f["criticas"] else "") for i in f["previstas"]])
            rpd = "Completo" if f["completo"] else ("En curso" if f["hay_algo"] else "Sin registro")
        else:
            amo_txt, rpd = ("Evaluación del módulo", "Evaluar") if f["fase"] == "evaluacion" else ("—", "—")
        filas.append([_p(f["nombre"], "c"), _p(f"{d.ins.nombre_modulo(f['modulo'], True)} · {f['rotulo']}", "c"),
                      _p(f["puesto_am"] if f["puesto_am"] == f["puesto_pm"] else f"{f['puesto_am']} → {f['puesto_pm']}", "c"),
                      _p(amo_txt, "c"), _p(rpd, "cc")])
    return [_p(f"Plan del turno {n} · {_fecha(fecha)}", "h2"),
            _p("Actividades que debe desarrollar cada estudiante en el turno (AMO foco = las del turno más las arrastradas; "
               "⚠ = crítica).", "sub"), _tabla(filas, [41, 38, 41, 47, 16])]


def pdf_grupo(ins: Instrumentos, cat, plan: Plan, est: Estado, grupo: str, hasta: date, *, contenido: str = "resumen",
              n: int | None = None, modulos: Iterable[str] | None = None, generado: str = "",
              progreso: Callable[[int, int], None] | None = None) -> bytes:
    """Entregable del grupo completo. `contenido`: «resumen» · «turno» (requiere `n`) · «carpeta»."""
    if contenido not in CONTENIDOS:
        raise ValueError(f"contenido desconocido: {contenido}")
    d = _datos(ins, cat, plan, est, hasta, generado)
    mods = [m for m in cat.modulos if modulos is None or m in set(modulos)]
    ests = plan.estudiantes(grupo)
    nombre = plan.nombres_grupo.get(grupo, f"Grupo {grupo}")
    if contenido == "turno":
        if n is None:
            raise ValueError("el contenido «turno» necesita el número de turno")
        titulo = f"RPD del turno {n} · {nombre}"
        flujo = _portada_grupo(d, grupo, titulo, f"Entrenamiento en Terreno AVSEC 2027 · RPD del turno {n} · "
                                                f"{_fecha(plan.fecha_de(grupo, n))}")
        flujo += _plan_turno_tabla(d, grupo, n, set(mods) if modulos is not None else None)
        filas_plan = [f for f in amo_.plan_turno(cat, ins, plan, est, grupo, n, None, set(mods) if modulos is not None else None)
                      if f["tiene_amo"]]
        for i, f in enumerate(filas_plan, start=1):
            flujo.append(PageBreak())
            flujo.append(_Marca(f"{f['nombre']} · {ins.nombre_modulo(f['modulo'], True)}", 0))
            flujo += _rpd(d, plan.estudiante(f["id"]), n)
            if progreso:
                progreso(i, len(filas_plan))
        if not filas_plan:
            flujo.append(_p("No hay estudiantes en práctica con AMO en este turno y módulos.", "peq"))
        return _construir(titulo, generado, flujo)

    titulo = f"{'Carpeta' if contenido == 'carpeta' else 'Avance'} del grupo · {nombre}"
    flujo = _portada_grupo(d, grupo, titulo, "Entrenamiento en Terreno AVSEC 2027 · entregable digital de la práctica diaria")
    matriz, cobs = _matriz(d, grupo, mods)
    flujo += _resumen_modulos(d, grupo, mods, cobs)
    flujo += matriz
    if contenido == "carpeta":
        for i, e in enumerate(ests, start=1):
            flujo.append(PageBreak())
            flujo += carpeta_estudiante(d, e, mods, True)
            if progreso:
                progreso(i, len(ests))
    return _construir(titulo, generado, flujo)


def nombre_archivo(prefijo: str, *partes: str) -> str:
    """Nombre de archivo seguro: sin tildes ni espacios."""
    import re
    import unicodedata
    bruto = "_".join([prefijo, *[str(p) for p in partes if p]])
    s = unicodedata.normalize("NFKD", bruto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s).strip("_") + ".pdf"
