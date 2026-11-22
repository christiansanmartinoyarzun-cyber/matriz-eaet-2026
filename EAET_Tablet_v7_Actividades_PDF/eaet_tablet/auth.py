"""Ingreso a la app: cuenta individual (nombre + clave), PIN maestro de jefatura y cambio obligatorio de clave.

Estados posibles:
  • Hay cuentas              → cada instructor entra con su nombre y su clave. El PIN de los secretos queda como
                               llave maestra de jefatura (recuperación, si alguien olvida su clave).
  • No hay cuentas, hay PIN  → modo inicial: PIN compartido (como antes) con rol de jefatura, para crear las cuentas.
  • No hay cuentas ni PIN    → modo de pruebas abierto (aviso en la cabecera).
"""
from __future__ import annotations

import hmac

import streamlit as st

from . import usuarios
from .config import AJUSTES

_REVALIDAR_S = 30


@st.cache_resource
def _limitador() -> usuarios.Limitador:
    return usuarios.Limitador()


def _cuentas() -> usuarios.Cuentas:
    from . import sesion
    return usuarios.Cuentas(sesion.contexto().store)


def _abrir_sesion(u: dict, debe_cambiar: bool = False) -> None:
    ss = st.session_state
    ss["autenticado"] = True
    ss["usuario"] = u
    ss["instructor"] = u["nombre"]
    ss["debe_cambiar"] = debe_cambiar
    ss["_revalidado"] = _ahora()


def _ahora() -> float:
    import time
    return time.time()


def cerrar_sesion() -> None:
    for k in [k for k in st.session_state if k not in ("fecha", "fecha_simulada")]:
        del st.session_state[k]


def usuario() -> dict:
    return st.session_state.get("usuario") or {"id": "", "nombre": "Instructor", "rol": "instructor", "modulo": ""}


def es_jefatura() -> bool:
    return usuario().get("rol") == "jefatura"


def _sigue_vigente() -> bool:
    """Una cuenta desactivada o degradada pierde el acceso en la siguiente interacción (se revisa cada 30 s)."""
    u = usuario()
    if u["id"].startswith("_"):          # PIN maestro / modo abierto
        return True
    ss = st.session_state
    if _ahora() - ss.get("_revalidado", 0) < _REVALIDAR_S:
        return True
    cur = _cuentas().get(u["id"])
    if cur is None or not cur.activo:
        return False
    ss["_revalidado"] = _ahora()
    if cur.rol != u["rol"] or cur.modulo != u.get("modulo", ""):
        ss["usuario"] = cur.publico()
    return True


# ── pantallas ───────────────────────────────────────────────────────────────────────────
def _titulo(sub: str = "") -> None:
    st.markdown("## 🛫 EAET · Ingreso de instructores")
    if sub:
        st.caption(sub)


def _form_cambio(uid: str, obligatorio: bool) -> bool:
    """Formulario «nueva clave». True si la cambió."""
    cuentas = _cuentas()
    u = cuentas.get(uid)
    with st.form(f"cambio|{uid}|{int(obligatorio)}", clear_on_submit=False):
        n1 = st.text_input("Nueva clave", type="password", autocomplete="new-password",
                           help=f"Mínimo {usuarios.MIN_CLAVE} caracteres, con letras y números.")
        n2 = st.text_input("Repite la nueva clave", type="password", autocomplete="new-password")
        ok = st.form_submit_button("Guardar clave", type="primary", width="stretch")
    if ok:
        if n1 != n2:
            st.error("Las dos claves no coinciden.")
        else:
            try:
                cuentas.cambiar_clave(uid, n1, por=u.nombre if u else "")
            except ValueError as e:
                st.error(str(e))
            else:
                return True
    return False


def _pantalla_cambio() -> bool:
    u = usuario()
    _titulo(f"Hola, {u['nombre']}. Por seguridad, elige tu clave personal antes de continuar.")
    if _form_cambio(u["id"], obligatorio=True):
        st.session_state["debe_cambiar"] = False
        st.rerun()
    if st.button("Salir", key="salir_cambio"):
        cerrar_sesion()
        st.rerun()
    return False


