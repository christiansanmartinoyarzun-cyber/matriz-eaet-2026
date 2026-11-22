"""Importador de la programación EAET: Excel (PROGRAMACION_EAET_*.xlsx) → plan.json v2 + informe de verificación.

El Excel es la fuente de verdad. Se lee principalmente «G1/G2 LISTAS DIARIAS» (puesto de 08:00–16:00 y de 16:00–20:00 y
marca [E] de evaluación por estudiante y turno) y se contrasta con PANORAMA, GRUPO 1/2, RESUMEN e INSTRUCTORES.
No lee ni escribe RUT. Requiere `openpyxl` (solo se usa al importar; la app lee el plan.json ya generado).
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ── catálogo de módulos (el Excel usa códigos FAM/FIS/…; la app, M1…M7) ───────────────────────────
ORDEN_EXCEL = ["FAM", "FIS", "PCA", "CAR", "BHS", "EJ", "PCS"]
CODIGO_APP = {"FAM": "M1", "FIS": "M2", "PCA": "M3", "CAR": "M4", "BHS": "M5", "PCS": "M6", "EJ": "M7"}
NOMBRE = {"FAM": ("Familiarización con la unidad aeroportuaria", "Familiarización"),
          "FIS": ("Fiscalización", "Fiscalización"),
          "PCA": ("Inspección de personas y vehículos (PCA)", "PCA"),
          "CAR": ("Carga", "Carga"),
          "BHS": ("Equipaje de bodega (BHS)", "BHS"),
          "EJ": ("Ejercicios prácticos", "Ejercicios prácticos"),
          "PCS": ("Pasajeros y equipaje de mano (PCS)", "PCS")}
COLOR_DEFECTO = {"FAM": ("#D9D9D9", "#000000"), "FIS": ("#5B9BD5", "#FFFFFF"), "PCA": ("#CDEFFF", "#000000"),
                 "CAR": ("#92D050", "#000000"), "BHS": ("#FFE066", "#000000"), "EJ": ("#C9A0F0", "#000000"),
                 "PCS": ("#F4A460", "#000000")}
# Estructura mínima si el RESUMEN no se puede leer (reglas de negocio del proyecto)
ESTRUCTURA_DEFECTO = {"FAM": (1, 0, None), "FIS": (2, 1, None), "PCA": (2, 1, None), "CAR": (2, 1, None),
                      "BHS": (2, 1, None), "EJ": (1, 1, None), "PCS": (13, 1, 11)}
PCS_T1 = {"NACIONAL ORIENTE", "NACIONAL PONIENTE"}
PCS_T2 = {"INTERNACIONAL", "TRANSBORDO INTERNACIONAL"}


def cod_modulo(txt: str) -> str | None:
    t = _sa(txt).upper()
    if t.startswith("FAMILIARIZ"):
        return "FAM"
    for clave, cod in (("(PCS)", "PCS"), ("(BHS)", "BHS"), ("(PCA)", "PCA"), ("FISCALIZ", "FIS"), ("CARGA", "CAR"),
                       ("EJERCICIOS", "EJ")):
        if clave in t:
            return cod
    return None


# ── utilidades de texto ───────────────────────────────────────────────────────────────────────
def _sa(s) -> str:
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()


def limpiar(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def clave_nombre(s: str) -> tuple[str, ...]:
    """Clave independiente del orden («Apellido, Nombre» o «Nombre Apellido»), tildes y mayúsculas."""
    return tuple(sorted(re.sub(r"[^a-z ]", " ", _sa(s).lower()).split()))


def _fecha(txt: str) -> date | None:
    m = re.search(r"(\d{2})-(\d{2})-(\d{4})", str(txt or ""))
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def _rgb(v) -> str | None:
    s = str(v or "")
    return "#" + s[-6:].upper() if re.fullmatch(r"[0-9A-Fa-f]{8}", s) else None


def terminal(mod: str, puesto: str) -> str:
    p = limpiar(puesto).upper()
    m = re.search(r"\bT([12])$", p)
    if mod in ("FIS", "BHS"):
        return f"T{m[1]}" if m else ""
    if mod == "PCS":
        if m:
            return f"T{m[1]}"
        return "T1" if p in PCS_T1 else "T2" if p in PCS_T2 else ""
    return ""


def _limpia_puesto(p) -> str:
    return limpiar(re.sub(r"\((?:todo el turno|EVALUACI[ÓO]N)\)", "", str(p or ""), flags=re.I))


# ── informe de verificación ───────────────────────────────────────────────────────────────────
class Informe:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, regla: str, problemas: list[str], ok_detalle: str = "", nivel: str = "error") -> None:
        ok = not problemas
        self.items.append({"regla": regla, "ok": ok, "nivel": "ok" if ok else nivel,
                           "detalle": ok_detalle if ok else f"{len(problemas)} problema(s)",
                           "ejemplos": problemas[:8]})

    @property
    def errores(self) -> int:
        return sum(1 for i in self.items if not i["ok"] and i["nivel"] == "error")

    @property
    def avisos(self) -> int:
        return sum(1 for i in self.items if not i["ok"] and i["nivel"] == "aviso")

    def markdown(self) -> str:
        out = ["# Verificación del plan importado desde el Excel", ""]
        out.append(f"**{len(self.items)} comprobaciones · {self.errores} con error · {self.avisos} aviso(s).**")
        out += ["", "| Comprobación | Resultado | Detalle |", "|---|---|---|"]
        for i in self.items:
            r = "✔ CUMPLE" if i["ok"] else ("✖ FALLA" if i["nivel"] == "error" else "⚠ AVISO")
            out.append(f"| {i['regla']} | {r} | {i['detalle']} |")
        for i in self.items:
            if i["ejemplos"]:
                out += ["", f"**{i['regla']}** — ejemplos:"] + [f"- {e}" for e in i["ejemplos"]]
        return "\n".join(out) + "\n"


# ── lectura de hojas ──────────────────────────────────────────────────────────────────────────
RE_TITULO = re.compile(r"GRUPO\s+(\d)\s*\(Secc\.\s*([\d\-]+)\)\s*·\s*TURNO\s+(\d+)\s+de\s+(\d+)\s*·\s*\S+\s+(\d{2}-\d{2}-\d{4})")


def _leer_listas(ws, grupo: str) -> dict:
    """Devuelve {'secciones', 'n_turnos', 'fechas': {n: date}, 'filas': [dict]} desde «G? LISTAS DIARIAS»."""
    fechas: dict[int, date] = {}
    filas: list[dict] = []
    n_actual = None
    n_total = None
    secciones = ""
    for r in ws.iter_rows(values_only=True):
        a = r[0]
        if isinstance(a, str):
            m = RE_TITULO.search(a)
            if m:
                if m[1] != grupo:
                    raise ValueError(f"La hoja de grupo {grupo} contiene el título de otro grupo: {a[:80]}")
                n_actual, n_total, secciones = int(m[3]), int(m[4]), m[2]
                d = _fecha(m[5])
                if n_actual in fechas and fechas[n_actual] != d:
                    raise ValueError(f"Turno {n_actual} del grupo {grupo} con dos fechas distintas")
                fechas[n_actual] = d
            continue
        if isinstance(a, (int, float)) and r[1] and r[3] and n_actual:
            mod_txt = limpiar(r[3])
            ev = mod_txt.endswith("[E]")
            mod_txt = limpiar(mod_txt.replace("[E]", ""))
            filas.append({"n": n_actual, "n_lista": int(a), "nombre": limpiar(r[1]), "seccion": str(r[2]).strip(),
                          "cod": cod_modulo(mod_txt), "modulo_txt": mod_txt, "eval": ev,
                          "am": _limpia_puesto(r[4]), "pm": _limpia_puesto(r[5])})
    return {"secciones": secciones, "n_turnos": n_total, "fechas": fechas, "filas": filas}


def _leer_panorama(ws) -> dict[str, dict[tuple, list[tuple[str, bool]]]]:
    out: dict[str, dict] = {}
    g = None
    for r in ws.iter_rows(values_only=True):
        a = r[0]
        if not isinstance(a, str):
            continue
        m = re.match(r"GRUPO\s+(\d)", a)
        if m:
            g = m[1]
            out[g] = {}
            continue
        m = re.match(r"^(.*)\s\(S(\d)\)$", a.strip())
        if m and g:
            cods = [limpiar(c) for c in r[1:] if c not in (None, "")]
            out[g][clave_nombre(m[1])] = [(c.split("·")[0], c.endswith("·E")) for c in cods]
    return out


def _celda_grupo(txt: str) -> dict:
    t = limpiar(txt)
    if t.upper().startswith("FAMILIARIZ"):
        return {"orden": 0, "eval": False, "am": "FAM", "pm": "FAM"}
    m = re.match(r"^(\d+)\.\s*(.*)$", t)
    orden = int(m[1]) if m else None
    resto = m[2] if m else t
    ev = bool(re.search(r"\(EVALUACI[ÓO]N\)", resto, re.I))
    resto = _limpia_puesto(resto)
    partes = [limpiar(p) for p in resto.split("→")]
    return {"orden": orden, "eval": ev, "am": partes[0], "pm": partes[-1]}


def _leer_grupo(ws) -> dict:
    """Hoja «GRUPO n»: fechas de la cabecera y por estudiante {clave: [celda…]}."""
    fechas: list[date] = []
    est: dict = {}
    for r in ws.iter_rows(values_only=True):
        if r[0] == "Secc.":
            fechas = [_fecha(c) for c in r[3:] if c]
            continue
        if fechas and r[2] and r[1] not in (None, "") and re.fullmatch(r"\d+", str(r[1])):
            est[clave_nombre(r[2])] = {"seccion": str(r[0]).strip(), "n": int(r[1]), "nombre": limpiar(r[2]),
                                       "celdas": [_celda_grupo(c) for c in r[3:3 + len(fechas)] if c is not None]}
    return {"fechas": fechas, "estudiantes": est}


def _leer_resumen(ws) -> dict:
    """Estructura por módulo, aforos, instructores y totales declarados en RESUMEN."""
    res: dict = {"estructura": {}, "aforo": {"1": {}, "2": {}}, "instructores": {}, "estudiantes": {}, "total": None,
                 "por_seccion": {}}
    filas = list(ws.iter_rows(values_only=True))
    en_tabla = False
    for r in filas:
        a = r[0]
        if a == "Módulo" and any("Estructura" in str(c) for c in r if c):
            en_tabla = True
            continue
        if en_tabla:
            if a == "TOTAL" or a is None:
                en_tabla = False
                continue
            cod = cod_modulo(str(a))
            if not cod:
                continue
            estr = str(r[2] or "")
            mp = re.search(r"(\d+)\s+pr[aá]cticas?", estr)
            me = re.search(r"(\d+)\s+evaluaci", estr)
            md = re.search(r"desde el turno (\d+)", estr)
            if cod == "FAM":
                prac, ev, desde = 1, 0, None
            else:
                prac, ev, desde = (int(mp[1]) if mp else None, int(me[1]) if me else None, int(md[1]) if md else None)
            res["estructura"][cod] = (prac, ev, desde)
            for g, c in (("1", r[3]), ("2", r[4])):
                if isinstance(c, (int, float)):
                    res["aforo"][g][cod] = int(c)
            if isinstance(r[6], (int, float)):
                res["instructores"][cod] = int(r[6])
        if a == "Estudiantes":
            res["estudiantes"] = {"1": r[2], "2": r[4] if len(r) > 4 else None}
        if a == "Estudiantes por sección":
            for g, c in (("1", r[2]), ("2", r[4] if len(r) > 4 else None)):
                res["por_seccion"][g] = {m[1]: int(m[2]) for m in re.finditer(r"S(\d+):\s*(\d+)", str(c or ""))}
    for r in filas:                       # total de estudiantes (tarjeta superior)
        if r[0] == "ESTUDIANTES":
            nxt = filas[filas.index(r) + 1]
            if isinstance(nxt[0], (int, float)):
                res["total"] = int(nxt[0])
    return res


def _leer_instructores(ws) -> dict:
    out: dict = {}
    for r in ws.iter_rows(values_only=True):
        cod = cod_modulo(str(r[0] or "")) if r[0] and r[0] != "TOTAL" else None
        if cod and isinstance(r[1], (int, float)):
            m = re.match(r"\s*(\d+)\s*/\s*(\d+)", str(r[3] or ""))
            out[cod] = {"cantidad": int(r[1]), "distribucion": limpiar(r[2]),
                        "aforo": {"1": int(m[1]), "2": int(m[2])} if m else {}, "puestos_texto": limpiar(r[4])}
    return out


def _topes_pcs(texto: str) -> tuple[dict, dict]:
    """{grupo: {puesto: tope}}, {grupo: tope_por_terminal} desde el texto libre de INSTRUCTORES."""
    por_puesto: dict[str, dict] = {}
    por_term: dict[str, int] = {}
    piezas = re.split(r"Grupo\s+(\d)\s*\(", texto)
    for i in range(1, len(piezas) - 1, 2):
        g, cuerpo = piezas[i], piezas[i + 1]
        cab, _, items = cuerpo.partition("):")
        mt = re.search(r"(\d+)\s+por terminal", cab)
        if mt:
            por_term[g] = int(mt[1])
        for parte in items.split("·"):
            mt = re.match(r"\s*T([12])\s+(.*)", parte.strip())
            if not mt:
                continue
            for it in mt[2].split(","):
                mi = re.match(r"^(.*?)\s+(\d+)\.?\s*$", it.strip())
                if not mi:
                    continue
                t = _sa(mi[1]).lower()
                lado = "ORIENTE" if "oriente" in t else "PONIENTE"
                if t.startswith("nac"):
                    p = f"NACIONAL {lado}"
                elif t.startswith("prov"):
                    p = f"PROVEEDORES {lado} T{mt[1]}"
                elif t.startswith("inter"):
                    p = "INTERNACIONAL"
                elif t.startswith("transb"):
                    p = "TRANSBORDO INTERNACIONAL"
                else:
                    continue
                por_puesto.setdefault(g, {})[p] = int(mi[2])
    return por_puesto, por_term


def _leer_colores(ws) -> dict[str, tuple[str, str]]:
    out = {}
    for c in ws[2]:
        if isinstance(c.value, str):
            m = re.match(r"^(FAM|FIS|PCA|CAR|BHS|EJ|PCS)\s*=", c.value.strip())
            if m and c.fill is not None and c.fill.fill_type:
                fondo = _rgb(c.fill.fgColor.rgb)
                txt = _rgb(c.font.color.rgb) if c.font and c.font.color is not None else None
                if fondo:
                    out[m[1]] = (fondo, txt or "#000000")
    return out


# ── importación ───────────────────────────────────────────────────────────────────────────────
def importar(ruta: str | Path, previo: dict | None = None) -> tuple[dict, Informe]:
    """Lee el Excel y devuelve (plan v2, informe). El plan se escribe solo si `informe.errores == 0`."""
    import openpyxl

    ruta = Path(ruta)
    wb = openpyxl.load_workbook(ruta, data_only=True)
    inf = Informe()
    hojas = {n: wb[n] for n in wb.sheetnames}
    ws_grupo = {g: next(w for n, w in hojas.items() if n.startswith(f"GRUPO {g}")) for g in ("1", "2")}

    resumen = _leer_resumen(hojas["RESUMEN"])
    instr = _leer_instructores(hojas["INSTRUCTORES"])
    colores = {**COLOR_DEFECTO, **_leer_colores(hojas["PANORAMA"])}
    pan = _leer_panorama(hojas["PANORAMA"])
    estructura = {}
    for c in ORDEN_EXCEL:
        leido = resumen["estructura"].get(c) or (None, None, None)
        estructura[c] = tuple(v if v is not None else d for v, d in zip(leido, ESTRUCTURA_DEFECTO[c]))
    if resumen["estructura"].get("PCS", (0, 0, None))[2] is None:
        estructura["PCS"] = ESTRUCTURA_DEFECTO["PCS"]
    aforo = {g: {**{c: instr.get(c, {}).get("aforo", {}).get(g) for c in ORDEN_EXCEL if c != "FAM"},
                 **resumen["aforo"][g]} for g in ("1", "2")}

    listas = {g: _leer_listas(hojas[f"G{g} LISTAS DIARIAS"], g) for g in ("1", "2")}
    grupos_x = {g: _leer_grupo(ws_grupo[g]) for g in ("1", "2")}

    # estudiantes: orden de la lista del turno 1 (sección y apellido), id estable
    ids_previos = {}
    if previo:
        for gg in previo.get("grupos", {}).values():
            for e in gg["estudiantes"]:
                ids_previos[clave_nombre(e["nombre"])] = e["id"]
    est: dict[str, dict[tuple, dict]] = {"1": {}, "2": {}}
    problemas_lista: list[str] = []
    for g in ("1", "2"):
        for f in listas[g]["filas"]:
            k = clave_nombre(f["nombre"])
            e = est[g].setdefault(k, {"nombre": f["nombre"], "seccion": f["seccion"], "turnos": {}})
            if f["n"] in e["turnos"]:
                problemas_lista.append(f"G{g} T{f['n']}: {f['nombre']} aparece dos veces")
            e["turnos"][f["n"]] = f
            if f["n"] == 1:
                e["n_lista"] = f["n_lista"]
            if f["cod"] is None:
                problemas_lista.append(f"G{g} T{f['n']}: módulo desconocido «{f['modulo_txt']}»")
    inf.add("Lectura de las listas diarias", problemas_lista,
            f"{sum(len(v) for v in est.values())} estudiantes · {sum(len(listas[g]['filas']) for g in listas)} filas")

    # roster y conteos declarados
    p = []
    for g in ("1", "2"):
        decl = resumen["estudiantes"].get(g)
        if isinstance(decl, (int, float)) and int(decl) != len(est[g]):
            p.append(f"G{g}: RESUMEN declara {int(decl)} y las listas traen {len(est[g])}")
        pan_n = len(pan.get(g, {}))
        if pan_n != len(est[g]):
            p.append(f"G{g}: PANORAMA tiene {pan_n} y las listas {len(est[g])}")
        if len(grupos_x[g]["estudiantes"]) != len(est[g]):
            p.append(f"G{g}: hoja GRUPO tiene {len(grupos_x[g]['estudiantes'])} y las listas {len(est[g])}")
        cont = Counter(e["seccion"] for e in est[g].values())
        dec_sec = resumen["por_seccion"].get(g, {})
        if dec_sec and {k: v for k, v in cont.items()} != dec_sec:
            p.append(f"G{g}: estudiantes por sección {dict(cont)} ≠ RESUMEN {dec_sec}")
    if resumen["total"] and resumen["total"] != sum(len(v) for v in est.values()):
        p.append(f"Total {sum(len(v) for v in est.values())} ≠ {resumen['total']} del RESUMEN")
    inf.add("Cantidad de estudiantes y por sección (RESUMEN, PANORAMA, GRUPO y listas coinciden)", p,
            " · ".join(f"G{g}: {len(est[g])}" for g in est))

    # nombres únicos y sin RUT
    todas = Counter(k for g in est for k in est[g])
    inf.add("Nombres únicos entre ambos grupos (sin duplicados)", [" ".join(k) for k, v in todas.items() if v > 1],
            "168 nombres distintos" if sum(todas.values()) == 168 else f"{sum(todas.values())} nombres distintos")
    rut = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")
    hay_rut = [f"{n}!{c.coordinate}" for n, w in hojas.items() for r in w.iter_rows() for c in r
               if isinstance(c.value, str) and rut.search(c.value)]
    inf.add("El archivo no contiene RUT", hay_rut, "ningún RUT en el Excel")

    # calendario
    p = []
    fechas: dict[str, list[date]] = {}
    for g in ("1", "2"):
        fx = listas[g]["fechas"]
        n_tot = listas[g]["n_turnos"] or 29
        if sorted(fx) != list(range(1, n_tot + 1)):
            p.append(f"G{g}: turnos con fecha {len(fx)} de {n_tot}")
        fechas[g] = [fx[k] for k in sorted(fx)]
        if any(b <= a for a, b in zip(fechas[g], fechas[g][1:])):
            p.append(f"G{g}: fechas no crecientes")
        hx = grupos_x[g]["fechas"]
        if hx != fechas[g]:
            p.append(f"G{g}: fechas de la hoja GRUPO ≠ fechas de las listas")
    comp = set(fechas["1"]) & set(fechas["2"])
    if comp:
        p.append(f"Los grupos comparten días: {sorted(d.isoformat() for d in comp)[:4]}")
    inf.add("Calendario: 29 turnos por grupo, fechas crecientes, coinciden con GRUPO, y los grupos no comparten día", p,
            f"G1 {fechas['1'][0]:%d-%m-%Y} → {fechas['1'][-1]:%d-%m-%Y} · G2 {fechas['2'][0]:%d-%m-%Y} → {fechas['2'][-1]:%d-%m-%Y}")
    n_turnos = len(fechas["1"])

    # estructura por estudiante, orden de visita y fases
    p = []
    for g in est:
        for k, e in est[g].items():
            vistas: Counter = Counter()
            for n in sorted(e["turnos"]):
                f = e["turnos"][n]
                vistas[f["cod"]] += 1
                f["orden"] = vistas[f["cod"]]
            if sorted(e["turnos"]) != list(range(1, n_turnos + 1)):
                p.append(f"G{g} {e['nombre']}: tiene {len(e['turnos'])} turnos de {n_turnos}")
                continue
            if e["turnos"][1]["cod"] != "FAM":
                p.append(f"G{g} {e['nombre']}: el turno 1 no es Familiarización")
            for cod, (prac, ev, desde) in estructura.items():
                filas_m = [e["turnos"][n] for n in e["turnos"] if e["turnos"][n]["cod"] == cod]
                n_ev = sum(1 for f in filas_m if f["eval"])
                n_pr = len(filas_m) - n_ev
                if cod == "FAM":
                    if (n_pr, n_ev) != (1, 0):
                        p.append(f"G{g} {e['nombre']}: Familiarización {n_pr}+{n_ev}")
                elif (n_pr, n_ev) != (prac, ev):
                    p.append(f"G{g} {e['nombre']}: {cod} {n_pr} prácticas + {n_ev} evaluaciones (esperado {prac}+{ev})")
    inf.add("Estructura por estudiante: Fam. 1 · FIS/PCA/CAR/BHS 2P+1E · EJ 1P+1E · PCS 13P+1E", p,
            "todos los estudiantes cumplen")
    if any("turnos de" in x for x in p):          # listas incompletas: no se puede seguir comprobando
        return {}, inf

    # regla de oro (por grupo) y regla propia de PCS
    p = []
    margen: dict[str, dict] = {}
    for g in est:
        for cod in ("FIS", "PCA", "CAR", "BHS", "EJ"):
            ult_pr = max(f["n"] for e in est[g].values() for f in e["turnos"].values() if f["cod"] == cod and not f["eval"])
            prim_ev = min(f["n"] for e in est[g].values() for f in e["turnos"].values() if f["cod"] == cod and f["eval"])
            margen.setdefault(g, {})[cod] = (ult_pr, prim_ev)
            if ult_pr >= prim_ev:
                p.append(f"G{g} {cod}: última práctica en T{ult_pr} y primera evaluación en T{prim_ev}")
    inf.add("Regla de oro: la última práctica de cada módulo es anterior a la primera evaluación (por grupo)", p,
            "FIS, PCA, CAR, BHS y EJ en ambos grupos")
    p = []
    desde_pcs = estructura["PCS"][2] or 11
    for g in est:
        for e in est[g].values():
            for f in e["turnos"].values():
                if f["cod"] == "PCS" and f["eval"] and f["orden"] < desde_pcs:
                    p.append(f"G{g} {e['nombre']}: se evalúa en su turno PCS n.º {f['orden']}")
    inf.add(f"PCS: ningún estudiante se evalúa antes de su turno PCS n.º {desde_pcs}", p, "cumple en los 168")

    # aforo por módulo y turno
    p = []
    pico: dict = {}
    for g in est:
        for n in range(1, n_turnos + 1):
            cuenta = Counter(e["turnos"][n]["cod"] for e in est[g].values())
            for cod, c in cuenta.items():
                tope = aforo[g].get(cod)
                pico[(g, cod)] = max(pico.get((g, cod), 0), c)
                if tope is not None and c > tope:
                    p.append(f"G{g} T{n} {cod}: {c} estudiantes (aforo {tope})")
    inf.add("Aforo por módulo y turno (no supera el aforo de cada grupo)", p,
            "máximos: " + " · ".join(f"G{g} " + "/".join(f"{c} {pico[(g, c)]}" for c in ORDEN_EXCEL[1:] if (g, c) in pico) for g in est))

    # topes por puesto y franja
    topes_pcs, tope_term_pcs = _topes_pcs(instr.get("PCS", {}).get("puestos_texto", ""))
    topes: dict[str, dict[str, dict[str, int]]] = {g: {} for g in est}   # g → cod → puesto → tope
    for g in est:
        t_fis = {m[1]: int(m[2]) for m in re.finditer(r"(FISCA T[12]):\s*(\d+)", instr.get("FIS", {}).get("puestos_texto", ""))}
        topes[g]["FIS"] = {k.upper(): v for k, v in t_fis.items()}
        topes[g]["PCS"] = dict(topes_pcs.get(g, {}))
    m_bhs = re.search(r"(\d+)\s+estudiantes por puesto", instr.get("BHS", {}).get("puestos_texto", ""))
    tope_bhs = int(m_bhs[1]) if m_bhs else None
    m_pca = re.search(r"[≈~]\s*([\d\-]+)", instr.get("PCA", {}).get("puestos_texto", ""))
    tope_pca = max(int(x) for x in m_pca[1].split("-")) if m_pca else None
    p = []
    aviso_p = []
    if not topes_pcs:
        aviso_p.append("No se pudieron leer los topes por puesto de PCS en INSTRUCTORES")
    for g in est:
        for n in range(1, n_turnos + 1):
            for franja in ("am", "pm"):
                cuenta = Counter((e["turnos"][n]["cod"], e["turnos"][n][franja]) for e in est[g].values())
                term = Counter()
                for (cod, pu), c in cuenta.items():
                    if cod == "PCS":
                        term[terminal(cod, pu)] += c
                    tope = None
                    if cod in topes[g] and pu.upper() in topes[g][cod]:
                        tope = topes[g][cod][pu.upper()]
                    elif cod == "BHS":
                        tope = tope_bhs
                    elif cod == "PCA":
                        tope = tope_pca
                    elif cod in ("CAR", "EJ"):
                        tope = aforo[g].get(cod)
                    if tope is not None and c > tope:
                        p.append(f"G{g} T{n} {franja.upper()} {pu}: {c} (tope {tope})")
                for t, c in term.items():
                    tt = tope_term_pcs.get(g)
                    if tt and c > tt:
                        p.append(f"G{g} T{n} {franja.upper()} PCS {t}: {c} (máx. {tt} por terminal)")
    inf.add("Tope por puesto y franja (08–16 / 16–20) y máximo de PCS por terminal", p + aviso_p,
            "dentro de los topes de INSTRUCTORES", "error" if p else "aviso")

    # rotaciones a las 16:00
    p = []
    for g in est:
        for e in est[g].values():
            for n, f in e["turnos"].items():
                c, a, pm = f["cod"], f["am"], f["pm"]
                if c in ("CAR", "EJ", "FAM") and a != pm:
                    p.append(f"G{g} T{n} {e['nombre']}: {c} no rota pero cambia de puesto")
                if c == "FIS" and (terminal(c, a) == terminal(c, pm) or not terminal(c, a)):
                    p.append(f"G{g} T{n} {e['nombre']}: FIS no cambia de terminal ({a}→{pm})")
                if c in ("BHS", "PCS") and terminal(c, a) != terminal(c, pm):
                    p.append(f"G{g} T{n} {e['nombre']}: {c} cambia de terminal ({a}→{pm})")
                if c in ("PCA", "BHS") and a == pm:
                    p.append(f"G{g} T{n} {e['nombre']}: {c} debía rotar y se queda en {a}")
    inf.add("Rotación de las 16:00: PCA y BHS rotan, FIS cambia de terminal, BHS/PCS no cambian de terminal, CAR/EJ no rotan", p,
            "cumple en todos los turnos")

    # sin CCTV
    cctv = [f"{n}!{c.coordinate}" for n, w in hojas.items() for r in w.iter_rows() for c in r
            if isinstance(c.value, str) and re.search(r"\bCCTV\b", c.value) and n != "SUPUESTOS Y ALERTAS"
            and "eliminó" not in c.value and "Sin CCTV" not in c.value and "CCTV no aparece" not in c.value]
    inf.add("No hay puestos CCTV en el programa", cctv, "ningún puesto CCTV")

    # contraste con PANORAMA y con GRUPO n
    p_pan, p_grp = [], []
    for g in est:
        for k, e in est[g].items():
            codigos = pan.get(g, {}).get(k)
            if codigos is None:
                p_pan.append(f"G{g}: {e['nombre']} no está en PANORAMA")
            else:
                for n in range(1, n_turnos + 1):
                    f = e["turnos"][n]
                    if n - 1 >= len(codigos) or codigos[n - 1] != (f["cod"], f["eval"]):
                        p_pan.append(f"G{g} T{n} {e['nombre']}: lista {f['cod']}{'·E' if f['eval'] else ''} vs PANORAMA {codigos[n-1] if n-1 < len(codigos) else '—'}")
            ge = grupos_x[g]["estudiantes"].get(k)
            if ge is None:
                p_grp.append(f"G{g}: {e['nombre']} no está en la hoja GRUPO")
                continue
            if ge["seccion"] != e["seccion"]:
                p_grp.append(f"G{g} {e['nombre']}: sección {e['seccion']} vs {ge['seccion']}")
            for n in range(1, n_turnos + 1):
                f, c = e["turnos"][n], ge["celdas"][n - 1] if n - 1 < len(ge["celdas"]) else None
                if c is None:
                    p_grp.append(f"G{g} T{n} {e['nombre']}: sin celda en GRUPO")
                    continue
                if f["cod"] == "FAM":
                    continue
                if (c["orden"], c["eval"], c["am"].upper(), c["pm"].upper()) != (f["orden"], f["eval"], f["am"].upper(), f["pm"].upper()):
                    p_grp.append(f"G{g} T{n} {e['nombre']}: lista «{f['orden']}. {f['am']}→{f['pm']}{' E' if f['eval'] else ''}» vs GRUPO «{c['orden']}. {c['am']}→{c['pm']}{' E' if c['eval'] else ''}»")
    inf.add("Las listas diarias coinciden con PANORAMA (módulo y evaluación por estudiante y turno)", p_pan,
            "4872 celdas iguales")
    inf.add("Las listas diarias coinciden con GRUPO 1/2 (orden de visita, puestos y evaluación)", p_grp, "4872 celdas iguales")

    # contraste de aforos e instructores RESUMEN ↔ INSTRUCTORES
    p = []
    for cod, i in instr.items():
        if resumen["instructores"].get(cod) not in (None, i["cantidad"]):
            p.append(f"{cod}: instructores RESUMEN {resumen['instructores'][cod]} vs INSTRUCTORES {i['cantidad']}")
        for g, v in i["aforo"].items():
            if resumen["aforo"][g].get(cod) not in (None, v):
                p.append(f"{cod} G{g}: aforo RESUMEN {resumen['aforo'][g].get(cod)} vs INSTRUCTORES {v}")
    inf.add("Aforos e instructores coinciden entre RESUMEN e INSTRUCTORES", p,
            f"{sum(i['cantidad'] for i in instr.values())} instructores por día")

    if informe_bloqueante(inf):
        return {}, inf

    # ── plan v2 ───────────────────────────────────────────────────────────────────────────────
    orden_app = [CODIGO_APP[c] for c in ORDEN_EXCEL]
    modulos = {}
    for cod in ORDEN_EXCEL:
        n_largo, n_corto = NOMBRE[cod]
        fondo, txt = colores[cod]
        prac, ev, desde = estructura[cod]
        modulos[CODIGO_APP[cod]] = {
            "excel": cod, "nombre": n_largo, "corto": n_corto, "color": fondo, "texto": txt,
            "practicas": prac, "evaluaciones": ev, "evaluacion_desde": desde,
            "instructores": instr.get(cod, {}).get("cantidad", 0),
            "distribucion": instr.get(cod, {}).get("distribucion", ""),
            "aforo": {g: aforo[g].get(cod) for g in ("1", "2")}, "topes_puesto": {g: topes.get(g, {}).get(cod, {}) for g in est},
            "tope_puesto_general": {"BHS": tope_bhs, "PCA": tope_pca}.get(cod)}
    grupos = {}
    for g in ("1", "2"):
        lista = sorted(est[g].values(), key=lambda e: e["n_lista"])
        usados = set(ids_previos.values())
        sig = 1
        estudiantes = []
        for e in lista:
            id_ = ids_previos.get(clave_nombre(e["nombre"]))
            if not id_:
                while f"G{g}-{sig:03d}" in usados:
                    sig += 1
                id_ = f"G{g}-{sig:03d}"
                usados.add(id_)
            turnos = []
            for n in range(1, n_turnos + 1):
                f = e["turnos"][n]
                cod = f["cod"]
                am, pm = f["am"], f["pm"]
                if cod == "FAM":
                    am = pm = "Familiarización en la Unidad Aeroportuaria"
                resumen_p = am if am == pm else f"{am} → {pm}"
                fase = "familiarizacion" if cod == "FAM" else "evaluacion" if f["eval"] else "practica"
                turnos.append({"n": n, "modulo": CODIGO_APP[cod], "fase": fase, "orden": f["orden"],
                               "puesto": resumen_p, "puesto_am": am, "puesto_pm": pm,
                               "terminal_am": terminal(cod, am), "terminal_pm": terminal(cod, pm),
                               "etiqueta": ("Familiarización" if cod == "FAM" else f"{f['orden']}. {resumen_p}")
                               + (" · EVALUACIÓN" if f["eval"] else "")})
            estudiantes.append({"id": id_, "nombre": e["nombre"], "seccion": e["seccion"], "n_lista": e["n_lista"],
                                "turnos": turnos})
        grupos[g] = {"nombre": f"Grupo {g} (Secc. {listas[g]['secciones']})", "secciones": listas[g]["secciones"].split("-"),
                     "fechas": [d.isoformat() for d in fechas[g]], "estudiantes": estudiantes}
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()[:12]
    plan = {"version": 2, "turnos_por_estudiante": n_turnos,
            "franjas": {"am": "08:00–16:00", "pm": "16:00–20:00", "corte": "16:00"},
            "orden_modulos": orden_app, "modulos": modulos, "grupos": grupos,
            "origen": {"archivo": ruta.name, "sha256": sha,
                       "generado": datetime.now(ZoneInfo("America/Santiago")).isoformat(timespec="seconds"),
                       "estudiantes": {g: len(grupos[g]["estudiantes"]) for g in grupos},
                       "verificaciones": [{"regla": i["regla"], "ok": i["ok"], "nivel": i["nivel"], "detalle": i["detalle"]}
                                          for i in inf.items]}}
    return plan, inf


def informe_bloqueante(inf: Informe) -> bool:
    return inf.errores > 0


def escribir(plan: dict, destino: str | Path) -> None:
    Path(destino).write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
