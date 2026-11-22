"""Genera el blueprint (JSON importable) del escenario «EAET Tablet» de Make.

Uso (en Make: escenario nuevo → ⋯ → Import Blueprint):
    python scripts/generar_blueprint_make.py                                     # plantilla con marcadores → make/blueprint_eaet_tablet.json
    python scripts/generar_blueprint_make.py --libro 1AbC… --google 123 --gmail 456 --salida /ruta/mi_blueprint.json

El escenario recibe el webhook de la app, valida la clave y reparte:
    A  cierre_turno ................. Gmail: informe de cierre
    B  cierre_turno | respaldo ...... Sheets «eventos»      (1 llamada a la API de Sheets con TODAS las filas)
    C  cierre_turno ................. Sheets «hoja_vida»    (1 llamada)
    D  evaluacion_final ............. Sheets «evaluaciones» + «eventos»
    E  incidente .................... Sheets «incidentes» + «eventos» + (alerta = SI) Gmail

Las filas llegan ya armadas por la app como matrices JSON de texto (`v_eventos`, `v_evaluaciones`, `v_incidentes`,
`v_hoja_vida`) y se envían tal cual a `values:append` (valueInputOption=RAW): una sola operación por pestaña.
La CLAVE del filtro NO se escribe aquí: queda el marcador CAMBIAR_CLAVE y se reemplaza a mano en Make (y en los secretos de la app).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _igual(campo: str, valor: str) -> dict:
    return {"a": "{{1.%s}}" % campo, "b": valor, "o": "text:equal"}


def _existe(campo: str) -> dict:
    return {"a": "{{1.%s}}" % campo, "o": "exist"}


def _filtro(nombre: str, *grupos_or: list[dict]) -> dict:
    return {"name": nombre, "conditions": [list(g) for g in grupos_or]}


def _meta(x: int, y: int) -> dict:
    return {"designer": {"x": x, "y": y}}


def construir(libro: str, google: int | None, gmail: int | None) -> dict:
    def sheets(id_: int, hoja: str, campo: str, x: int, y: int, filtro: dict | None = None) -> dict:
        m = {
            "id": id_, "module": "google-sheets:makeAPICall", "version": 2,
            "parameters": {"__IMTCONN__": google},
            "mapper": {
                "url": f"/spreadsheets/{libro}/values/{hoja}:append",   # el módulo ya antepone https://sheets.googleapis.com/v4
                "method": "POST",
                "headers": [],
                "qs": [{"key": "valueInputOption", "value": "RAW"}, {"key": "insertDataOption", "value": "INSERT_ROWS"}],
                "body": '{"majorDimension":"ROWS","values":{{1.%s}}}' % campo,
            },
            "metadata": _meta(x, y),
        }
        if filtro:
            m["filter"] = filtro
        return m

    def correo(id_: int, asunto: str, html: str, x: int, y: int, filtro: dict) -> dict:
        return {
            "id": id_, "module": "google-email:sendAnEmail", "version": 4,
            "parameters": {"__IMTCONN__": gmail},
            "mapper": {"to": '{{split(1.destinatarios; ",")}}', "subject": "{{1.%s}}" % asunto,
                       "contentType": "html", "content": "{{1.%s}}" % html},
            "filter": filtro,
            "metadata": _meta(x, y),
        }

    webhook = {
        "id": 1, "module": "gateway:CustomWebHook", "version": 1,
        "parameters": {"hook": None, "maxResults": 1}, "mapper": {},
        "metadata": {**_meta(0, 0), "parameters": [
            {"name": "hook", "type": "hook:gateway-webhook", "label": "Webhook", "required": True},
            {"name": "maxResults", "type": "number", "label": "Maximum number of results"}]},
    }
    router = {
        "id": 2, "module": "builtin:BasicRouter", "version": 1, "mapper": None,
        "filter": _filtro("Clave válida", [_igual("clave", "CAMBIAR_CLAVE")]),
        "metadata": _meta(300, 0),
        "routes": [
            {"flow": [correo(3, "asunto", "informe_html", 600, -450, _filtro("A · Informe de cierre", [_igual("tipo", "cierre_turno")]))]},
            {"flow": [sheets(4, "eventos", "v_eventos", 600, -225,
                             _filtro("B · Historial (cierre y respaldo)",
                                     [_igual("tipo", "cierre_turno"), _existe("v_eventos")],
                                     [_igual("tipo", "respaldo"), _existe("v_eventos")]))]},
            {"flow": [sheets(5, "hoja_vida", "v_hoja_vida", 600, 0,
                             _filtro("C · Hoja de vida", [_igual("tipo", "cierre_turno"), _existe("v_hoja_vida")]))]},
            {"flow": [sheets(6, "evaluaciones", "v_evaluaciones", 600, 225,
                             _filtro("D · Evaluación cerrada", [_igual("tipo", "evaluacion_final"), _existe("v_evaluaciones")])),
                      sheets(7, "eventos", "v_eventos", 900, 225)]},
            {"flow": [sheets(8, "incidentes", "v_incidentes", 600, 450,
                             _filtro("E · Incidente", [_igual("tipo", "incidente"), _existe("v_incidentes")])),
                      sheets(9, "eventos", "v_eventos", 900, 450),
                      correo(10, "alerta_asunto", "alerta_html", 1200, 450, _filtro("Solo si alerta = SI", [_igual("alerta", "SI")]))]},
        ],
    }
    return {
        "name": "EAET Tablet",
        "flow": [webhook, router],
        "metadata": {
            "instant": True, "version": 1,
            "scenario": {"roundtrips": 1, "maxErrors": 3, "autoCommit": True, "autoCommitTriggerLast": True,
                         "sequential": False, "slots": None, "confidential": False, "dataloss": False, "dlq": True,
                         "freshVariables": False},
            "designer": {"orphans": []},
            "zone": "us2.make.com",
        },
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--libro", default="ID_DEL_LIBRO_DE_GOOGLE_SHEETS", help="ID del libro «EAET Tablet · Registro» (el texto largo de su URL)")
    ap.add_argument("--google", type=int, default=None, help="ID de la conexión Google de Make (Credentials → Connections)")
    ap.add_argument("--gmail", type=int, default=None, help="ID de la conexión Gmail de Make")
    ap.add_argument("--salida", default=str(RAIZ / "make" / "blueprint_eaet_tablet.json"))
    a = ap.parse_args()
    bp = construir(a.libro, a.google, a.gmail)
    Path(a.salida).write_text(json.dumps(bp, ensure_ascii=False, indent=2), encoding="utf-8")
    print("escrito", a.salida)
