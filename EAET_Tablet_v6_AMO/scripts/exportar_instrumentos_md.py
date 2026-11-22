"""Exporta TODOS los instrumentos (YAML) a un documento legible: docs/INSTRUMENTOS_COMPLETOS.md.

Uso:  python scripts/exportar_instrumentos_md.py
Útil para revisión por la Unidad Académica (no hace falta leer YAML).
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import yaml  # noqa: E402

ESC = yaml.safe_load((RAIZ / "instrumentos" / "escalas.yaml").read_text(encoding="utf-8"))
CON = yaml.safe_load((RAIZ / "instrumentos" / "conductual.yaml").read_text(encoding="utf-8"))
TIPO = {"procedimiento": "Procedimiento", "conocimiento": "Conocimiento", "analisis_imagen": "Análisis de imagen",
        "registro": "Registro", "comunicacion": "Comunicación", "decision": "Decisión"}


def esc(t: str) -> str:
    return str(t).replace("|", "\\|")


out = ["# Instrumentos completos del EAET (versión rediseñada)", "",
       "_Generado desde `instrumentos/*.yaml`. Para cambiar un texto, edite el YAML y vuelva a ejecutar "
       "`python scripts/exportar_instrumentos_md.py`._", "",
       "## Escala técnica única (módulos M2–M7)", "",
       "| Nivel | Nombre |", "|---|---|"]
for n in ESC["niveles"]:
    out.append(f"| **{n['valor']}** | {n['etiqueta']} |")
out += ["", "### Criterios observables por tipo de indicador", "", "| Tipo | 3 · Logrado | 2 · Con apoyo | 1 · En desarrollo | 0 · No logrado |", "|---|---|---|---|---|"]
for t, a in ESC["anclas"].items():
    out.append(f"| {TIPO.get(t, t)} | {esc(a[3])} | {esc(a[2])} | {esc(a[1])} | {esc(a[0])} |")
out += ["", f"**Indicador crítico (⚠):** vale ×{ESC['critico']['peso']}; si queda en 0 la nota no supera {ESC['critico']['tope_nota']}; "
        f"en 1 genera alerta en la hoja de vida.", ""]

for m in sorted((RAIZ / "instrumentos" / "modulos").glob("M*.yaml")):
    d = yaml.safe_load(m.read_text(encoding="utf-8"))
    peso = ESC["pesos_nota_final"].get(d["id"], "")
    out += [f"## {d['id']} · {d['nombre']}  ({peso} % de la nota final)", ""]
    if d.get("estado") == "borrador":
        out += ["> ⚠ **BORRADOR** — no se entregó la pauta original de este módulo. Validar con la Unidad Académica.", ""]
    out += [f"*Origen:* {d['pauta_origen']}", ""]
    if d.get("ramas"):
        out += ["*Escenarios:* " + "; ".join(f"`{k}`" for k in d["ramas"]), ""]
    total = crit = 0
    for c in d["competencias"]:
        out += [f"### {c['id']} · {c['nombre']}", "", f"_Resultado esperado:_ {c['resultado']}", "",
                "| ID | Indicador observable | Tipo | Qué se mira | Crítico | Origen |", "|---|---|---|---|---|---|"]
        for i in c["indicadores"]:
            total += 1
            crit += bool(i.get("critico"))
            marca = "⚠ Sí" if i.get("critico") else ""
            sit = " _(situacional)_" if i.get("situacional") else ""
            rama = f" _[{', '.join(i['ramas'])}]_" if i.get("ramas") else ""
            out.append(f"| {i['id']} | {esc(i['texto'])}{sit}{rama} | {TIPO.get(i['tipo'], i['tipo'])} | {esc(i.get('observa', ''))} | {marca} | {', '.join(i.get('origen', []))} |")
        cm = c.get("comentarios", {})
        out += ["", "**Comentarios predefinidos** — A reforzar: " + " · ".join(cm.get("mejorar", [])) +
                " — Destacar: " + " · ".join(cm.get("destacar", [])), ""]
    out += [f"**Total:** {total} indicadores, {crit} críticos.", ""]
    for mg in d.get("migrados_a_conductual", []):
        out.append(f"- Migrado a la pauta conductual ({mg['destino']}): «{mg['texto']}» (original {mg['origen']}).")
    for nd in d.get("notas_diseno", []):
        out.append(f"- Nota de diseño: {nd}")
    out.append("")

out += ["## Pauta conductual (Evaluación N°8 · 15 %)", "",
        "Escala por turno: **Logrado (2) · En desarrollo (1) · No logrado (0)**, con comentarios predefinidos. "
        "El sistema acumula los turnos y los convierte a la escala oficial del Anexo B (Siempre 3 · Frecuente 2 · Ocasionalmente 1 · Nunca 0).", ""]
for dim in CON["dimensiones"]:
    out += [f"### {dim['id']} · {dim['nombre']}", "", "| ID | Conducta (Anexo B) | Logrado | En desarrollo | No logrado |", "|---|---|---|---|---|"]
    for c in dim["conductas"]:
        a = c["anclas"]
        out.append(f"| {c['id']} | {esc(c['texto'])} | {esc(a['L'])} | {esc(a['ED'])} | {esc(a['NL'])} |")
    out.append("")
out += ["### Equivalencia al Anexo B", "", "| Puntaje | Criterio | Condición (proporción s de logro ponderado) | Máx. «No logrado» |", "|---|---|---|---|"]
for e in CON["equivalencia_anexo_b"]:
    out.append(f"| {e['puntaje']} | {e['criterio']} | s ≥ {e['s_min']:.2f} | {'sin límite' if e['max_nl'] >= 999 else e['max_nl']} |")
out += ["", "### Asistencia y atrasos (automático)", "", "| Puntaje | Asistencia | Atrasos |", "|---|---|---|"]
for a, t in zip(CON["asistencia"]["bandas"], CON["atrasos"]["bandas"]):
    out.append(f"| {a['puntaje']} | {a['etiqueta']} | {t['etiqueta']} |")
out += ["", "### Incidentes predefinidos", "", "| ID | Incidente | Gravedad sugerida | Conducta afectada |", "|---|---|---|---|"]
for i in CON["incidentes"]:
    out.append(f"| {i['id']} | {i['texto']} | {i['sugerida']} | {i['conducta'] or '—'} |")
out += ["", "### Reconocimientos predefinidos", ""] + [f"- {f['texto']}" for f in CON["felicitaciones"]] + [""]

dest = RAIZ / "docs" / "INSTRUMENTOS_COMPLETOS.md"
dest.write_text("\n".join(out), encoding="utf-8")
print("escrito", dest, len(out), "líneas")
