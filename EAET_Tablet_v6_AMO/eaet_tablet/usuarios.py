"""Cuentas individuales de instructor.

Cada instructor entra con SU nombre y SU clave; todo lo que registra queda a su nombre. Las cuentas viven en el mismo
almacén de eventos que el resto de los datos (evento «usuario», último por clave), así que viajan en el respaldo a
Google Sheets y se restauran solas si la app se reinicia.

Seguridad:
  • La clave nunca se guarda: solo PBKDF2-HMAC-SHA256 con sal propia (200 000 vueltas) y se compara a tiempo constante.
  • La jefatura crea la cuenta y recibe una clave temporal que se muestra UNA vez; el instructor debe cambiarla al
    primer ingreso (mínimo 8 caracteres).
  • Bloqueo temporal creciente tras 5 intentos fallidos (por cuenta).
  • Roles: «instructor» (opera el terreno) y «jefatura» (además administra cuentas, datos y programación).
  • El PIN de los secretos queda como llave maestra de jefatura (recuperación) y como acceso inicial mientras
    no existan cuentas.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
import unicodedata
from dataclasses import asdict, dataclass, field

from .config import ahora
from .eventos import Evento, EventStore

ROLES = {"instructor": "Instructor", "jefatura": "Jefatura"}
ITERACIONES = 200_000
MIN_CLAVE = 8
_ALFA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # sin 0/O/1/I/L: se teclea en tablet
_DEBILES = {"12345678", "123456789", "1234567890", "password", "contraseña", "contrasena", "qwertyui", "abcd1234",
            "11111111", "00000000", "eaet2027", "eaet2026", "dgac1234", "12341234"}
_PATRON_TEMP = re.compile(r"^[A-Z2-9]{4}-?[A-Z2-9]{4}$")


# ── utilidades ──────────────────────────────────────────────────────────────────────────
def limpiar_nombre(nombre: str) -> str:
    return " ".join(str(nombre or "").split())


def id_de(nombre: str) -> str:
    """Identificador estable a partir del nombre: «María Pérez» → «maria.perez»."""
    s = unicodedata.normalize("NFKD", limpiar_nombre(nombre)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", ".", s).strip(".")


def clave_temporal() -> str:
    a = "".join(secrets.choice(_ALFA) for _ in range(8))
    return f"{a[:4]}-{a[4:]}"


def _hash(clave: str, sal: str, vueltas: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), vueltas).hex()


def validar_clave(clave: str, nombre: str = "") -> str | None:
    """None si es aceptable; si no, el motivo en español."""
    if len(clave) < MIN_CLAVE:
        return f"La clave debe tener al menos {MIN_CLAVE} caracteres."
    if clave.strip() != clave or " " in clave:
        return "La clave no puede llevar espacios."
    if clave.lower() in _DEBILES or len(set(clave.lower())) < 4:
        return "Esa clave es demasiado fácil de adivinar."
    if nombre and clave.lower() in (nombre.lower(), id_de(nombre)):
        return "La clave no puede ser tu nombre."
    if not (re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", clave) and re.search(r"\d", clave)):
        return "Incluye letras y números."
    return None


# ── modelo ──────────────────────────────────────────────────────────────────────────────
@dataclass
class Usuario:
    id: str
    nombre: str
    rol: str = "instructor"
    activo: bool = True
    modulo: str = ""            # módulo asignado (opcional): la tablet lo muestra primero
    debe_cambiar: bool = True
    sal: str = ""
    hash: str = ""
    vueltas: int = ITERACIONES
    creado: str = ""
    actualizado: str = ""
    por: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def es_jefatura(self) -> bool:
        return self.rol == "jefatura"

    def payload(self) -> dict:
        d = asdict(self)
        d.pop("extra", None)
        return d

    def publico(self) -> dict:
        """Lo que guarda la sesión (nunca la sal ni el hash)."""
        return {"id": self.id, "nombre": self.nombre, "rol": self.rol, "modulo": self.modulo}


class Cuentas:
    """Lectura/escritura de cuentas sobre el almacén de eventos."""

    def __init__(self, store: EventStore):
        self.store = store

    # lectura
    def todos(self) -> dict[str, Usuario]:
        df = self.store.por_tipo("usuario")
        out: dict[str, Usuario] = {}
        if df.empty:
            return out
        for r in df.sort_values(["ts", "seq"]).itertuples(index=False):
            p = r.p
            if not r.clave or not str(r.clave).startswith("usuario|") or not p.get("hash") or not p.get("id"):
                continue
            campos = {k: p[k] for k in Usuario.__dataclass_fields__ if k in p and k != "extra"}
            out[p["id"]] = Usuario(**campos)
        return out

    def get(self, uid: str) -> Usuario | None:
        return self.todos().get(uid)

    def activos(self) -> list[Usuario]:
        return sorted((u for u in self.todos().values() if u.activo), key=lambda u: u.nombre.lower())

    def hay_cuentas(self) -> bool:
        return bool(self.todos())

    # escritura
    def _guardar(self, u: Usuario, por: str) -> Usuario:
        u.actualizado = ahora().isoformat(timespec="seconds")
        u.por = por
        self.store.agregar(Evento("usuario", u.payload(), clave=f"usuario|{u.id}", instructor=por))
        return u

    def _con_clave(self, u: Usuario, clave: str) -> None:
        u.sal = secrets.token_hex(16)
        u.vueltas = ITERACIONES
        u.hash = _hash(clave, u.sal, u.vueltas)

    def _jefes_activos(self, excepto: str = "") -> int:
        return sum(1 for u in self.todos().values() if u.activo and u.es_jefatura and u.id != excepto)

    def crear(self, nombre: str, rol: str = "instructor", modulo: str = "", por: str = "") -> tuple[Usuario, str]:
        nombre = limpiar_nombre(nombre)
        if len(nombre) < 3:
            raise ValueError("Escriba el nombre completo (mínimo 3 letras).")
        if rol not in ROLES:
            raise ValueError("Rol desconocido.")
        uid = id_de(nombre)
        if not uid:
            raise ValueError("El nombre no es válido.")
        if uid in self.todos():
            raise ValueError(f"«{nombre}» ya tiene cuenta (o se parece demasiado a otra). Use «Reiniciar clave» o actívela.")
        clave = clave_temporal()
        u = Usuario(id=uid, nombre=nombre, rol=rol, modulo=modulo, creado=ahora().isoformat(timespec="seconds"))
        self._con_clave(u, clave)
        self._guardar(u, por)
        return u, clave

    def reiniciar_clave(self, uid: str, por: str = "") -> str:
        u = self._existente(uid)
        clave = clave_temporal()
        self._con_clave(u, clave)
        u.debe_cambiar = True
        self._guardar(u, por)
        return clave

    def cambiar_clave(self, uid: str, nueva: str, por: str = "") -> None:
        u = self._existente(uid)
        motivo = validar_clave(nueva, u.nombre)
        if motivo:
            raise ValueError(motivo)
        if self._coincide(u, nueva):
            raise ValueError("Elija una clave distinta de la actual.")
        self._con_clave(u, nueva)
        u.debe_cambiar = False
        self._guardar(u, por or u.nombre)

    def fijar_activo(self, uid: str, activo: bool, por: str = "") -> None:
        u = self._existente(uid)
        if not activo and u.es_jefatura and self._jefes_activos(excepto=uid) == 0:
            raise ValueError("Debe quedar al menos una cuenta de jefatura activa.")
        u.activo = bool(activo)
        self._guardar(u, por)

    def editar(self, uid: str, rol: str | None = None, modulo: str | None = None, por: str = "") -> None:
        u = self._existente(uid)
        if rol is not None:
            if rol not in ROLES:
                raise ValueError("Rol desconocido.")
            if u.es_jefatura and rol != "jefatura" and u.activo and self._jefes_activos(excepto=uid) == 0:
                raise ValueError("Debe quedar al menos una cuenta de jefatura activa.")
            u.rol = rol
        if modulo is not None:
            u.modulo = modulo
        self._guardar(u, por)

    def _existente(self, uid: str) -> Usuario:
        u = self.get(uid)
        if u is None:
            raise ValueError("La cuenta no existe.")
        return u

    # verificación
    @staticmethod
    def _coincide(u: Usuario, clave: str) -> bool:
        candidatas = [clave]
        if u.debe_cambiar:                      # la clave temporal se acepta sin guion y en minúsculas
            c = clave.strip().upper()
            if _PATRON_TEMP.match(c):
                c = c.replace("-", "")
                candidatas.append(f"{c[:4]}-{c[4:]}")
        return any(hmac.compare_digest(_hash(c, u.sal, u.vueltas), u.hash) for c in candidatas)

    def autenticar(self, uid: str, clave: str) -> Usuario | None:
        u = self.get(uid)
        if u is None or not u.activo or not u.hash:
            _hash(clave or "x", "00" * 16, ITERACIONES)   # igual de lento: no delata si la cuenta existe
            return None
        return u if self._coincide(u, clave or "") else None


# ── bloqueo por intentos ────────────────────────────────────────────────────────────────
class Limitador:
    """5 fallos seguidos bloquean 1 min; cada bloqueo repetido duplica la espera (tope 15 min)."""

    def __init__(self, max_fallos: int = 5, base: int = 60, tope: int = 900, reloj=time.time):
        self.max, self.base, self.tope, self.reloj = max_fallos, base, tope, reloj
        self._e: dict[str, dict] = {}

    def espera(self, clave: str) -> int:
        e = self._e.get(clave)
        if not e:
            return 0
        return max(0, int(e["hasta"] - self.reloj() + 0.999))

    def fallo(self, clave: str) -> None:
        e = self._e.setdefault(clave, {"fallos": 0, "hasta": 0.0, "rondas": 0})
        e["fallos"] += 1
        if e["fallos"] >= self.max:
            e["hasta"] = self.reloj() + min(self.base * 2 ** e["rondas"], self.tope)
            e["rondas"] += 1
            e["fallos"] = 0

    def exito(self, clave: str) -> None:
        self._e.pop(clave, None)
