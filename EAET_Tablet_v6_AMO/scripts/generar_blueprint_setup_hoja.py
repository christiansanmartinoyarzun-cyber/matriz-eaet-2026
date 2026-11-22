"""Genera un blueprint de Make de UNA sola ejecución que deja listo el libro de Google Sheets.

Hace dos llamadas a la API de Sheets (sin trigger: se ejecuta con «Run once»):
  1. values:batchClear   -> vacía las filas de datos de eventos / evaluaciones / incidentes / hoja_vida (borra pruebas).
  2. values:batchUpdate  -> escribe, como fórmulas NATIVAS de Google, las pestañas calculadas:
        hoja_vida_actual  última foto de cada estudiante (A2)
        ficha             datos del estudiante elegido en B1 (B4:B30) + historial turno a turno (A34:A35)

Uso (Make → escenario nuevo → ⋯ → Import Blueprint → Run once → borrar el escenario):
    python scripts/generar_blueprint_setup_hoja.py --libro 1AbC… --google 123 [--separador ,] --salida /ruta/setup.json

Por qué así y no con un .xlsx: al importar un .xlsx, Google Sheets no entiende SORTN ni los rangos abiertos (A2:AA)
y deja #NAME? / #ERROR!. Escritas por la API con USER_ENTERED, las fórmulas funcionan tal cual.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

CAMPOS_FICHA = 27  # filas A4:A30 de «ficha» (una por columna de hoja_vida)


def _separador(formula: str, sep: str) -> str:
    """Cambia la coma que separa argumentos por `sep` (fuera de textos entre comillas).

    La API de Sheets interpreta las fórmulas con la configuración regional del libro: en es_CL (y otras) el
    separador de argumentos es «;» y una fórmula con «,» queda como #ERROR!.
    """
    if sep == ",":
        return formula
    salida, dentro = [], False
    for ch in formula:
        if ch == '"':
            dentro = not dentro
        salida.append(sep if (ch == "," and not dentro) else ch)
    return "".join(salida)


def cuerpos(max_fila_ficha: int = 30, sep: str = ";") -> tuple[dict, dict]:
    limpiar = {"ranges": ["eventos!A2:K", "evaluaciones!A2:L", "incidentes!A2:I", "hoja_vida!A2:AA"]}
    # IMPORTANTE: columnas COMPLETAS (A:AA), nunca «A2:AA». Make agrega filas con insertDataOption=INSERT_ROWS; cuando la
    # pestaña solo tiene el encabezado, la primera inserción cae justo en la fila 2 y Sheets desplaza un rango «A2:AA»
    # a «A5:AA» (dejando fuera los primeros datos para siempre). Las columnas completas no se desplazan; la fila 1 se
    # excluye con ROW(...)>1.
    ficha_b = [
        [f'=IFERROR(INDEX(hoja_vida_actual!$A:$AA,MATCH($B$1,hoja_vida_actual!$C:$C,0),'
         f'MATCH($A{r},hoja_vida_actual!$A$1:$AA$1,0)),"")']
        for r in range(4, max_fila_ficha + 1)
    ]
    # Última foto por estudiante: se ordena de la fila más reciente a la más antigua (por posición de fila, no por fecha,
    # para que dos cierres el mismo día elijan el último) y SORTN deja la primera aparición de cada estudiante_id.
    datos = 'hoja_vida!C:C<>"",ROW(hoja_vida!C:C)>1'
    actual = (f'=IFERROR(SORTN(SORT(FILTER(hoja_vida!A:AA,{datos}),'
              f'FILTER(ROW(hoja_vida!C:C),{datos}),FALSE),9^9,2,3,TRUE),"")')
    historial = '=IFERROR(FILTER(hoja_vida!A:AA,hoja_vida!C:C=$B$1,ROW(hoja_vida!C:C)>1),"Sin registros todavía")'
    actualizar = {
        "valueInputOption": "USER_ENTERED",
        "data": [
            {"range": "hoja_vida_actual!A2", "values": [[_separador(actual, sep)]]},
            {"range": f"ficha!B4:B{max_fila_ficha}", "values": [[_separador(f[0], sep)] for f in ficha_b]},
            {"range": "ficha!A34", "values": [["=ARRAYFORMULA(hoja_vida!A1:AA1)"]]},
            {"range": "ficha!A35", "values": [[_separador(historial, sep)]]},
        ],
    }
    return limpiar, actualizar


def construir(libro: str, google: int | None, sep: str = ";") -> dict:
    limpiar, actualizar = cuerpos(sep=sep)

    def modulo(id_: int, url: str, cuerpo: dict, x: int) -> dict:
        return {
            "id": id_, "module": "google-sheets:makeAPICall", "version": 2,
            "parameters": {"__IMTCONN__": google},
            "mapper": {"url": url, "method": "POST", "headers": [], "qs": [],
                       "body": json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))},
            "metadata": {"designer": {"x": x, "y": 0}},
        }

    return {
        "name": "EAET setup (borrar)",
        "flow": [modulo(1, f"/spreadsheets/{libro}/values:batchClear", limpiar, 0),
                 modulo(2, f"/spreadsheets/{libro}/values:batchUpdate", actualizar, 300)],
        "metadata": {
            "instant": False, "version": 1,
            "scenario": {"roundtrips": 1, "maxErrors": 3, "autoCommit": True, "autoCommitTriggerLast": True,
                         "sequential": False, "slots": None, "confidential": False, "dataloss": False, "dlq": False,
                         "freshVariables": False},
            "designer": {"orphans": []}, "zone": "us2.make.com",
        },
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--libro", default="ID_DEL_LIBRO_DE_GOOGLE_SHEETS")
    ap.add_argument("--google", type=int, default=None, help="ID de la conexión Google de Make")
    ap.add_argument("--separador", default=";", choices=[";", ","],
                    help="separador de argumentos de fórmulas del libro: «;» (es_CL, es_ES…) o «,» (en_US)")
    ap.add_argument("--salida", default=str(RAIZ / "make" / "blueprint_setup_hoja.json"))
    a = ap.parse_args()
    Path(a.salida).write_text(json.dumps(construir(a.libro, a.google, a.separador), ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print("escrito", a.salida)