def _entrada_pin(pin: str, etiqueta: str = "PIN maestro de jefatura") -> None:
    lim = _limitador()
    with st.form("login_pin"):
        clave = st.text_input(etiqueta, type="password", autocomplete="off")
        ok = st.form_submit_button("Entrar como jefatura", width="stretch")
    if ok:
        esp = lim.espera("_pin")
        if esp:
            st.error(f"Demasiados intentos. Espere {esp} s.")
        elif hmac.compare_digest(clave.encode(), pin.encode()):
            lim.exito("_pin")
            _abrir_sesion({"id": "_pin", "nombre": "Jefatura", "rol": "jefatura", "modulo": ""})
            st.rerun()
        else:
            lim.fallo("_pin")
            st.error("PIN incorrecto.")


def _login_cuentas(cuentas: usuarios.Cuentas, pin: str) -> None:
    activos = cuentas.activos()
    lim = _limitador()
    _titulo("Elige tu nombre e ingresa con tu clave personal.")
    with st.form("login"):
        nombre = st.selectbox("Instructor", [u.nombre for u in activos], index=None, placeholder="Toca para elegir tu nombre")
        clave = st.text_input("Clave", type="password", autocomplete="current-password")
        ok = st.form_submit_button("Ingresar", type="primary", width="stretch")
    if ok:
        u = next((x for x in activos if x.nombre == nombre), None)
        if u is None:
            st.error("Elige tu nombre de la lista.")
        elif (esp := lim.espera(u.id)):
            st.error(f"Demasiados intentos para esta cuenta. Espera {esp} s o pide a jefatura que reinicie tu clave.")
        elif (ok_u := cuentas.autenticar(u.id, clave)) is not None:
            lim.exito(u.id)
            _abrir_sesion(ok_u.publico(), debe_cambiar=ok_u.debe_cambiar)
            st.rerun()
        else:
            lim.fallo(u.id)
            st.error("Nombre o clave incorrectos.")
    if not activos:
        st.warning("No hay cuentas activas. Entra con el PIN maestro de jefatura.")
    if pin:
        with st.expander("🔑 Acceso de jefatura (PIN maestro)"):
            st.caption("Sirve para crear cuentas o recuperar el acceso si alguien olvidó su clave.")
            _entrada_pin(pin)


def verificar() -> bool:
    ss = st.session_state
    if ss.get("autenticado"):
        if _sigue_vigente():
            return _pantalla_cambio() if ss.get("debe_cambiar") else True
        cerrar_sesion()
        st.warning("Tu cuenta fue desactivada o modificada. Ingresa de nuevo.")
    pin = AJUSTES.pin
    cuentas = _cuentas()
    if cuentas.hay_cuentas():
        _login_cuentas(cuentas, pin)
        return False
    if not pin:      # modo de pruebas abierto
        _abrir_sesion({"id": "_abierto", "nombre": AJUSTES.instructores[0], "rol": "jefatura", "modulo": ""})
        return True
    _titulo("Aún no hay cuentas individuales. Ingresa con el PIN de jefatura para crearlas (Admin → Instructores).")
    lim = _limitador()
    with st.form("login"):
        nombre = st.selectbox("Instructor", AJUSTES.instructores)
        clave = st.text_input("PIN", type="password", autocomplete="off")
        ok = st.form_submit_button("Ingresar", type="primary", width="stretch")
    if ok:
        esp = lim.espera("_pin")
        if esp:
            st.error(f"Demasiados intentos. Espere {esp} s.")
        elif hmac.compare_digest(clave.encode(), pin.encode()):
            lim.exito("_pin")
            _abrir_sesion({"id": "_pin", "nombre": nombre, "rol": "jefatura", "modulo": ""})
            st.rerun()
        else:
            lim.fallo("_pin")
            st.error("PIN incorrecto.")
    return False


def panel_cuenta() -> None:
    """Botón 👤 de la cabecera: quién soy, cambiar mi clave, cerrar sesión."""
    u = usuario()
    with st.popover("👤", width="stretch"):
        st.markdown(f"**{u['nombre']}** · {usuarios.ROLES.get(u['rol'], u['rol'])}")
        if u.get("modulo"):
            from . import sesion
            nombre_mod = sesion.contexto().plan.modulo(u["modulo"]).get("nombre", u["modulo"])
            st.caption(f"Módulo asignado: {nombre_mod}")
        if not u["id"].startswith("_"):
            with st.expander("🔒 Cambiar mi clave"):
                if _form_cambio(u["id"], obligatorio=False):
                    st.success("Clave actualizada.")
        elif u["id"] == "_pin":
            st.caption("Entraste con el PIN maestro: no tiene clave personal.")
        if u["id"] != "_abierto" and st.button("Cerrar sesión", key="cerrar_sesion", width="stretch"):
            cerrar_sesion()
            st.rerun()
