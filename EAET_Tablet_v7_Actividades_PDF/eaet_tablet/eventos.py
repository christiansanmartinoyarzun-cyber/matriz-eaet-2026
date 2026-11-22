"""Almacén de eventos (append-only) sobre SQLite + reducción a estado vigente.

Principios:
  • Cada toque del instructor es un evento inmutable (con id único y marca de tiempo).
  • Eventos con `clave` son «de estado»: vale el último por clave (p. ej. asistencia de un estudiante en una fecha).
  • Eventos sin clave son «de registro»: se acumulan (observaciones, incidentes, felicitaciones).
  • `anulacion` deja sin efecto un evento anterior (deshacer) sin borrar nada.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .config import ahora

COLUMNAS = ["event_id", "ts", "tipo", "clave", "fecha", "grupo", "turno", "estudiante_id", "modulo",
            "instructor", "payload"]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS eventos (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT UNIQUE NOT NULL,
  ts TEXT NOT NULL,
  tipo TEXT NOT NULL,
  clave TEXT,
  fecha TEXT, grupo TEXT, turno INTEGER,
  estudiante_id TEXT, modulo TEXT, instructor TEXT,
  payload TEXT NOT NULL DEFAULT '{}',
  enviado INTEGER NOT NULL DEFAULT 0,
  origen TEXT NOT NULL DEFAULT 'local'
);
CREATE INDEX IF NOT EXISTS ix_ev_clave ON eventos(clave);
CREATE INDEX IF NOT EXISTS ix_ev_est ON eventos(estudiante_id);
CREATE INDEX IF NOT EXISTS ix_ev_fecha ON eventos(fecha);
"""


@dataclass
class Evento:
    tipo: str
    payload: dict = field(default_factory=dict)
    clave: str | None = None
    fecha: str | None = None
    grupo: str | None = None
    turno: int | None = None
    estudiante_id: str | None = None
    modulo: str | None = None
    instructor: str | None = None
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    ts: str = field(default_factory=lambda: ahora().isoformat(timespec="milliseconds"))

    def a_fila(self) -> dict:
        """Fila plana (para Make / Google Sheets): el payload viaja como texto JSON."""
        d = {k: getattr(self, k) for k in COLUMNAS if k != "payload"}
        d["payload_json"] = json.dumps(self.payload, ensure_ascii=False, separators=(",", ":"))
        return {k: ("" if v is None else v) for k, v in d.items()}

    @classmethod
    def de_fila(cls, f: dict) -> "Evento":
        raw = f.get("payload_json", f.get("payload", "{}"))
        try:
            payload = json.loads(raw) if isinstance(raw, str) and raw.strip() else (raw or {})
        except json.JSONDecodeError:
            payload = {}
        turno = f.get("turno")
        try:
            turno = int(turno) if str(turno).strip() not in ("", "None", "nan") else None
        except ValueError:
            turno = None
        nz = lambda v: None if v is None or str(v).strip() in ("", "None", "nan") else str(v)
        return cls(tipo=str(f["tipo"]), payload=payload, clave=nz(f.get("clave")), fecha=nz(f.get("fecha")),
                   grupo=nz(f.get("grupo")), turno=turno, estudiante_id=nz(f.get("estudiante_id")),
                   modulo=nz(f.get("modulo")), instructor=nz(f.get("instructor")),
                   event_id=str(f["event_id"]), ts=str(f["ts"]))


