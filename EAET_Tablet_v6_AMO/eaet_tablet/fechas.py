"""Formato de fechas en español (sin depender del locale del servidor)."""
from __future__ import annotations

from datetime import date

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def largo(d: date) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def corto(d: date) -> str:
    return f"{DIAS[d.weekday()][:3]} {d.day:02d}-{d.month:02d}"
