"""Carga y validación de los instrumentos (YAML) → objetos inmutables."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .config import DIR_INSTRUMENTOS

TIPOS = ("procedimiento", "conocimiento", "analisis_imagen", "registro", "comunicacion", "decision")


@dataclass(frozen=True)
class Indicador:
    id: str
    texto: str
    tipo: str
    competencia_id: str
    critico: bool = False
    situacional: bool = False
    nuevo: bool = False
    origen: tuple[str, ...] = ()
    observa: str = ""
    ramas: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Competencia:
    id: str
    nombre: str
    resultado: str
    indicadores: tuple[Indicador, ...]
    mejorar: tuple[str, ...] = ()
    destacar: tuple[str, ...] = ()


@dataclass(frozen=True)
class Modulo:
    id: str
    nombre: str
    eval_manual: int
    estado: str
    pauta_origen: str
    contexto: str
    competencias: tuple[Competencia, ...]
    ramas: tuple[str, ...] = ()
    migrados: tuple[dict, ...] = ()
    notas_diseno: tuple[str, ...] = ()

    def indicadores(self, rama: str | None = None) -> list[Indicador]:
        """Indicadores aplicables (si el módulo tiene ramas, filtra por la rama simulada)."""
        out = []
        for c in self.competencias:
            for i in c.indicadores:
                if rama and i.ramas and rama not in i.ramas:
                    continue
                out.append(i)
        return out

    @property
    def borrador(self) -> bool:
        return self.estado != "vigente"


@dataclass(frozen=True)
class Conducta:
    id: str
    texto: str
    detalle: str
    anexo_b: int
    anclas: dict
    comentarios: dict
    dimension_id: str


@dataclass(frozen=True)
class Dimension:
    id: str
    nombre: str
    icono: str
    conductas: tuple[Conducta, ...]


@dataclass
class Instrumentos:
    escalas: dict
    conductual: dict
    modulos: dict[str, Modulo]
    dimensiones: tuple[Dimension, ...]
    _ind: dict[str, Indicador] = field(default_factory=dict, repr=False)
    _con: dict[str, Conducta] = field(default_factory=dict, repr=False)

    def indicador(self, id_: str) -> Indicador:
        return self._ind[id_]

    def conducta(self, id_: str) -> Conducta:
        return self._con[id_]

    @property
    def conductas(self) -> list[Conducta]:
        return [c for d in self.dimensiones for c in d.conductas]

    def nombre_modulo(self, id_: str, corto: bool = False) -> str:
        m = self.escalas.get("modulos", {}).get(id_, {})
        if corto and m.get("corto"):
            return m["corto"]
        return m.get("nombre", id_)

    def competencia_de(self, ind_id: str) -> Competencia:
        mod = next(m for m in self.modulos.values() if any(i.id == ind_id for i in m.indicadores()))
        return next(c for c in mod.competencias if any(i.id == ind_id for i in c.indicadores))

    @property
    def niveles(self) -> list[dict]:
        return self.escalas["niveles"]

    def nivel(self, valor: int) -> dict:
        return next(n for n in self.niveles if n["valor"] == valor)


def _modulo(d: dict) -> Modulo:
    comps = []
    for c in d["competencias"]:
        inds = tuple(
            Indicador(
                id=i["id"], texto=i["texto"], tipo=i["tipo"], competencia_id=c["id"],
                critico=bool(i.get("critico", False)), situacional=bool(i.get("situacional", False)),
                nuevo=bool(i.get("nuevo", False)), origen=tuple(i.get("origen") or ()),
                observa=i.get("observa", ""), ramas=tuple(i["ramas"]) if i.get("ramas") else None,
            )
            for i in c["indicadores"]
        )
        com = c.get("comentarios", {})
        comps.append(Competencia(c["id"], c["nombre"], c.get("resultado", ""), inds,
                                 tuple(com.get("mejorar", ())), tuple(com.get("destacar", ()))))
    return Modulo(
        id=d["id"], nombre=d["nombre"], eval_manual=int(d["eval_manual"]), estado=d.get("estado", "vigente"),
        pauta_origen=d.get("pauta_origen", ""), contexto=d.get("contexto", ""), competencias=tuple(comps),
        ramas=tuple(d.get("ramas", ())), migrados=tuple(d.get("migrados_a_conductual", ())),
        notas_diseno=tuple(d.get("notas_diseno", ())),
    )


def _dimension(d: dict) -> Dimension:
    return Dimension(
        id=d["id"], nombre=d["nombre"], icono=d.get("icono", ""),
        conductas=tuple(
            Conducta(id=c["id"], texto=c["texto"], detalle=c.get("detalle", ""), anexo_b=int(c["anexo_b"]),
                     anclas=c["anclas"], comentarios=c.get("comentarios", {}), dimension_id=d["id"])
            for c in d["conductas"]
        ),
    )


def validar(ins: Instrumentos) -> list[str]:
    """Devuelve la lista de problemas (vacía si el instrumento es consistente)."""
    prob: list[str] = []
    tipos = set(ins.escalas["anclas"])
    for t in TIPOS:
        if t not in tipos:
            prob.append(f"escalas.anclas sin tipo «{t}»")
        else:
            for n in (0, 1, 2, 3):
                if n not in ins.escalas["anclas"][t]:
                    prob.append(f"anclas.{t} sin nivel {n}")
    vistos: set[str] = set()
    for m in ins.modulos.values():
        if m.id not in ins.escalas["pesos_nota_final"]:
            prob.append(f"{m.id}: sin peso en pesos_nota_final")
        if not m.indicadores():
            prob.append(f"{m.id}: sin indicadores")
        for c in m.competencias:
            if not c.mejorar or not c.destacar:
                prob.append(f"{m.id}.{c.id}: faltan comentarios predefinidos")
            for i in c.indicadores:
                if i.id in vistos:
                    prob.append(f"indicador duplicado {i.id}")
                vistos.add(i.id)
                if i.tipo not in TIPOS:
                    prob.append(f"{i.id}: tipo desconocido «{i.tipo}»")
                if not i.id.startswith(m.id + "."):
                    prob.append(f"{i.id}: el id debe comenzar con {m.id}.")
                if m.estado == "vigente" and not i.origen and not i.nuevo:
                    prob.append(f"{i.id}: sin trazabilidad (origen) a la pauta anterior")
                if i.ramas:
                    for r in i.ramas:
                        if r not in m.ramas:
                            prob.append(f"{i.id}: rama «{r}» no declarada en el módulo")
    total = sum(ins.escalas["pesos_nota_final"].values())
    if total != 100:
        prob.append(f"pesos_nota_final suma {total}, debe sumar 100")
    ab = sorted(c.anexo_b for c in ins.conductas)
    if ab != list(range(1, 15)):
        prob.append(f"conductas: el Anexo B debe cubrir 1..14 sin repetir (hay {ab})")
    cid = {c.id for c in ins.conductas}
    if len(cid) != len(ins.conductas):
        prob.append("conductas con id repetido")
    for inc in ins.conductual.get("incidentes", []):
        if inc.get("conducta") and inc["conducta"] not in cid:
            prob.append(f"incidente {inc['id']}: conducta {inc['conducta']} no existe")
    for c in ins.conductas:
        for k in ("L", "ED", "NL"):
            if k not in c.anclas:
                prob.append(f"{c.id}: falta ancla {k}")
            if not c.comentarios.get(k):
                prob.append(f"{c.id}: faltan comentarios predefinidos {k}")
    return prob


@lru_cache(maxsize=4)
def cargar(directorio: str | None = None) -> Instrumentos:
    base = Path(directorio) if directorio else DIR_INSTRUMENTOS
    leer = lambda p: yaml.safe_load(p.read_text(encoding="utf-8"))
    escalas = leer(base / "escalas.yaml")
    conductual = leer(base / "conductual.yaml")
    modulos = {}
    for p in sorted((base / "modulos").glob("*.yaml")):
        m = _modulo(leer(p))
        modulos[m.id] = m
    dims = tuple(_dimension(d) for d in conductual["dimensiones"])
    ins = Instrumentos(escalas=escalas, conductual=conductual, modulos=modulos, dimensiones=dims)
    ins._ind = {i.id: i for m in modulos.values() for i in m.indicadores()}
    ins._con = {c.id: c for c in ins.conductas}
    prob = validar(ins)
    if prob:
        raise ValueError("Instrumentos inconsistentes:\n - " + "\n - ".join(prob))
    return ins