class EventStore:
    def __init__(self, ruta: str | Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self._con() as c:
            c.executescript(ESQUEMA)

    @contextmanager
    def _con(self):
        c = sqlite3.connect(self.ruta, timeout=15)
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            yield c
            c.commit()
        finally:
            c.close()

    # ── escritura ────────────────────────────────────────────────────────────
    def agregar(self, ev: Evento, enviado: bool = False, origen: str = "local") -> bool:
        return self.agregar_muchos([ev], enviado=enviado, origen=origen) == 1

    def agregar_muchos(self, evs: list[Evento], enviado: bool = False, origen: str = "local") -> int:
        n = 0
        with self._con() as c:
            for e in evs:
                cur = c.execute(
                    "INSERT OR IGNORE INTO eventos(event_id,ts,tipo,clave,fecha,grupo,turno,estudiante_id,modulo,"
                    "instructor,payload,enviado,origen) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (e.event_id, e.ts, e.tipo, e.clave, e.fecha, e.grupo, e.turno, e.estudiante_id, e.modulo,
                     e.instructor, json.dumps(e.payload, ensure_ascii=False), int(enviado), origen),
                )
                n += cur.rowcount
        return n

    def marcar_enviados(self, ids: list[str]) -> None:
        if not ids:
            return
        with self._con() as c:
            for i in range(0, len(ids), 500):
                lote = ids[i:i + 500]
                c.execute(f"UPDATE eventos SET enviado=1 WHERE event_id IN ({','.join('?' * len(lote))})", lote)

    def marcar_todos_sin_enviar(self) -> int:
        """Recuperación: vuelve a dejar TODO como pendiente (para reenviar el historial completo)."""
        with self._con() as c:
            return c.execute("UPDATE eventos SET enviado=0 WHERE enviado=1").rowcount

    # ── lectura ──────────────────────────────────────────────────────────────
    def version(self) -> int:
        with self._con() as c:
            return c.execute("SELECT COALESCE(MAX(seq),0) FROM eventos").fetchone()[0]

    def contar(self) -> dict:
        with self._con() as c:
            tot, pend = c.execute("SELECT COUNT(*), COALESCE(SUM(1-enviado),0) FROM eventos").fetchone()
        return {"total": tot, "sin_enviar": int(pend)}

    def dataframe(self) -> pd.DataFrame:
        with self._con() as c:
            df = pd.read_sql_query("SELECT * FROM eventos ORDER BY seq", c)
        if df.empty:
            df = pd.DataFrame(columns=["seq", *COLUMNAS, "enviado", "origen"])
        df["p"] = df["payload"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
        return df

    def sin_enviar(self) -> pd.DataFrame:
        df = self.dataframe()
        return df[df["enviado"] == 0].copy()

    def por_tipo(self, tipo: str) -> pd.DataFrame:
        """Solo los eventos de un tipo (consulta barata: la usa el ingreso de instructores)."""
        with self._con() as c:
            df = pd.read_sql_query("SELECT * FROM eventos WHERE tipo=? ORDER BY seq", c, params=(tipo,))
        if df.empty:
            df = pd.DataFrame(columns=["seq", *COLUMNAS, "enviado", "origen"])
        df["p"] = df["payload"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
        return df

    def borrar_datos_operativos(self, instructor: str = "", conservar: tuple[str, ...] = ("usuario",)) -> int:
        """Pasa de «prueba» a «real»: borra todo salvo los tipos indicados (por defecto, las cuentas) y deja un evento
        «reinicio». Ese evento cambia la versión del estado y, al restaurar desde Sheets, hace que se ignoren los
        eventos anteriores a él. Devuelve cuántos eventos borró."""
        marcas = ",".join("?" * len(conservar))
        with self._con() as c:
            n = c.execute(f"DELETE FROM eventos WHERE tipo NOT IN ({marcas})", conservar).rowcount
        self.agregar(Evento("reinicio", {"borrados": n}, instructor=instructor))
        return n


def vigentes(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica anulaciones y deja el último evento por clave."""
    if df.empty:
        return df
    anul = {p.get("anula") for p in df.loc[df["tipo"] == "anulacion", "p"]}
    d = df[(df["tipo"] != "anulacion") & (~df["event_id"].isin(anul))]
    tiene = d["clave"].notna() & (d["clave"] != "")
    ult = d[tiene].sort_values(["ts", "seq"]).drop_duplicates("clave", keep="last")
    return pd.concat([ult, d[~tiene]]).sort_values(["ts", "seq"]).reset_index(drop=True)


class Estado:
    """Vista de lectura sobre los eventos vigentes (la usan puntajes, hoja de vida e informes)."""

    def __init__(self, df: pd.DataFrame):
        self.df = vigentes(df)
        d = self.df
        self._asist: dict[tuple[str, str], dict] = {}
        self._marcas: dict[str, dict[str, object]] = {}
        self._evcom: dict[str, dict] = {}
        self._cond: dict[str, list[dict]] = {}
        self._sinnov: set[tuple[str, str]] = set()
        self._reg: dict[str, list[dict]] = {"observacion": [], "incidente": [], "felicitacion": []}
        self._finales: list[dict] = []
        self._notas: dict[tuple[str, str], float] = {}
        self._cierres: dict[tuple[str, str], dict] = {}
        # Manual EAET: AMO (R/S/O/NP), tres focos, retroalimentación 1·1·1, reflexión, recomendación de la ficha y bitácora
        self._amo: dict[tuple[str, str], dict[str, dict[int, dict]]] = {}
        self._focos: dict[tuple[str, str, int], list[str]] = {}
        self._retro: dict[tuple[str, str, int], dict] = {}
        self._reflex: dict[tuple[str, str, int], dict] = {}
        self._fichareco: dict[tuple[str, str], dict] = {}
        self._bitacoras: dict[tuple[str, str, str], dict] = {}
        for r in d.itertuples(index=False):
            p, t = r.p, r.tipo
            base = {"event_id": r.event_id, "ts": r.ts, "fecha": r.fecha, "grupo": r.grupo, "turno": r.turno,
                    "estudiante_id": r.estudiante_id, "modulo": r.modulo, "instructor": r.instructor}
            if t == "asistencia":
                self._asist[(r.estudiante_id, r.fecha)] = {**base, **p}
            elif t == "marca":
                self._marcas.setdefault(p["eval_id"], {})[p["indicador"]] = p.get("nivel")
            elif t == "eval_comentarios":
                self._evcom[p["eval_id"]] = {**base, **p}
            elif t == "evaluacion_final":
                self._finales.append({**base, **p})
            elif t == "conductual":
                self._cond.setdefault(r.estudiante_id, []).append({**base, **p})
            elif t == "sin_novedad":
                self._sinnov.add((r.estudiante_id, r.fecha))
            elif t in self._reg:
                self._reg[t].append({**base, **p})
            elif t == "nota_manual":
                self._notas[(r.estudiante_id, p["componente"])] = float(p["valor"])
            elif t == "cierre_turno":
                self._cierres[(r.grupo, r.fecha)] = {**base, **p}
            elif t in ("amo", "focos", "retro", "reflexion"):
                n = int(r.turno) if r.turno == r.turno and r.turno is not None else 0
                if t == "amo":
                    if p.get("estado"):         # estado vacío = la marca se limpió
                        self._amo.setdefault((r.estudiante_id, r.modulo), {}).setdefault(p["amo"], {})[n] = {**base, **p}
                elif t == "focos":
                    self._focos[(r.estudiante_id, r.modulo, n)] = list(p.get("indicadores", []))
                elif t == "retro":
                    self._retro[(r.estudiante_id, r.modulo, n)] = {**base, **p}
                else:
                    self._reflex[(r.estudiante_id, r.modulo, n)] = {**base, **p}
            elif t == "ficha_reco":
                self._fichareco[(r.estudiante_id, r.modulo)] = {**base, **p}
            elif t == "bitacora":
                self._bitacoras[(r.fecha, r.grupo, r.instructor or "")] = {**base, **p}

    # asistencia
    def asistencia(self, est: str, fecha: str) -> str | None:
        a = self._asist.get((est, fecha))
        return (a or {}).get("estado") or None

    def asistencias_de(self, est: str) -> dict[str, str]:
        return self.asistencias_todas().get(est, {})

    def asistencias_todas(self) -> dict[str, dict[str, str]]:
        """{estudiante: {fecha: estado}} — se arma una sola vez por instancia (la usa la regla de oro)."""
        if not hasattr(self, "_asist_idx"):
            idx: dict[str, dict[str, str]] = {}
            for (e, f), a in self._asist.items():
                if a.get("estado"):
                    idx.setdefault(e, {})[f] = a["estado"]
            self._asist_idx = idx
        return self._asist_idx

    # evaluación
    def marcas(self, eval_id: str) -> dict:
        return dict(self._marcas.get(eval_id, {}))

    def comentarios(self, eval_id: str) -> dict:
        return self._evcom.get(eval_id, {"chips": [], "texto": ""})

    def eval_ids_de(self, est: str, modulo: str) -> list[str]:
        pref = f"{est}|{modulo}|"
        return sorted(i for i in self._marcas if i.startswith(pref))

    def finales(self, est: str | None = None, modulo: str | None = None) -> list[dict]:
        out = [f for f in self._finales if (est is None or f["estudiante_id"] == est)
               and (modulo is None or f["modulo"] == modulo)]
        return sorted(out, key=lambda f: f["ts"])

    # conducta y registros
    def conductual(self, est: str) -> list[dict]:
        return self._cond.get(est, [])

    def sin_novedad(self, est: str, fecha: str) -> bool:
        return (est, fecha) in self._sinnov

    def dias_sin_novedad(self, est: str) -> list[str]:
        return sorted(f for e, f in self._sinnov if e == est)

    def registros(self, tipo: str, est: str | None = None) -> list[dict]:
        return [r for r in self._reg[tipo] if est is None or r["estudiante_id"] == est]

    def nota_manual(self, est: str, componente: str) -> float | None:
        return self._notas.get((est, componente))

    def cierre(self, grupo: str, fecha: str) -> dict | None:
        return self._cierres.get((grupo, fecha))

    # AMO, RPD y ficha de avance (Manual del Entrenamiento en Terreno)
    def amo_registros(self, est: str, modulo: str) -> dict[str, dict[int, dict]]:
        """{amo_id: {turno: registro}} de un estudiante en un módulo (solo las marcas vigentes)."""
        return self._amo.get((est, modulo), {})

    def amo_turno(self, est: str, modulo: str, n: int) -> dict[str, str]:
        """{amo_id: R|S|O|NP} registrado en el turno n."""
        return {aid: regs[n]["estado"] for aid, regs in self._amo.get((est, modulo), {}).items() if n in regs}

    def focos(self, est: str, modulo: str, n: int) -> list[str]:
        return list(self._focos.get((est, modulo, n), []))

    def retro(self, est: str, modulo: str, n: int) -> dict | None:
        return self._retro.get((est, modulo, n))

    def reflexion(self, est: str, modulo: str, n: int) -> dict | None:
        return self._reflex.get((est, modulo, n))

    def ficha_reco(self, est: str, modulo: str) -> dict | None:
        return self._fichareco.get((est, modulo))

    def turnos_con_rpd(self, est: str, modulo: str) -> list[int]:
        """Turnos (n) en que el estudiante tiene algún registro de práctica diaria en el módulo: AMO, focos, retroalimentación o reflexión."""
        ns = {n for regs in self._amo.get((est, modulo), {}).values() for n in regs}
        ns |= {n for (e, m, n) in self._focos if e == est and m == modulo}
        ns |= {n for (e, m, n) in self._retro if e == est and m == modulo}
        ns |= {n for (e, m, n) in self._reflex if e == est and m == modulo}
        return sorted(n for n in ns if n)

    def bitacora(self, fecha: str, grupo: str, instructor: str) -> dict | None:
        return self._bitacoras.get((fecha, grupo, instructor))

    def bitacoras_de(self, fecha: str, grupo: str) -> list[dict]:
        return [b for (f, g, _i), b in self._bitacoras.items() if f == fecha and g == grupo]
