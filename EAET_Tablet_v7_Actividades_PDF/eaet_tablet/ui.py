"""Estilo táctil (tablet) y componentes visuales reutilizables."""
from __future__ import annotations

from html import escape as h

import streamlit as st

from . import fechas as fx
from .config import AJUSTES

CSS = """
<style>
:root{--azul:#0b5cab;--azul-osc:#0a3d75;--ok:#1f9d55;--apoyo:#3b82f6;--des:#e0a100;--no:#d64545;--gris:#6b7280;
      --borde:#d5dbe5;--fondo:#f4f6f9;--tinta:#14213d}
html,body,[data-testid="stAppViewContainer"]{background:var(--fondo)}
.block-container{padding:4.2rem 1.2rem 4rem;max-width:1240px}
header[data-testid="stHeader"]{background:transparent}
/* Objetivos táctiles grandes */
.stButton>button,.stDownloadButton>button,[data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]{
  min-height:52px;font-size:1.02rem;border-radius:12px;font-weight:600}
[data-testid="stButtonGroup"] button{min-height:52px;font-size:.98rem;font-weight:600;border-radius:10px}
[data-testid="stSegmentedControl"] button,[data-testid="stPills"] button{min-height:48px}
div[data-baseweb="select"]>div{min-height:50px}
input,textarea{font-size:1.05rem!important}
/* tarjetas */
.eaet-card{background:#fff;border:1px solid var(--borde);border-radius:14px;padding:10px 14px;margin:2px 0}
.eaet-hero{background:linear-gradient(135deg,var(--azul-osc),var(--azul));color:#fff;border-radius:16px;padding:14px 18px;margin-bottom:10px}
.eaet-hero h2{margin:0;font-size:1.35rem;color:#fff} .eaet-hero p{margin:2px 0 0;opacity:.92;font-size:.95rem}
.chip{display:inline-block;border-radius:999px;padding:2px 11px;font-size:.78rem;font-weight:700;color:#fff;margin-right:6px}
.nombre{font-weight:700;font-size:1.05rem;line-height:1.2}
.peq{color:#5b6b83;font-size:.82rem}
.kpi{background:#fff;border:1px solid var(--borde);border-radius:12px;padding:8px 12px;text-align:center}
.kpi b{display:block;font-size:1.5rem;line-height:1.1} .kpi span{font-size:.75rem;color:#5b6b83}
.crit{color:var(--no);font-weight:800}
.nota-grande{font-size:3.2rem;font-weight:800;line-height:1}
.sem-rojo{color:var(--no)} .sem-amarillo{color:var(--des)} .sem-verde{color:var(--ok)}
/* colores por posición: asistencia (as), indicadores técnicos (mk), conducta (cd) */
[class*="st-key-as-"] button[data-variant="segmented_control"]:nth-child(1){border-bottom:5px solid #1f9d55!important}
[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(1){background:#1f9d55!important;border-color:#1f9d55!important}
[class*="st-key-as-"] button[data-variant="segmented_control"]:nth-child(2){border-bottom:5px solid #e0a100!important}
[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(2){background:#e0a100!important;border-color:#e0a100!important}
[class*="st-key-as-"] button[data-variant="segmented_control"]:nth-child(3){border-bottom:5px solid #d64545!important}
[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(3){background:#d64545!important;border-color:#d64545!important}
[class*="st-key-as-"] button[data-variant="segmented_control"]:nth-child(4){border-bottom:5px solid #6b7280!important}
[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(4){background:#6b7280!important;border-color:#6b7280!important}
[class*="st-key-as-"] button[data-variant="segmented_control"]:nth-child(5){border-bottom:5px solid #8b5cf6!important}
[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(5){background:#8b5cf6!important;border-color:#8b5cf6!important}
[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"],[class*="st-key-as-"] button[data-variant="segmented_control"][aria-checked="true"] *{color:#fff!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"]:nth-child(1){border-bottom:5px solid #1f9d55!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(1){background:#1f9d55!important;border-color:#1f9d55!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"]:nth-child(2){border-bottom:5px solid #3b82f6!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(2){background:#3b82f6!important;border-color:#3b82f6!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"]:nth-child(3){border-bottom:5px solid #e0a100!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(3){background:#e0a100!important;border-color:#e0a100!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"]:nth-child(4){border-bottom:5px solid #d64545!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(4){background:#d64545!important;border-color:#d64545!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"]:nth-child(5){border-bottom:5px solid #6b7280!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(5){background:#6b7280!important;border-color:#6b7280!important}
[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"],[class*="st-key-mk-"] button[data-variant="segmented_control"][aria-checked="true"] *{color:#fff!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"]:nth-child(1){border-bottom:5px solid #1f9d55!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(1){background:#1f9d55!important;border-color:#1f9d55!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"]:nth-child(2){border-bottom:5px solid #e0a100!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(2){background:#e0a100!important;border-color:#e0a100!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"]:nth-child(3){border-bottom:5px solid #d64545!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"][aria-checked="true"]:nth-child(3){background:#d64545!important;border-color:#d64545!important}
[class*="st-key-cd-"] button[data-variant="segmented_control"][aria-checked="true"],[class*="st-key-cd-"] button[data-variant="segmented_control"][aria-checked="true"] *{color:#fff!important}
/* mejor lectura de filas de indicadores */
.ind-texto{font-size:1.02rem;line-height:1.3}
.peq-fin{padding-bottom:1rem}
@media (max-width:1000px){[class*="st-key-as-"] button[data-variant="segmented_control"]{padding-left:.25rem!important;padding-right:.25rem!important;font-size:.88rem!important}}
@media (max-width:820px){.block-container{padding:4.2rem .5rem 4rem}.nota-grande{font-size:2.6rem}}
@media (max-width:1000px){
[data-testid="stHorizontalBlock"]:has([class*="st-key-mk-"]),[data-testid="stHorizontalBlock"]:has([class*="st-key-cd-"]){flex-wrap:wrap!important;row-gap:.3rem}
[data-testid="stHorizontalBlock"]:has([class*="st-key-mk-"])>[data-testid="stColumn"],[data-testid="stHorizontalBlock"]:has([class*="st-key-cd-"])>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;min-width:100%!important}
[data-testid="stHorizontalBlock"]:has([class*="st-key-mk-"])>[data-testid="stColumn"]>[data-testid="stVerticalBlock"],[data-testid="stHorizontalBlock"]:has([class*="st-key-cd-"])>[data-testid="stColumn"]>[data-testid="stVerticalBlock"]{flex:0 0 auto!important;height:auto!important}
[data-testid="stHorizontalBlock"]:has([class*="st-key-mk-"]) [data-testid="stMarkdown"],[data-testid="stHorizontalBlock"]:has([class*="st-key-cd-"]) [data-testid="stMarkdown"]{height:auto!important;flex-shrink:0!important}
}
/* módulos con los colores del Excel */
.banda{border-radius:12px;padding:8px 14px;margin:14px 0 4px;display:flex;justify-content:space-between;align-items:center;
  gap:10px;font-weight:700;border:1px solid rgba(0,0,0,.14)}
.banda .tit{font-size:1.06rem;line-height:1.15} .banda .cnt{font-size:1.15rem;white-space:nowrap}
.banda small{font-weight:600;opacity:.85;display:block}
.mcard{background:#fff;border:1px solid var(--borde);border-radius:14px;overflow:hidden;margin:6px 0}
.mcard .cab{padding:9px 14px;font-weight:800;display:flex;justify-content:space-between;align-items:center;gap:8px}
.mcard .cuerpo{padding:9px 14px 11px;font-size:.92rem}
.mcard .fila{display:flex;justify-content:space-between;gap:8px;padding:2px 0;border-bottom:1px dashed #e3e8f0}
.mcard .fila:last-child{border-bottom:0}
.mcard .fila>span:first-child{white-space:nowrap;flex:0 0 auto}
.barra{height:10px;border-radius:6px;background:#e7ebf1;overflow:hidden;margin:6px 0 8px}
.barra>i{display:block;height:100%;border-radius:6px}
.rot{font-size:.8rem;color:#5b6b83}
.lock{display:inline-block;border-radius:999px;padding:2px 10px;font-size:.78rem;font-weight:800;background:#fde8e8;color:#b42318;
  border:1px solid #f4b4ae;margin-right:6px}
.okc{display:inline-block;border-radius:999px;padding:2px 10px;font-size:.78rem;font-weight:800;background:#e3f6ea;color:#18794e;
  border:1px solid #b5e3c7;margin-right:6px}
</style>
"""

