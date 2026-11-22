import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# Base de datos aislada para las pruebas de la interfaz (se fija antes de importar la app)
import tempfile  # noqa: E402

os.environ.setdefault("EAET_DB", str(Path(tempfile.mkdtemp(prefix="eaet_test_")) / "app.sqlite"))
for _k in ("WEBHOOK_URL", "WEBHOOK_CLAVE", "PIN", "RESTAURAR_URL", "FECHA_SIMULADA"):
    os.environ.pop(_k, None)


@pytest.fixture(scope="session")
def ins():
    from eaet_tablet.instrumentos import cargar
    return cargar()


@pytest.fixture(scope="session")
def plan():
    from eaet_tablet.turnos import Plan
    return Plan.cargar(RAIZ / "data" / "plan.json")


@pytest.fixture()
def store(tmp_path):
    from eaet_tablet.eventos import EventStore
    return EventStore(tmp_path / "t.sqlite")


@pytest.fixture()
def ctx(plan, ins, store):
    from eaet_tablet.acciones import Contexto
    return Contexto(plan, ins, store)
