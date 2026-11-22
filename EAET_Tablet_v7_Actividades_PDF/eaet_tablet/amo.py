"""Actividades Mínimas Obligatorias (AMO) y Registro de Práctica Diaria (RPD).

Implementa en la tablet lo que fija el *Manual del Entrenamiento en Terreno AVSEC 2027*:

* Cada módulo tiene una lista de AMO (`instrumentos/amo.yaml`). Todo estudiante debe haberlas realizado (R), simulado (S)
  u observado (O) antes de evaluarse. R y S cuentan como cubiertas; O cuenta solo en P1 y no reemplaza a R o S en las
  críticas; NP deja una brecha que pasa al siguiente turno.
* Un turno de práctica se da por **cumplido** si al menos el 80 % de las AMO foco del turno están en R o S (en P1 se admite
  O) y todas las AMO críticas del turno están en R o S; si no, queda como «práctica con brecha» (no impide continuar).
* El método de «tres focos»: un indicador crítico y dos de la competencia a reforzar se marcan 3·2·1·0 en cada práctica.
* La Ficha de Avance consolida cobertura, niveles por competencia, tendencia, críticos y brechas, y sugiere una
  recomendación (Listo · Listo con refuerzo · No listo) que el instructor confirma.

Los parámetros (80 %, 100/90 %, etc.) son **propuestas del manual** y se editan en `instrumentos/amo.yaml`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from .config import DIR_INSTRUMENTOS
from .eventos import Estado
from .instrumentos import Instrumentos
from .puntajes import NA
from .turnos import Plan

ESTADOS = ("R", "S", "O", "NP")
PESO_ESTADO = {"R": 3, "S": 2, "O": 1, "NP": 0}
CUENTAN = ("R", "S")
RECOMENDACIONES = {"listo": "Listo para evaluar", "refuerzo": "Listo con refuerzo", "no_listo": "No listo"}
BLOQUES_PCS = ("A", "B", "C", "D")


# ── catálogo ──────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class AMO:
    id: str
    modulo: str
    texto: str
    evidencia: str
    turnos: tuple[str, ...]
    indicadores: tuple[str, ...] = ()
    fuente: str = ""
    critico: bool = False
    situacional: bool = False
    pendiente_pro: bool = False
    escenario: str = ""
    nota_turno: str = ""

    @property
    def etiqueta(self) -> str:
        return f"{self.id}{' ⚠' if self.critico else ''}"


@dataclass(frozen=True)
class ModuloAMO:
    id: str
    clave: str
    amo: tuple[AMO, ...]
    bloques: dict = field(default_factory=dict)
    bloque_final: str = ""
    cuota: dict = field(default_factory=dict)

    def por_id(self, amo_id: str) -> AMO:
        return next(a for a in self.amo if a.id == amo_id)

    @property
    def criticas(self) -> tuple[AMO, ...]:
        return tuple(a for a in self.amo if a.critico)


@dataclass(frozen=True)
class Catalogo:
    reglas: dict
    estados: dict
    focos: dict
    modulos: dict[str, ModuloAMO]
    fuente: str = ""

    def modulo(self, m: str) -> ModuloAMO | None:
        return self.modulos.get(m)

    def amo(self, amo_id: str) -> AMO:
        for m in self.modulos.values():
            for a in m.amo:
                if a.id == amo_id:
                    return a
        raise KeyError(amo_id)


@lru_cache(maxsize=2)
def _cargar(ruta: str, mtime: float) -> Catalogo:
    d = yaml.safe_load(open(ruta, encoding="utf-8"))
    mods = {}
    for m, v in d["modulos"].items():
        amos = tuple(AMO(id=a["id"], modulo=m, texto=a["texto"], evidencia=a.get("evidencia", ""),
                         turnos=tuple(a["turnos"]), indicadores=tuple(a.get("indicadores") or ()),
                         fuente=a.get("fuente", ""), critico=bool(a.get("critico")), situacional=bool(a.get("situacional")),
                         pendiente_pro=bool(a.get("pendiente_pro")), escenario=a.get("escenario", ""),
                         nota_turno=a.get("nota_turno", "")) for a in v["amo"])
        mods[m] = ModuloAMO(id=m, clave=v["clave"], amo=amos, bloques=dict(v.get("bloques") or {}),
                            bloque_final=v.get("bloque_final_todas", ""), cuota=dict(v.get("cuota") or {}))
    return Catalogo(reglas=d["reglas"], estados=d["estados"], focos=d.get("focos", {}), modulos=mods,
                    fuente=d.get("fuente", ""))


def catalogo() -> Catalogo:
    ruta = DIR_INSTRUMENTOS / "amo.yaml"
    return _cargar(str(ruta), ruta.stat().st_mtime)


# ── a qué turno corresponde cada AMO ──────────────────────────────────────────────────────────
def clave_turno(cat: Catalogo, modulo: str, fase: str, orden: int | None) -> str:
    """Código de turno del manual: T1 (familiarización) · P1/P2 · P/E (ejercicios) · bloque A–D de PCS · E (evaluación)."""
    if modulo == "M1":
        return "T1"
    if fase == "evaluacion":
        return "E"
    if modulo == "M7":
        return "P"
    if modulo == "M6":
        o = orden or 1
        for b, (d, h) in cat.modulos["M6"].bloques.items():
            if d <= o <= h:
                return b
        return "D"
    return "P1" if (orden or 1) <= 1 else "P2"


def rotulo_turno(modulo: str, fase: str, orden: int | None, clave: str) -> str:
    """Nombre del tipo de turno para pantallas y PDF: «Práctica 2 (P2)», «Práctica PCS 3 · bloque A», «Evaluación»…"""
    if modulo == "M1":
        return "Familiarización"
    if fase == "evaluacion":
        return "Evaluación"
    if modulo == "M6":
        return f"Práctica PCS {orden or ''} · bloque {clave}"
    if modulo == "M7":
        return "Práctica"
    return f"Práctica {orden or ''} ({clave})"


def _tokens_hasta(cat: Catalogo, modulo: str, clave: str) -> set[str]:
    """Códigos de turno cuyas AMO son «exigibles» en el turno `clave` (las de turnos anteriores que sigan sin cubrirse
    se arrastran)."""
    if clave == "E":
        return {t for a in cat.modulos[modulo].amo for t in a.turnos}
    if modulo == "M6":
        if clave == cat.modulos["M6"].bloque_final:
            return {t for a in cat.modulos["M6"].amo for t in a.turnos} | set(BLOQUES_PCS)
        return set(BLOQUES_PCS[: BLOQUES_PCS.index(clave) + 1])
    if clave == "P2":
        return {"P1", "P2"}
    return {clave}


def es_o_admitida(cat: Catalogo, clave: str) -> bool:
    return clave in cat.reglas.get("o_admitida_en", [])


# ── lectura del estado ────────────────────────────────────────────────────────────────────────
def mejor_estado(regs: dict[int, dict]) -> str | None:
    """Mejor estado registrado de una AMO a lo largo de los turnos del módulo (R > S > O > NP)."""
    vals = [r["estado"] for r in regs.values() if r.get("estado") in PESO_ESTADO]
    return max(vals, key=PESO_ESTADO.get) if vals else None


def estado_por_amo(est: Estado, est_id: str, modulo: str) -> dict[str, str | None]:
    return {aid: mejor_estado(regs) for aid, regs in est.amo_registros(est_id, modulo).items()}


def cobertura(cat: Catalogo, est: Estado, est_id: str, modulo: str) -> dict:
    """Cobertura del estudiante en el módulo: AMO con R o S ÷ AMO del módulo (meta del manual: 100 % críticas, 90 % total)."""
    m = cat.modulo(modulo)
    if not m:
        return {"aplica": False}
    por = estado_por_amo(est, est_id, modulo)
    cub = [a for a in m.amo if por.get(a.id) in CUENTAN]
    crit = m.criticas
    crit_cub = [a for a in crit if por.get(a.id) in CUENTAN]
    brechas = [a for a in m.amo if por.get(a.id) not in CUENTAN]
    meta_c, meta_t = cat.reglas["cobertura_meta_criticas_pct"], cat.reglas["cobertura_meta_total_pct"]
    pct_t = 100 * len(cub) / len(m.amo) if m.amo else 100.0
    pct_c = 100 * len(crit_cub) / len(crit) if crit else 100.0
    cuota = cuota_pcs(cat, est, est_id) if modulo == "M6" else None
    return {"aplica": True, "total": len(m.amo), "cubiertas": len(cub), "pct": pct_t,
            "criticas": len(crit), "criticas_cubiertas": len(crit_cub), "pct_criticas": pct_c,
            "criticas_faltan": [a.id for a in crit if por.get(a.id) not in CUENTAN],
            "brechas": [a.id for a in brechas], "estados": por,
            "registradas": sum(1 for v in por.values() if v),
            "cumple_meta": pct_c >= meta_c and pct_t >= meta_t, "meta_criticas": meta_c, "meta_total": meta_t,
            "cuota": cuota}


def cuota_pcs(cat: Catalogo, est: Estado, est_id: str) -> dict:
    """Cuota mínima de PCS antes de evaluarse (propuesta del manual): toda AMO con al menos un R o S, las críticas con al
    menos dos, y las situacionales con una simulación."""
    m = cat.modulo("M6")
    q = m.cuota
    regs = est.amo_registros(est_id, "M6")

    def n_rs(a: AMO) -> int:
        return sum(1 for r in regs.get(a.id, {}).values() if r.get("estado") in CUENTAN)

    def n_s(a: AMO) -> int:
        return sum(1 for r in regs.get(a.id, {}).values() if r.get("estado") == "S")

    falta_min = [a.id for a in m.amo if n_rs(a) < q.get("amo_min_rs", 1)]
    falta_crit = [a.id for a in m.criticas if n_rs(a) < q.get("criticas_min_rs", 2)]
    falta_sim = [i for i in q.get("situacionales_simuladas", []) if n_s(m.por_id(i)) < 1 and
                 not any(r.get("estado") == "R" for r in regs.get(i, {}).values())]
    return {"falta_min": falta_min, "falta_criticas": falta_crit, "falta_situacionales": falta_sim,
            "cumple": not (falta_min or falta_crit or falta_sim)}


def previstas(cat: Catalogo, est: Estado, est_id: str, modulo: str, clave: str, n: int | None = None) -> list[AMO]:
    """AMO foco del turno `n`: las del turno y las arrastradas de turnos anteriores que aún no tienen R o S.
    Críticas primero, luego las arrastradas, luego el resto (orden del catálogo). Solo se descuentan las cubiertas en
    turnos ANTERIORES a `n` (las del propio turno siguen en la lista para poder marcarlas y medir el cumplimiento)."""
    m = cat.modulo(modulo)
    if not m:
        return []
    ya = {aid for aid, regs in est.amo_registros(est_id, modulo).items()
          if any(r.get("estado") in CUENTAN and (n is None or t < n) for t, r in regs.items())}
    permitidos = _tokens_hasta(cat, modulo, clave)
    out = [a for a in m.amo if a.id not in ya and permitidos & set(a.turnos)]
    arrastre = lambda a: clave not in a.turnos  # noqa: E731
    return sorted(out, key=lambda a: (not a.critico, not arrastre(a), m.amo.index(a)))


def cumplimiento_turno(cat: Catalogo, est: Estado, est_id: str, modulo: str, clave: str, n: int,
                       previstas_: list[AMO] | None = None) -> dict:
    """¿Se cumplió el turno de práctica? (80 % de las AMO foco en R o S —en P1 también O— y todas las críticas en R o S)."""
    prev = previstas_ if previstas_ is not None else previstas(cat, est, est_id, modulo, clave, n)
    hoy = est.amo_turno(est_id, modulo, n)
    o_ok = es_o_admitida(cat, clave)

    def cuenta(a: AMO) -> bool:
        e = hoy.get(a.id)
        return e in CUENTAN or (o_ok and e == "O" and not a.critico)

    cub = [a for a in prev if cuenta(a)]
    marcadas = [a for a in prev if hoy.get(a.id)]
    crit_faltan = [a.id for a in prev if a.critico and hoy.get(a.id) not in CUENTAN]
    pct = 100 * len(cub) / len(prev) if prev else 100.0
    umbral = cat.reglas["cumplimiento_turno_pct"]
    return {"previstas": len(prev), "cubiertas": len(cub), "marcadas": len(marcadas), "pct": pct, "umbral": umbral,
            "criticas_faltan": crit_faltan, "cumplido": bool(prev) and pct >= umbral and not crit_faltan or not prev,
            "con_brecha": bool(prev) and (pct < umbral or bool(crit_faltan)), "sin_marcar": len(prev) - len(marcadas)}


# ── tres focos ────────────────────────────────────────────────────────────────────────────────
def _nivel_previo(est: Estado, est_id: str, modulo: str, n_actual: int) -> dict[str, int]:
    """Último nivel numérico marcado en cada indicador en prácticas ANTERIORES al turno n_actual (para «antes: 2»)."""
    out: dict[str, int] = {}
    por_turno = []
    for eid in est.eval_ids_de(est_id, modulo):
        m = re.search(r"\|T(\d+)\|P\|", eid)
        if not m or int(m.group(1)) >= n_actual:
            continue
        por_turno.append((int(m.group(1)), eid))
    for _n, eid in sorted(por_turno):
        for ind, v in est.marcas(eid).items():
            if isinstance(v, (int, float)) and v != NA:
                out[ind] = int(v)
    return out


def niveles_previos(est: Estado, est_id: str, modulo: str, n_actual: int) -> dict[str, int]:
    return _nivel_previo(est, est_id, modulo, n_actual)


def focos_sugeridos(cat: Catalogo, ins: Instrumentos, est: Estado, est_id: str, modulo: str, n: int) -> list[str]:
    """Sugiere los indicadores foco del turno: primero críticos que aún no están en nivel 3, luego los de menor nivel previo.
    El instructor puede cambiarlos."""
    mod = ins.modulos.get(modulo)
    if not mod:
        return []
    k = int(cat.focos.get("cantidad", 3))
    k_crit = int(cat.focos.get("criticos", 1))
    previo = _nivel_previo(est, est_id, modulo, n)
    inds = [i for i in mod.indicadores() if not i.situacional] or mod.indicadores()
    orden = {i.id: j for j, i in enumerate(mod.indicadores())}
    pri = lambda i: (previo.get(i.id, 1.5), orden[i.id])  # sin dato = entre «En desarrollo» y «Con apoyo»  # noqa: E731
    crit = sorted((i for i in inds if i.critico and previo.get(i.id) != 3), key=pri)[:k_crit]
    elegidos = [i.id for i in crit]
    resto = sorted((i for i in inds if i.id not in elegidos), key=pri)
    elegidos += [i.id for i in resto[: max(0, k - len(elegidos))]]
    return elegidos[:k]


# ── RPD: qué partes están completas ───────────────────────────────────────────────────────────
def _texto_ok(v) -> bool:
    return bool(str(v or "").strip())


def retro_completa(r: dict | None) -> bool:
    if not r:
        return False
    return all(_texto_ok(r.get(k)) for k in ("fortaleza", "mejora", "compromiso"))


def reflexion_completa(r: dict | None) -> bool:
    return bool(r) and all(_texto_ok(r.get(k)) for k in ("bien", "costo", "distinto"))


def estado_rpd(cat: Catalogo, ins: Instrumentos, est: Estado, est_id: str, modulo: str, clave: str, n: int) -> dict:
    """Estado del RPD del estudiante en el turno n: C (AMO), D (focos), E (retroalimentación 1·1·1), F (reflexión)."""
    prev = previstas(cat, est, est_id, modulo, clave, n)
    c = cumplimiento_turno(cat, est, est_id, modulo, clave, n, prev)
    focos = est.focos(est_id, modulo, n) or focos_sugeridos(cat, ins, est, est_id, modulo, n)
    prefijo = f"{est_id}|{modulo}|T{n}|P|"
    marcas = {}
    for eid in est.eval_ids_de(est_id, modulo):
        if eid.startswith(prefijo):
            marcas.update(est.marcas(eid))
    d_marc = sum(1 for i in focos if marcas.get(i) is not None)
    tiene_ind = modulo in ins.modulos
    parte = {
        "C": c["sin_marcar"] == 0,
        "D": (d_marc >= len(focos)) if tiene_ind and focos else True,
        "E": retro_completa(est.retro(est_id, modulo, n)),
        "F": reflexion_completa(est.reflexion(est_id, modulo, n)),
    }
    return {"partes": parte, "completo": all(parte.values()), "cumplimiento": c, "focos": focos, "focos_marcados": d_marc,
            "hay_algo": bool(c["marcadas"] or d_marc or est.retro(est_id, modulo, n) or est.reflexion(est_id, modulo, n))}


# ── Ficha de avance del módulo ────────────────────────────────────────────────────────────────
def _practicas_ordenadas(est: Estado, est_id: str, modulo: str) -> list[tuple[int, str]]:
    out = []
    for eid in est.eval_ids_de(est_id, modulo):
        m = re.search(r"\|T(\d+)\|P\|", eid)
        if m:
            out.append((int(m.group(1)), eid))
    return sorted(out)


def ficha_avance(cat: Catalogo, ins: Instrumentos, est: Estado, est_id: str, modulo: str) -> dict:
    """Consolida cobertura, nivel por competencia (primera y última práctica), tendencia, críticos y brechas."""
    cob = cobertura(cat, est, est_id, modulo)
    mod = ins.modulos.get(modulo)
    pr = _practicas_ordenadas(est, est_id, modulo)
    primera = est.marcas(pr[0][1]) if pr else {}
    ultima = est.marcas(pr[-1][1]) if len(pr) > 1 else {}
    num = lambda v: isinstance(v, (int, float)) and v != NA  # noqa: E731
    comp, tend, crit_alerta = [], [], []
    if mod:
        umbral = cat.reglas["listo_para_evaluar"]["criticos_nivel_max_alerta"]
        ref = ultima or primera
        for c in mod.competencias:
            def prom(ms):
                vs = [ms[i.id] for i in c.indicadores if num(ms.get(i.id))]
                return sum(vs) / len(vs) if vs else None
            comp.append({"id": c.id, "nombre": c.nombre, "p_inicial": prom(primera), "p_ultima": prom(ultima) if ultima else None})
            for i in c.indicadores:
                a, b = primera.get(i.id), ultima.get(i.id)
                if num(a) and num(b):
                    tend.append({"id": i.id, "texto": i.texto, "inicial": a, "ultima": b,
                                 "tendencia": "mejora" if b > a else "retroceso" if b < a else "estable"})
                if i.critico and num(ref.get(i.id)) and ref[i.id] <= umbral:
                    crit_alerta.append({"id": i.id, "texto": i.texto, "nivel": ref[i.id]})
    guardada = est.ficha_reco(est_id, modulo)
    sugerida = sugerir_recomendacion(cat, cob, crit_alerta, bool(pr))
    return {"cobertura": cob, "competencias": comp, "tendencias": tend, "criticos_alerta": crit_alerta,
            "n_practicas": len(pr), "sugerida": sugerida, "guardada": guardada,
            "compromisos": [(n, (est.retro(est_id, modulo, n) or {}).get("compromiso", "")) for n, _ in pr
                            if (est.retro(est_id, modulo, n) or {}).get("compromiso")],
            "cumplimiento_compromisos": _cumplimiento_compromisos(est, est_id, modulo, pr)}


def _cumplimiento_compromisos(est: Estado, est_id: str, modulo: str, pr: list[tuple[int, str]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for n, _eid in pr:
        v = (est.retro(est_id, modulo, n) or {}).get("previo")
        if v:
            out[v] = out.get(v, 0) + 1
    return out


def sugerir_recomendacion(cat: Catalogo, cob: dict, crit_alerta: list, hay_practicas: bool) -> str:
    """Sugerencia (el instructor decide): Listo si cumple las metas y no hay críticos en alerta; No listo si faltan varias
    críticas o hay un crítico en nivel 0; en otro caso, Listo con refuerzo."""
    if not cob.get("aplica") or not hay_practicas:
        return "refuerzo"
    en_cero = any(c["nivel"] == 0 for c in crit_alerta)
    if len(cob["criticas_faltan"]) >= 2 or en_cero:
        return "no_listo"
    if cob["cumple_meta"] and not crit_alerta:
        return "listo"
    return "refuerzo"


# ── resumen de grupo (Bitácora, informe de cierre y tablero) ───────────────────────────────────
def resumen_grupo(cat: Catalogo, ins: Instrumentos, plan: Plan, est: Estado, grupo: str, n: int, fecha_iso: str,
                  presentes: set[str] | None = None, modulos: set[str] | None = None) -> dict:
    """Cobertura de AMO foco, RPD completos y retroalimentaciones del turno para los estudiantes en práctica."""
    prev_t = cub_t = rpd_ok = retro_ok = n_prac = turnos_cumplidos = 0
    detalle = []
    for a in plan.alumnos_del_turno(grupo, n):
        if a["fase"] == "evaluacion" or (presentes is not None and a["id"] not in presentes):
            continue
        if modulos and a["modulo"] not in modulos:
            continue
        clave = clave_turno(cat, a["modulo"], a["fase"], a.get("orden"))
        if a["modulo"] not in cat.modulos:
            continue
        r = estado_rpd(cat, ins, est, a["id"], a["modulo"], clave, n)
        c = r["cumplimiento"]
        n_prac += 1
        prev_t += c["previstas"]
        cub_t += c["cubiertas"]
        rpd_ok += r["completo"]
        retro_ok += r["partes"]["E"]
        turnos_cumplidos += c["cumplido"] and c["marcadas"] > 0
        detalle.append({"id": a["id"], "nombre": a["nombre"], "modulo": a["modulo"], "clave": clave,
                        "puesto": a.get("puesto", ""), "previstas": c["previstas"], "cubiertas": c["cubiertas"],
                        "pct": c["pct"], "cumplido": c["cumplido"], "marcadas": c["marcadas"], "rpd": r["completo"],
                        "retro": r["partes"]["E"], "criticas_faltan": c["criticas_faltan"], "partes": r["partes"]})
    return {"estudiantes": n_prac, "previstas": prev_t, "cubiertas": cub_t,
            "pct": 100 * cub_t / prev_t if prev_t else None, "rpd_completos": rpd_ok, "retro_completas": retro_ok,
            "turnos_cumplidos": turnos_cumplidos, "detalle": detalle}


def plan_turno(cat: Catalogo, ins: Instrumentos, plan: Plan, est: Estado, grupo: str, n: int, franja: str | None = None,
               modulos: set[str] | None = None) -> list[dict]:
    """Actividades que cada estudiante del grupo debe desarrollar en el turno n: AMO foco (las del turno y las arrastradas),
    cuáles son críticas y cómo va su RPD. Las evaluaciones y los módulos sin AMO quedan marcados (`tiene_amo` falso)."""
    out = []
    for a in plan.alumnos_del_turno(grupo, n, franja):
        m = a["modulo"]
        if modulos and m not in modulos:
            continue
        clave = clave_turno(cat, m, a["fase"], a.get("orden"))
        fila = {**a, "clave": clave, "rotulo": rotulo_turno(m, a["fase"], a.get("orden"), clave), "tiene_amo": False,
                "previstas": [], "criticas": [], "arrastradas": [], "marcadas": 0, "completo": False, "hay_algo": False,
                "cumplido": False}
        if a["fase"] != "evaluacion" and m in cat.modulos:
            r = estado_rpd(cat, ins, est, a["id"], m, clave, n)
            prev = previstas(cat, est, a["id"], m, clave, n)
            fila.update(tiene_amo=True, previstas=[x.id for x in prev], criticas=[x.id for x in prev if x.critico],
                        arrastradas=[x.id for x in prev if clave not in x.turnos], marcadas=r["cumplimiento"]["marcadas"],
                        completo=r["completo"], hay_algo=r["hay_algo"],
                        cumplido=bool(r["cumplimiento"]["cumplido"] and r["cumplimiento"]["marcadas"]))
        out.append(fila)
    pos = {m: i for i, m in enumerate(plan.orden_modulos)}
    return sorted(out, key=lambda f: (pos.get(f["modulo"], 99), f["puesto_franja"] if franja else f["puesto"], f["nombre"]))


def tablero(cat: Catalogo, ins: Instrumentos, plan: Plan, est: Estado) -> list[dict]:
    """Tablero de avance (Unidad Académica): por grupo y módulo, cobertura media de AMO (total y críticas) de los estudiantes
    que ya registraron AMO, cuántos cumplen la meta y cuántos tienen críticas sin cubrir."""
    out = []
    for g in plan.grupos:
        for m in cat.modulos:
            ests = plan.estudiantes(g)
            cobs = [cobertura(cat, est, e["id"], m) for e in ests]
            con = [c for c in cobs if c["registradas"]]
            if not con:
                out.append({"grupo": g, "modulo": m, "con_registro": 0, "estudiantes": len(ests), "pct": None,
                            "pct_criticas": None, "cumplen": 0, "con_criticas_faltantes": 0})
                continue
            out.append({"grupo": g, "modulo": m, "con_registro": len(con), "estudiantes": len(ests),
                        "pct": sum(c["pct"] for c in con) / len(con),
                        "pct_criticas": sum(c["pct_criticas"] for c in con) / len(con),
                        "cumplen": sum(1 for c in con if c["cumple_meta"]),
                        "con_criticas_faltantes": sum(1 for c in con if c["criticas_faltan"])})
    return out


def evaluacion_permitida(cat: Catalogo, est: Estado, est_id: str, modulo: str) -> dict:
    """Aviso previo a la evaluación: AMO críticas sin R o S (y, en PCS, cuota incompleta). `bloquea` sigue la regla configurada."""
    cob = cobertura(cat, est, est_id, modulo)
    if not cob.get("aplica") or modulo == "M1":
        return {"hay_aviso": False, "bloquea": False}
    faltan = cob["criticas_faltan"]
    cuota = cob.get("cuota") or {}
    falta_cuota = bool(cuota and not cuota["cumple"] and modulo == "M6")
    return {"hay_aviso": bool(faltan or falta_cuota), "criticas_faltan": faltan, "cuota": cuota if falta_cuota else None,
            "pct": cob["pct"], "bloquea": bool(cat.reglas.get("bloquea_evaluacion")) and bool(faltan or falta_cuota)}
