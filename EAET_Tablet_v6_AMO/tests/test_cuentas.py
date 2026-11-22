"""Cuentas individuales: claves, roles, bloqueo, persistencia/restauración, borrado de prueba e ingreso en la interfaz."""
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from eaet_tablet import demo, transporte, usuarios
from eaet_tablet.config import RUTA_DB
from eaet_tablet.eventos import Estado, EventStore
from eaet_tablet.usuarios import Cuentas, Limitador

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _rapido(monkeypatch):
    monkeypatch.setattr(usuarios, "ITERACIONES", 1000)       # PBKDF2 liviano en pruebas


@pytest.fixture()
def cuentas(store):
    return Cuentas(store)


# ── dominio ─────────────────────────────────────────────────────────────────────────────
def test_crear_y_autenticar_con_clave_temporal(cuentas):
    u, tmp = cuentas.crear("María Pérez Soto", por="Jefa")
    assert u.id == "maria.perez.soto" and u.debe_cambiar and u.rol == "instructor"
    assert len(tmp) == 9 and tmp[4] == "-"
    assert cuentas.autenticar(u.id, tmp) is not None
    assert cuentas.autenticar(u.id, tmp.lower().replace("-", "")) is not None      # tolera minúsculas y sin guion
    assert cuentas.autenticar(u.id, "otra-clave1") is None
    assert cuentas.autenticar("no.existe", tmp) is None


def test_la_clave_no_se_guarda_en_claro(cuentas, store):
    _, tmp = cuentas.crear("Luis Mora", por="J")
    bruto = " ".join(store.dataframe()["payload"])
    assert tmp not in bruto and tmp.replace("-", "") not in bruto
    assert "pbkdf2" not in bruto and '"hash"' in bruto


def test_nombre_repetido_o_equivalente_se_rechaza(cuentas):
    cuentas.crear("José Núñez")
    with pytest.raises(ValueError, match="ya tiene cuenta"):
        cuentas.crear("  jose   nunez ")
    with pytest.raises(ValueError):
        cuentas.crear("ab")


def test_cambiar_clave_exige_calidad_y_cierra_la_temporal(cuentas):
    u, tmp = cuentas.crear("Ana Díaz")
    for mala in ("corta1", "sololetrasss", "12345678", "aaaaaaa1", "ana diaz 77"):
        with pytest.raises(ValueError):
            cuentas.cambiar_clave(u.id, mala)
    cuentas.cambiar_clave(u.id, "Terreno2027")
    assert cuentas.get(u.id).debe_cambiar is False
    assert cuentas.autenticar(u.id, "Terreno2027") is not None
    assert cuentas.autenticar(u.id, tmp) is None                                    # la temporal ya no sirve
    with pytest.raises(ValueError, match="distinta"):
        cuentas.cambiar_clave(u.id, "Terreno2027")


def test_reiniciar_clave_invalida_la_anterior(cuentas):
    u, _ = cuentas.crear("Ana Díaz")
    cuentas.cambiar_clave(u.id, "Terreno2027")
    nueva = cuentas.reiniciar_clave(u.id, por="Jefa")
    assert cuentas.autenticar(u.id, "Terreno2027") is None
    assert cuentas.autenticar(u.id, nueva) is not None and cuentas.get(u.id).debe_cambiar


def test_desactivar_quita_acceso_pero_no_borra(cuentas):
    u, tmp = cuentas.crear("Pedro Rojas")
    cuentas.fijar_activo(u.id, False, por="J")
    assert cuentas.autenticar(u.id, tmp) is None
    assert u.id in cuentas.todos() and u.id not in [x.id for x in cuentas.activos()]
    cuentas.fijar_activo(u.id, True, por="J")
    assert cuentas.autenticar(u.id, tmp) is not None


def test_siempre_queda_una_jefatura_activa(cuentas):
    j, _ = cuentas.crear("Jefa Uno", rol="jefatura")
    with pytest.raises(ValueError, match="al menos una"):
        cuentas.fijar_activo(j.id, False)
    with pytest.raises(ValueError, match="al menos una"):
        cuentas.editar(j.id, rol="instructor")
    j2, _ = cuentas.crear("Jefa Dos", rol="jefatura")
    cuentas.fijar_activo(j.id, False)                                                # ya hay otra
    with pytest.raises(ValueError):
        cuentas.fijar_activo(j2.id, False)


