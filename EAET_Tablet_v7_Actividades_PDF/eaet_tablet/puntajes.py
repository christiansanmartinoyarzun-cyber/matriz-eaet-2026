"""Cálculo de puntajes y notas (técnico, conductual y nota final del EAET)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .eventos import Estado
from .instrumentos import Instrumentos

NA = "NA"


def _redondear(x: float, dec: int) -> float:
    q = Decimal(1).scaleb(-dec)
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))


def nota_desde_porcentaje(pct: float, *, exigencia: float, minima: float = 1.0, maxima: float = 7.0,
                          aprobacion: float = 4.0, decimales: int = 1) -> float:
    """Escala 1–7 con exigencia: `exigencia` % del puntaje = nota de aprobación."""
    pct = max(0.0, min(1.0, pct))
    if pct >= exigencia:
        n = aprobacion + (maxima - aprobacion) * (pct - exigencia) / (1 - exigencia)
    else:
        n = minima + (aprobacion - minima) * pct / exigencia
    return _redondear(n, decimales)


@dataclass
class Resultado:
    modulo: str
    puntos: float
    maximo: float
    pct: float | None
    nota: float | None
    nota_sin_tope: float | None
    aprobado: bool | None
    completo: bool
    faltan: list[str] = field(default_factory=list)
    criticos_en_cero: list[str] = field(default_factory=list)
    criticos_alerta: list[str] = field(default_factory=list)
    situacionales_pendientes: list[str] = field(default_factory=list)
    por_competencia: list[dict] = field(default_factory=list)
    n_aplicables: int = 0
    n_marcados: int = 0

    def a_dict(self) -> dict:
        return self.__dict__.copy()


def calcular_evaluacion(ins: Instrumentos, modulo_id: str, marcas: dict, rama: str | None = None) -> Resultado:
    mod = ins.modulos[modulo_id]
    esc = ins.escalas
    crit = esc["critico"]
    inds = mod.indicadores(rama if rama and rama != "ambas" else None)
    puntos = maximo = 0.0
    faltan, c0, c1, pend = [], [], [], []
    por_comp: dict[str, list[float]] = {c.id: [0.0, 0.0] for c in mod.competencias}
    marcados = 0
    for i in inds:
        v = marcas.get(i.id)
        if v == NA and i.situacional:
            pend.append(i.id)
            marcados += 1
            continue
        if v is None or v == NA:
            faltan.append(i.id)
            continue
        v = int(v)
        marcados += 1
        peso = crit["peso"] if i.critico else 1
        puntos += v * peso
        maximo += 3 * peso
        por_comp[i.competencia_id][0] += v * peso
        por_comp[i.competencia_id][1] += 3 * peso
        if i.critico and v == crit["nivel_reprobatorio"]:
            c0.append(i.id)
        elif i.critico and v == crit["nivel_alerta"]:
            c1.append(i.id)
    pct = (puntos / maximo) if maximo else None
    n = esc["nota"]
    nota = sin_tope = None
    if pct is not None:
        sin_tope = nota_desde_porcentaje(pct, exigencia=n["exigencia"], minima=n["minima"], maxima=n["maxima"],
                                         aprobacion=n["aprobacion"], decimales=n["decimales"])
        nota = min(sin_tope, crit["tope_nota"]) if c0 else sin_tope
    completo = not faltan and maximo > 0
    aprobado = None if (nota is None or not completo) else (nota >= n["aprobacion"] and not c0)
    pc = [{"id": c.id, "nombre": c.nombre,
           "pct": (por_comp[c.id][0] / por_comp[c.id][1]) if por_comp[c.id][1] else None}
          for c in mod.competencias]
    return Resultado(modulo=modulo_id, puntos=puntos, maximo=maximo, pct=pct, nota=nota, nota_sin_tope=sin_tope,
                     aprobado=aprobado, completo=completo, faltan=faltan, criticos_en_cero=c0, criticos_alerta=c1,
                     situacionales_pendientes=pend, por_competencia=pc, n_aplicables=len(inds), n_marcados=marcados)


# ── Asistencia y conductual ──────────────────────────────────────────────────────────────
def banda_asistencia(ins: Instrumentos, pct: float | None, ningun_dia: bool = False) -> int | None:
    if pct is None:
        return None
    if ningun_dia:
        return 0
    for b in ins.conductual["asistencia"]["bandas"]:
        if pct >= b["pct_min"] and b["pct_min"] > 0:
            return b["puntaje"]
    return 0


def banda_atrasos(ins: Instrumentos, n: int) -> int:
    for b in ins.conductual["atrasos"]["bandas"]:
        if n <= b["max"]:
            return b["puntaje"]
    return 0


def resumen_asistencia(ins: Instrumentos, est: Estado, est_id: str) -> dict:
    estados = ins.conductual["asistencia_estados"]
    cfg = {e["clave"]: e for e in estados}
    jus_cuenta = ins.conductual["asistencia"]["justificada_cuenta_como_asistencia"]
    reg = est.asistencias_de(est_id)
    cuenta = {k: 0 for k in cfg}
    for v in reg.values():
        if v in cuenta:
            cuenta[v] += 1
    marcados = sum(cuenta.values())
    asistidos = sum(c for k, c in cuenta.items() if cfg[k].get("cuenta_asistencia")) + (
        cuenta.get("justificado", 0) if jus_cuenta else 0)
    pct = (100.0 * asistidos / marcados) if marcados else None
    atrasos = cuenta.get("atraso", 0)
    return {"marcados": marcados, "asistidos": asistidos, "pct": pct, "atrasos": atrasos,
            "ausencias": cuenta.get("ausente", 0), "justificadas": cuenta.get("justificado", 0),
            "retiros": cuenta.get("retirado", 0),
            "puntaje_asistencia": banda_asistencia(ins, pct, ningun_dia=(marcados > 0 and asistidos == 0)),
            "puntaje_atrasos": banda_atrasos(ins, atrasos) if marcados else None}


def _equivalencia(ins: Instrumentos, s: float, n_nl: int) -> tuple[int, str]:
    for e in ins.conductual["equivalencia_anexo_b"]:
        if s >= e["s_min"] and n_nl <= e["max_nl"]:
            return e["puntaje"], e["criterio"]
    return 0, "Nunca"


def resumen_conductual(ins: Instrumentos, est: Estado, est_id: str) -> dict:
    """Acumula las observaciones por turno y las convierte a la escala del Anexo B (3·2·1·0)."""
    cfg = ins.conductual
    niv = {n["clave"]: n["valor"] for n in cfg["niveles"]}
    w_imp = float(cfg["peso_implicito"])
    obs = est.conductual(est_id)
    dias_ok = est.dias_sin_novedad(est_id)
    por_conducta = {}
    total_pts = 0
    con_datos = 0
    for c in ins.conductas:
        mias = [o for o in obs if o.get("conducta_id") == c.id]
        dias_expl = {o["fecha"] for o in mias}
        suma = sum(niv[o["nivel"]] for o in mias)
        peso = float(len(mias))
        imp = [d for d in dias_ok if d not in dias_expl]
        suma += 2 * w_imp * len(imp)
        peso += w_imp * len(imp)
        n_nl = sum(1 for o in mias if o["nivel"] == "NL")
        n_ed = sum(1 for o in mias if o["nivel"] == "ED")
        if peso > 0:
            s = suma / (2 * peso)
            pt, crit = _equivalencia(ins, s, n_nl)
            con_datos += 1
            total_pts += pt
        else:
            s, pt, crit = None, None, "Sin datos"
        por_conducta[c.id] = {"s": s, "puntaje": pt, "criterio": crit, "n_expl": len(mias),
                              "n_implicitas": len(imp), "n_ed": n_ed, "n_nl": n_nl}
    asis = resumen_asistencia(ins, est, est_id)
    comp_pts = total_pts
    comp_max = 3 * con_datos
    for k in ("puntaje_asistencia", "puntaje_atrasos"):
        if asis[k] is not None:
            comp_pts += asis[k]
            comp_max += 3
    pct = (comp_pts / comp_max) if comp_max else None
    nota = None
    if pct is not None:
        nt = cfg["nota"]
        e = ins.escalas["nota"]
        nota = nota_desde_porcentaje(pct, exigencia=nt["exigencia"], minima=e["minima"], maxima=e["maxima"],
                                     aprobacion=e["aprobacion"], decimales=nt["decimales"])
    total_comp = len(ins.conductas) + 2
    por_dim = []
    for d in ins.dimensiones:
        ss = [por_conducta[c.id]["s"] for c in d.conductas if por_conducta[c.id]["s"] is not None]
        por_dim.append({"id": d.id, "nombre": d.nombre, "s": (sum(ss) / len(ss)) if ss else None})
    return {"por_conducta": por_conducta, "por_dimension": por_dim, "asistencia": asis, "pct": pct, "nota": nota,
            "puntos": comp_pts, "maximo": comp_max, "provisoria": (comp_max < 3 * total_comp),
            "componentes_con_datos": con_datos + sum(asis[k] is not None for k in
                                                     ("puntaje_asistencia", "puntaje_atrasos"))}


def notas_por_modulo(ins: Instrumentos, est: Estado, est_id: str) -> dict[str, dict]:
    """Nota vigente por módulo según la política de reintento (última o mejor)."""
    pol = ins.escalas.get("reintento", "ultima")
    out: dict[str, dict] = {}
    for m in ins.modulos:
        fs = [f for f in est.finales(est_id, m) if f.get("nota") is not None]
        if not fs:
            continue
        f = max(fs, key=lambda x: x["nota"]) if pol == "mejor" else fs[-1]
        out[m] = {"nota": f["nota"], "intento": len(fs), "aprobado": f.get("aprobado"),
                  "criticos_en_cero": f.get("criticos_en_cero", []), "fecha": f["fecha"], "pct": f.get("pct")}
    return out


def nota_final(ins: Instrumentos, notas: dict[str, float | None]) -> dict:
    """Promedio ponderado con los componentes disponibles + lista de pendientes."""
    pesos = ins.escalas["pesos_nota_final"]
    disp = {k: v for k, v in notas.items() if v is not None and k in pesos}
    w = sum(pesos[k] for k in disp)
    nota = _redondear(sum(pesos[k] * v for k, v in disp.items()) / w, 1) if w else None
    return {"nota": nota, "peso_cubierto": w, "completa": len(disp) == len(pesos),
            "pendientes": [k for k in pesos if k not in disp]}
