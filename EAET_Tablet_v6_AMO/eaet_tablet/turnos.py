"""Calendario y asignaciones del plan (plan.json generado por el motor de turnos)."""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path

CORTE_FRANJA = time(16, 0)          # a las 16:00 los estudiantes rotan de puesto (columna 2 de la lista del Excel)


def _d(s: str) -> date:
    return date.fromisoformat(s)


@dataclass(frozen=True)
class Ubicacion:
    grupo: str
    n: int
    fecha: date


def franja_de(hora: time) -> str:
    """«am» = 08:00–16:00 · «pm» = 16:00–20:00 (hora local de Santiago)."""
    return "pm" if hora >= CORTE_FRANJA else "am"


class Plan:
    def __init__(self, data: dict):
        self.data = data
        self.n_turnos = int(data["turnos_por_estudiante"])
        self.meta: dict[str, dict] = data.get("modulos", {})
        self.orden_modulos: list[str] = list(data.get("orden_modulos") or sorted(self.meta))
        self.origen: dict = data.get("origen", {})
        self.nombres_grupo: dict[str, str] = {g: v.get("nombre", f"Grupo {g}") for g, v in data["grupos"].items()}
        self._fechas: dict[str, list[date]] = {g: [_d(x) for x in v["fechas"]] for g, v in data["grupos"].items()}
        self._est: dict[str, dict] = {}
        for g, v in data["grupos"].items():
            for e in v["estudiantes"]:
                self._est[e["id"]] = {"id": e["id"], "nombre": e["nombre"], "seccion": e.get("seccion", ""),
                                      "grupo": g, "n_lista": e.get("n_lista"), "turnos": {t["n"]: t for t in e["turnos"]}}
        self._por_fecha: dict[date, list[Ubicacion]] = defaultdict(list)
        for g, fechas in self._fechas.items():
            for k, f in enumerate(fechas, start=1):
                self._por_fecha[f].append(Ubicacion(g, k, f))

    @classmethod
    def cargar(cls, ruta: str | Path) -> "Plan":
        return cls(json.loads(Path(ruta).read_text(encoding="utf-8")))

    # ── calendario ────────────────────────────────────────────────────────────
    @property
    def grupos(self) -> list[str]:
        return sorted(self._fechas)

    def fechas(self, grupo: str) -> list[date]:
        return self._fechas[grupo]

    def rango(self) -> tuple[date, date]:
        todas = [f for fs in self._fechas.values() for f in fs]
        return min(todas), max(todas)

    def turnos_de(self, fecha: date) -> list[Ubicacion]:
        return list(self._por_fecha.get(fecha, []))

    def turno_hasta(self, grupo: str, fecha: date) -> int:
        """Último turno del grupo con fecha <= `fecha` (1 si aún no empieza)."""
        return max([k for k, f in enumerate(self._fechas[grupo], start=1) if f <= fecha] or [1])

    def asignacion(self, id_: str, fecha: date) -> dict:
        """Asignación vigente del estudiante en la fecha (o la del último turno ya ocurrido)."""
        e = self._est[id_]
        n = self.turno_hasta(e["grupo"], fecha)
        return self._fila(e, n, e["turnos"][n], None)

    @staticmethod
    def _fila(e: dict, n: int, t: dict, franja: str | None) -> dict:
        pf = t.get(f"puesto_{franja}") if franja in ("am", "pm") else t.get("puesto", "")
        return {"id": e["id"], "nombre": e["nombre"], "seccion": e["seccion"], "grupo": e["grupo"], "n": n,
                "n_lista": e.get("n_lista"), "modulo": t["modulo"], "fase": t["fase"], "orden": t.get("orden"),
                "puesto": t.get("puesto", ""), "puesto_am": t.get("puesto_am", t.get("puesto", "")),
                "puesto_pm": t.get("puesto_pm", t.get("puesto", "")), "puesto_franja": pf or "",
                "terminal_am": t.get("terminal_am", ""), "terminal_pm": t.get("terminal_pm", ""),
                "etiqueta": t.get("etiqueta", "")}

    def fecha_de(self, grupo: str, n: int) -> date:
        return self._fechas[grupo][n - 1]

    def siguiente(self, desde: date) -> dict[str, Ubicacion | None]:
        """Próximo turno (desde `desde`, inclusive) de cada grupo."""
        out: dict[str, Ubicacion | None] = {}
        for g, fechas in self._fechas.items():
            out[g] = next((Ubicacion(g, k, f) for k, f in enumerate(fechas, start=1) if f >= desde), None)
        return out

    def fecha_operativa(self, hoy: date) -> tuple[date, bool]:
        """Fecha a mostrar: hoy si está en el calendario; si no, la más cercana. (fecha, simulada)."""
        lo, hi = self.rango()
        if hoy in self._por_fecha:
            return hoy, False
        if hoy < lo:
            return lo, True
        if hoy > hi:
            return hi, True
        # día sin turno dentro del rango: el siguiente con turno
        sig = min((f for f in self._por_fecha if f >= hoy), default=hi)
        return sig, True

    # ── estudiantes ───────────────────────────────────────────────────────────
    def estudiantes(self, grupo: str | None = None) -> list[dict]:
        out = [e for e in self._est.values() if grupo in (None, e["grupo"])]
        return sorted(out, key=lambda e: e["id"])

    def estudiante(self, id_: str) -> dict:
        return self._est[id_]

    def turno_estudiante(self, id_: str, n: int) -> dict:
        return self._est[id_]["turnos"][n]

    def alumnos_del_turno(self, grupo: str, n: int, franja: str | None = None) -> list[dict]:
        """Estudiantes del grupo con su asignación en el turno n. `franja` = «am» (08–16) o «pm» (16–20):
        deja en `puesto_franja` el puesto de esa franja (sin franja, `puesto_franja` es el recorrido completo)."""
        out = []
        for e in self.estudiantes(grupo):
            t = e["turnos"].get(n)
            if t:
                out.append(self._fila(e, n, t, franja))
        return out

    def puestos_del_turno(self, grupo: str, n: int, franja: str | None = None) -> dict[tuple[str, str], list[dict]]:
        """Agrupa por (módulo, puesto de la franja) — el instructor mira «su» puesto. Orden = el del Excel."""
        out: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for a in self.alumnos_del_turno(grupo, n, franja):
            out[(a["modulo"], a["puesto_franja"])].append(a)
        pos = {m: i for i, m in enumerate(self.orden_modulos)}
        return dict(sorted(out.items(), key=lambda kv: (pos.get(kv[0][0], 99), kv[0][1])))

    # ── módulos, aforos y dotación (vienen del Excel) ─────────────────────────────────────────
    def modulo(self, m: str) -> dict:
        return self.meta.get(m, {})

    def color(self, m: str) -> tuple[str, str]:
        d = self.meta.get(m, {})
        return d.get("color", "#d9d9d9"), d.get("texto", "#000000")

    def aforo(self, grupo: str, m: str) -> int | None:
        return (self.meta.get(m, {}).get("aforo") or {}).get(grupo)

    def tope_puesto(self, grupo: str, m: str, puesto: str) -> int | None:
        d = self.meta.get(m, {})
        t = (d.get("topes_puesto") or {}).get(grupo, {}).get(puesto.upper())
        return t if t is not None else d.get("tope_puesto_general")

    def instructores(self, m: str) -> int:
        return int(self.meta.get(m, {}).get("instructores") or 0)

    def resumen_turno(self, grupo: str, n: int) -> list[dict]:
        """Por módulo activo en el turno: estudiantes, fase, aforo, instructores y puestos de cada franja."""
        alumnos = self.alumnos_del_turno(grupo, n)
        por_mod: dict[str, list[dict]] = defaultdict(list)
        for a in alumnos:
            por_mod[a["modulo"]].append(a)
        out = []
        for m in self.orden_modulos:
            L = por_mod.get(m)
            if not L:
                continue
            cuenta = lambda k: sorted(((p, sum(1 for a in L if a[k] == p)) for p in {a[k] for a in L}), key=lambda x: x[0])  # noqa: E731
            out.append({"modulo": m, "estudiantes": len(L), "aforo": self.aforo(grupo, m),
                        "instructores": self.instructores(m), "evaluan": sum(1 for a in L if a["fase"] == "evaluacion"),
                        "practican": sum(1 for a in L if a["fase"] == "practica"),
                        "puestos_am": cuenta("puesto_am"), "puestos_pm": cuenta("puesto_pm")})
        return out

    def turnos_programados(self, id_: str, hasta: date) -> list[tuple[int, date, dict]]:
        e = self._est[id_]
        fechas = self._fechas[e["grupo"]]
        return [(n, fechas[n - 1], t) for n, t in sorted(e["turnos"].items()) if fechas[n - 1] <= hasta]