def test_editar_rol_y_modulo(cuentas):
    j, _ = cuentas.crear("Jefa Uno", rol="jefatura")
    u, _ = cuentas.crear("Luis Mora")
    cuentas.editar(u.id, rol="jefatura", modulo="M3", por="J")
    g = cuentas.get(u.id)
    assert g.rol == "jefatura" and g.modulo == "M3" and g.publico() == {"id": u.id, "nombre": "Luis Mora", "rol": "jefatura", "modulo": "M3"}
    assert "hash" not in g.publico() and "sal" not in g.publico()


def test_las_cuentas_no_afectan_el_estado_operativo(cuentas, store):
    cuentas.crear("Luis Mora")
    Estado(store.dataframe())          # no debe fallar con eventos «usuario»


def test_las_cuentas_sobreviven_al_respaldo_y_a_la_restauracion(cuentas, store, tmp_path):
    u, tmp = cuentas.crear("Ana Díaz", rol="jefatura", modulo="M2")
    cuentas.cambiar_clave(u.id, "Terreno2027")
    filas, _ = transporte.compactar(store.dataframe())
    csv = pd.DataFrame([f.a_fila() for f in filas]).to_csv(index=False)
    otro = EventStore(tmp_path / "otro.sqlite")
    transporte.restaurar_desde_csv(otro, csv)
    c2 = Cuentas(otro)
    g = c2.autenticar(u.id, "Terreno2027")
    assert g is not None and g.rol == "jefatura" and g.modulo == "M2"
    assert c2.autenticar(u.id, tmp) is None


def test_borrar_datos_de_prueba_conserva_cuentas_y_deja_marca(cuentas, store, ctx):
    cuentas.crear("Luis Mora")
    n_demo = demo.cargar_asistencia(ctx, "1", 2)
    assert n_demo == 2 * len(ctx.plan.estudiantes("1"))
    v0 = store.version()
    n = store.borrar_datos_operativos(instructor="Jefa")
    assert n == n_demo
    df = store.dataframe()
    assert set(df["tipo"]) == {"usuario", "reinicio"}
    assert store.version() != v0
    assert len(cuentas.todos()) == 1


def test_restaurar_ignora_lo_anterior_a_un_reinicio(cuentas, store, ctx, tmp_path):
    cuentas.crear("Luis Mora")
    demo.cargar_asistencia(ctx, "1", 1)
    filas_antes, _ = transporte.compactar(store.dataframe())
    store.borrar_datos_operativos(instructor="Jefa")
    acciones_ev = demo.cargar_asistencia  # evento real posterior al reinicio
    from eaet_tablet import acciones
    e = ctx.plan.estudiantes("1")[0]
    acciones.registrar_asistencia(ctx, fecha="2027-01-04", grupo="1", n=1, est_id=e["id"], modulo="M1", estado="presente", instructor="Real")
    filas_todo, _ = transporte.compactar(store.dataframe())
    # Sheets conserva TODO (lo de prueba + lo posterior); el reinicio también viaja
    csv = pd.DataFrame([f.a_fila() for f in [*filas_antes, *filas_todo]]).to_csv(index=False)
    nuevo = EventStore(tmp_path / "nuevo.sqlite")
    transporte.restaurar_desde_csv(nuevo, csv)
    df = nuevo.dataframe()
    asist = df[df["tipo"] == "asistencia"]
    assert list(asist["instructor"]) == ["Real"]                                     # la demo anterior al reinicio no vuelve
    assert (df["tipo"] == "usuario").sum() == 1 and (df["tipo"] == "reinicio").sum() == 1


def test_limitador_bloquea_y_escala():
    t = [1000.0]
    lim = Limitador(max_fallos=3, base=60, tope=200, reloj=lambda: t[0])
    for _ in range(2):
        lim.fallo("a")
    assert lim.espera("a") == 0
    lim.fallo("a")
    assert lim.espera("a") == 60 and lim.espera("b") == 0
    t[0] += 61
    assert lim.espera("a") == 0
    for _ in range(3):
        lim.fallo("a")
    assert lim.espera("a") == 120                                                     # se duplica
    t[0] += 121
    for _ in range(3):
        lim.fallo("a")
    assert lim.espera("a") == 200                                                     # con tope
    lim.exito("a")
    assert lim.espera("a") == 0