COLORES_FASE = {"practica": "#0b5cab", "evaluacion": "#7c3aed", "familiarizacion": "#6b7280"}
NOMBRE_FASE = {"practica": "Práctica", "evaluacion": "Evaluación", "familiarizacion": "Familiarización"}
COLOR_SEM = {"rojo": "#d64545", "amarillo": "#e0a100", "verde": "#1f9d55"}
TXT_SEM = {"rojo": "Atención", "amarillo": "Seguimiento", "verde": "Sin alertas"}


def inyectar_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def chip(texto: str, color: str = "#6b7280", fg: str = "#fff") -> str:
    return f'<span class="chip" style="background:{color};color:{fg}">{h(texto)}</span>'


def chip_fase(fase: str) -> str:
    return chip(NOMBRE_FASE.get(fase, fase), COLORES_FASE.get(fase, "#6b7280"))


EMOJI_MOD = {"M1": "⬜", "M2": "🟦", "M3": "🔹", "M4": "🟩", "M5": "🟨", "M6": "🟧", "M7": "🟪"}


def etiqueta_modulo(ins, m: str, n: int | None = None) -> str:
    """Texto para selectores (no admiten color): cuadrito del color del módulo + nombre corto (+ cantidad)."""
    return f"{EMOJI_MOD.get(m, '▫️')} {ins.nombre_modulo(m, True)}" + (f" · {n}" if n is not None else "")


