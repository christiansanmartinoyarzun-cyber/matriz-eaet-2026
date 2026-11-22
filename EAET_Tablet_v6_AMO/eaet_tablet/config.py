"""Rutas y ajustes. Los secretos vienen de variables de entorno o de st.secrets (nunca del repositorio)."""
from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
DIR_DATOS = Path(os.environ.get("EAET_DATA_DIR", RAIZ / "data"))
DIR_INSTRUMENTOS = Path(os.environ.get("EAET_INSTRUMENTOS", RAIZ / "instrumentos"))
RUTA_PLAN = Path(os.environ.get("EAET_PLAN", RAIZ / "data" / "plan.json"))
RUTA_DB = Path(os.environ.get("EAET_DB", DIR_DATOS / "eaet_tablet.sqlite"))
ZONA = ZoneInfo("America/Santiago")


def secreto(nombre: str, defecto=""):
    """Variable de entorno primero; luego st.secrets (si existe)."""
    v = os.environ.get(nombre)
    if v not in (None, ""):
        return v
    try:  # pragma: no cover - depende de que haya secrets.toml
        import streamlit as st

        if nombre in st.secrets:
            return st.secrets[nombre]
    except Exception:
        pass
    return defecto


def ahora() -> datetime:
    return datetime.now(ZONA)


def hoy() -> date:
    sim = str(secreto("FECHA_SIMULADA", "")).strip()
    if sim:
        try:
            return date.fromisoformat(sim)
        except ValueError:
            pass
    return ahora().date()


def lista(valor) -> list[str]:
    if isinstance(valor, (list, tuple)):
        return [str(x).strip() for x in valor if str(x).strip()]
    return [x.strip() for x in str(valor or "").split(",") if x.strip()]


class Ajustes:
    """Lectura perezosa (los secretos pueden cambiar sin reiniciar)."""

    @property
    def pin(self) -> str:
        return str(secreto("PIN", "")).strip()

    @property
    def instructores(self) -> list[str]:
        return lista(secreto("INSTRUCTORES", "")) or ["Instructor"]

    @property
    def webhook_url(self) -> str:
        return str(secreto("WEBHOOK_URL", "")).strip()

    @property
    def webhook_clave(self) -> str:
        return str(secreto("WEBHOOK_CLAVE", "")).strip()

    @property
    def correos_cierre(self) -> str:
        return ",".join(lista(secreto("CORREOS_CIERRE", "")))

    @property
    def restaurar_url(self) -> str:
        return str(secreto("RESTAURAR_URL", "")).strip()

    @property
    def auto_respaldo_min(self) -> int:
        """Cada cuántos minutos se respalda lo pendiente mientras la app está en uso (0 = desactivado)."""
        try:
            return max(0, int(float(secreto("AUTO_RESPALDO_MIN", 60))))
        except (TypeError, ValueError):
            return 60


AJUSTES = Ajustes()