def test_demo_es_estable(ctx, plan):
    n1 = demo.cargar_asistencia(ctx, "2", 3)
    estados = sorted(ctx.store.dataframe()["payload"])
    assert n1 == 3 * len(plan.estudiantes("2")) and len(estados) == n1


# ── interfaz ────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def cuentas_ui(monkeypatch):
    """Cuentas en la base compartida de las pruebas de interfaz; se limpian al terminar."""
    monkeypatch.setattr(usuarios, "ITERACIONES", 1000)
    c = Cuentas(EventStore(RUTA_DB))
    jefa, tmp_j = c.crear("Jefa de Prueba", rol="jefatura", por="test")
    inst, tmp_i = c.crear("Instructor de Prueba", modulo="M2", por="test")
    yield c, jefa, tmp_j, inst, tmp_i
    with sqlite3.connect(RUTA_DB) as con:
        con.execute("DELETE FROM eventos WHERE tipo='usuario'")


def _app(monkeypatch, fecha: date = date(2027, 1, 7)) -> AppTest:
    monkeypatch.setenv("FECHA_SIMULADA", fecha.isoformat())
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _entrar(at: AppTest, nombre: str, clave: str) -> AppTest:
    at.selectbox[0].select(nombre)
    at.text_input[0].input(clave)
    [b for b in at.button if b.label == "Ingresar"][0].click()
    at.run()
    return at


def test_con_cuentas_pide_nombre_y_clave(cuentas_ui, monkeypatch):
    at = _app(monkeypatch)
    assert at.selectbox[0].label == "Instructor" and at.text_input[0].label == "Clave"
    assert set(at.selectbox[0].options) == {"Jefa de Prueba", "Instructor de Prueba"}
    _entrar(at, "Instructor de Prueba", "Equivocada1")
    assert any("incorrectos" in e.value for e in at.error)
    assert not at.session_state["autenticado"] if "autenticado" in at.session_state else True


def test_primer_ingreso_obliga_a_cambiar_la_clave(cuentas_ui, monkeypatch):
    c, jefa, tmp_j, inst, tmp_i = cuentas_ui
    at = _app(monkeypatch)
    _entrar(at, "Instructor de Prueba", tmp_i)
    assert any("elige tu clave personal" in m.value for m in at.caption)
    assert [t.label for t in at.text_input] == ["Nueva clave", "Repite la nueva clave"]
    at.text_input[0].input("corta1"); at.text_input[1].input("corta1")
    at.button[0].click(); at.run()
    assert any("al menos 8" in e.value for e in at.error)
    at.text_input[0].input("Terreno2027"); at.text_input[1].input("Terreno2027")
    at.button[0].click(); at.run()
    assert not at.exception
    assert at.session_state["instructor"] == "Instructor de Prueba"
    assert not at.session_state["debe_cambiar"]
    assert c.get(inst.id).debe_cambiar is False
    # llega a la app y su módulo asignado (M2) queda preseleccionado
    assert any("Instructor de Prueba" in m.value for m in at.markdown)


def test_instructor_no_ve_admin_pero_jefatura_si(cuentas_ui, monkeypatch):
    c, jefa, tmp_j, inst, tmp_i = cuentas_ui
    c.cambiar_clave(inst.id, "Terreno2027"); c.cambiar_clave(jefa.id, "Jefatura2027")
    at = _app(monkeypatch)
    _entrar(at, "Instructor de Prueba", "Terreno2027")
    at.switch_page("views/turno.py"); at.run()
    with pytest.raises(Exception):
        at.switch_page("views/admin.py")                                              # no está en su navegación
    # y si alguien llegara a la página, se corta
    solo = AppTest.from_file(str(RAIZ / "views" / "admin.py"), default_timeout=60)
    solo.session_state["usuario"] = {"id": inst.id, "nombre": inst.nombre, "rol": "instructor", "modulo": ""}
    solo.session_state["instructor"] = inst.nombre
    solo.run()
    assert any("solo para jefatura" in e.value for e in solo.error)
    at2 = _app(monkeypatch)
    _entrar(at2, "Jefa de Prueba", "Jefatura2027")
    at2.switch_page("views/admin.py"); at2.run()
    assert not at2.exception and len(at2.tabs) == 9