def chip_modulo(plan, ins, m: str) -> str:
    bg, fg = plan.color(m)
    return chip(ins.nombre_modulo(m, True), bg, fg)


def banda(plan, ins, m: str, puesto: str, cuenta: int, tope: int | None, nota: str = "") -> str:
    """Franja con el color del módulo para encabezar cada puesto (nombre del módulo, puesto y estudiantes/tope)."""
    bg, fg = plan.color(m)
    cnt = f"{cuenta}" + (f" / {tope}" if tope else "")
    sub = f"<small>{h(nota)}</small>" if nota else ""
    ttl = h(ins.nombre_modulo(m, True)) + (f" · {h(puesto)}" if puesto else "")
    return (f'<div class="banda" style="background:{bg};color:{fg}"><div class="tit">{ttl}{sub}</div>'
            f'<div class="cnt">👥 {cnt}</div></div>')


def _oscurecer(hex_: str, f: float = 0.35) -> str:
    x = hex_.lstrip("#")
    r, g, b = (int(x[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (int(r * (1 - f)), int(g * (1 - f)), int(b * (1 - f)))


def tarjeta_modulo(plan, ins, grupo: str, r: dict, regla_html: str = "") -> str:
    """Tarjeta del Panorama: estudiantes/aforo del módulo, instructores, fases y puestos de cada franja."""
    m = r["modulo"]
    bg, fg = plan.color(m)
    aforo = r["aforo"]
    pct = min(1.0, r["estudiantes"] / aforo) if aforo else 0
    exc = bool(aforo and r["estudiantes"] > aforo)

    def franja(titulo: str, pares: list) -> str:
        items = " · ".join(
            f"{h(p)} <b>{c}</b>" + (f"/{plan.tope_puesto(grupo, m, p)}" if plan.tope_puesto(grupo, m, p) else "")
            for p, c in pares)
        return f'<div class="fila"><span>{titulo}</span><span style="text-align:right">{items}</span></div>'

    fases = " · ".join(x for x in (f"✍️ {r['practican']} practican" if r["practican"] else "",
                                   f"🎯 {r['evaluan']} evalúan" if r["evaluan"] else "") if x)
    inst = f"👩‍🏫 {r['instructores']} instructor{'es' if r['instructores'] != 1 else ''}" if r["instructores"] else ""
    cnt = f"{r['estudiantes']}" + (f" / {aforo}" if aforo else "")
    return (f'<div class="mcard"><div class="cab" style="background:{bg};color:{fg}"><span>{h(ins.nombre_modulo(m, True))}</span>'
            f'<span>👥 {cnt}{" ⚠️" if exc else ""}</span></div><div class="cuerpo">'
            f'<div class="barra"><i style="width:{pct * 100:.0f}%;background:{_oscurecer(bg) if exc is False else "#d64545"}"></i></div>'
            f'<div class="fila"><span>{inst}</span><span>{fases}</span></div>'
            f'{franja("☀️ 08–16", r["puestos_am"])}{franja("🌙 16–20", r["puestos_pm"])}'
            f'{("<div style=margin-top:6px>" + regla_html + "</div>") if regla_html else ""}</div></div>')


def chip_semaforo(sem: str) -> str:
    return chip(TXT_SEM[sem], COLOR_SEM[sem])


def kpi(valor, etiqueta: str) -> str:
    return f'<div class="kpi"><b>{h(str(valor))}</b><span>{h(etiqueta)}</span></div>'


def kpis(items: list[tuple[str, object]]) -> None:
    cols = st.columns(len(items))
    for c, (et, v) in zip(cols, items):
        c.markdown(kpi(v, et), unsafe_allow_html=True)


def hero(titulo: str, subtitulo: str = "") -> None:
    st.markdown(f'<div class="eaet-hero"><h2>{h(titulo)}</h2><p>{h(subtitulo)}</p></div>', unsafe_allow_html=True)


def aviso_fuera_de_calendario() -> None:
    if st.session_state.get("fecha_simulada"):
        st.warning("Hoy está fuera del calendario del EAET: se muestra una fecha de simulación. "
                   "Puede cambiarla en 📅 (arriba a la derecha).", icon="🗓️")


def cabecera(ctx, fecha, estado_envio: dict) -> None:
    """Franja superior: instructor (con su menú de cuenta), fecha operativa y estado de la conexión con Make."""
    from . import auth
    c1, c1b, c2, c3 = st.columns([5, 1.4, 3, 4], vertical_alignment="center")
    u = st.session_state.get("usuario") or {}
    rol = "" if u.get("rol") != "jefatura" else " · Jefatura"
    c1.markdown(f"**🛫 EAET** — {h(st.session_state.get('instructor', ''))}{rol}")
    with c1b:
        auth.panel_cuenta()
    lo, hi = ctx.plan.rango()
    with c2.popover(f"📅 {fx.corto(fecha)}", width="stretch"):
        def _sync():
            st.session_state["fecha"] = st.session_state["fecha_widget"]
            st.session_state["fecha_simulada"] = False
        st.date_input("Fecha operativa", value=fecha, min_value=lo, max_value=hi, key="fecha_widget", on_change=_sync)
        if u.get("id") == "_abierto":
            st.caption("⚠️ Modo abierto (sin PIN ni cuentas): solo para pruebas.")
    con = "🟢 Make conectado" if AJUSTES.webhook_url else "🟠 Modo local (sin Make)"
    pend = estado_envio["sin_enviar"] if AJUSTES.webhook_url else 0
    c3.markdown(f"{con} · {pend} sin respaldar" if pend else con)