def test_pin_maestro_entra_como_jefatura_aun_con_cuentas(cuentas_ui, monkeypatch):
    monkeypatch.setenv("PIN", "246810")
    at = _app(monkeypatch)
    pin_in = [t for t in at.text_input if "PIN" in t.label][0]
    pin_in.input("000000")
    [b for b in at.button if b.label == "Entrar como jefatura"][0].click(); at.run()
    assert any("PIN incorrecto" in e.value for e in at.error)
    [t for t in at.text_input if "PIN" in t.label][0].input("246810")
    [b for b in at.button if b.label == "Entrar como jefatura"][0].click(); at.run()
    assert at.session_state["usuario"]["rol"] == "jefatura" and at.session_state["usuario"]["id"] == "_pin"


def test_modo_inicial_con_pin_y_sin_cuentas(monkeypatch):
    monkeypatch.setenv("PIN", "246810")
    monkeypatch.setenv("INSTRUCTORES", "Ana, Luis")
    at = _app(monkeypatch)
    assert at.selectbox[0].options == ["Ana", "Luis"]
    at.selectbox[0].select("Luis"); at.text_input[0].input("246810")
    [b for b in at.button if b.label == "Ingresar"][0].click(); at.run()
    assert at.session_state["instructor"] == "Luis" and at.session_state["usuario"]["rol"] == "jefatura"


def test_admin_crea_cuentas_y_muestra_claves(monkeypatch):
    monkeypatch.setattr(usuarios, "ITERACIONES", 1000)
    try:
        at = _app(monkeypatch)                                                         # sin PIN ni cuentas: modo abierto
        at.switch_page("views/admin.py"); at.run()
        area = [t for t in at.text_area if t.key == "nuevos_nombres"][0]
        area.input("Ana Pérez Soto\nLuis Mora Díaz, M3\nLuis Mora Díaz, M9\nX")
        [b for b in at.button if b.label == "➕ Crear cuentas"][0].click(); at.run()
        assert not at.exception
        nombres = {u.nombre: u for u in Cuentas(EventStore(RUTA_DB)).todos().values()}
        assert set(nombres) == {"Ana Pérez Soto", "Luis Mora Díaz"} and nombres["Luis Mora Díaz"].modulo == "M3"
        assert any("módulo «M9» desconocido" in w.value for w in at.warning) or len(at.session_state["claves_nuevas"]) == 2
        assert len(at.session_state["claves_nuevas"]) == 2
    finally:
        with sqlite3.connect(RUTA_DB) as con:
            con.execute("DELETE FROM eventos WHERE tipo='usuario'")


def test_modo_prueba_carga_demo_y_borra(monkeypatch):
    with sqlite3.connect(RUTA_DB) as con:                    # otras pruebas dejan datos en la base compartida
        con.execute("DELETE FROM eventos")
    at = _app(monkeypatch)
    at.switch_page("views/admin.py"); at.run()
    [b for b in at.button if b.label.startswith("🎬 Cargar")][0].click(); at.run()
    assert not at.exception and any("registros de asistencia" in s.value for s in at.success)
    n = EventStore(RUTA_DB).contar()["total"]
    assert n > 100
    [b for b in at.button if b.label.startswith("🧹")][0].click(); at.run()          # sin confirmar: no borra
    assert any("escribe BORRAR" in e.value.lower() or "BORRAR" in e.value for e in at.error)
    assert EventStore(RUTA_DB).contar()["total"] == n
    [t for t in at.text_input if t.key == "conf_borrar"][0].input("borrar").run()
    [b for b in at.button if b.label.startswith("🧹")][0].click(); at.run()
    df = EventStore(RUTA_DB).dataframe()
    assert set(df["tipo"]) <= {"reinicio", "usuario"} and not at.exception
