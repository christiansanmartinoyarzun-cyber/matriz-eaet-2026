"""EAET · Sistema de tablet para instructores. Punto de entrada de Streamlit."""
import streamlit as st

st.set_page_config(page_title="EAET · Instructor", page_icon="🛫", layout="wide", initial_sidebar_state="collapsed")

from eaet_tablet import auth, sesion, transporte, ui  # noqa: E402
from eaet_tablet.config import AJUSTES  # noqa: E402

ui.inyectar_css()
if not auth.verificar():
    st.stop()

ctx = sesion.contexto()
paginas = [
    st.Page("views/turno.py", title="Turno", icon="📋", default=True),
    st.Page("views/actividades.py", title="Actividades diarias", icon="📝", url_path="actividades"),
    st.Page("views/evaluar.py", title="Evaluar", icon="🎯"),
    st.Page("views/conducta.py", title="Conducta", icon="🧭"),
    st.Page("views/hoja_vida.py", title="Hoja de vida", icon="🗂️"),
    st.Page("views/cierre.py", title="Cierre", icon="🏁"),
]
if sesion.es_jefatura():
    paginas.append(st.Page("views/admin.py", title="Admin", icon="⚙️"))
nav = st.navigation(paginas, position="top")
fecha = sesion.fecha_actual(ctx)
transporte.respaldo_automatico(ctx.store, AJUSTES.auto_respaldo_min, sesion.instructor())
ui.cabecera(ctx, fecha, ctx.store.contar())
if getattr(ctx, "aviso_restauracion", ""):
    st.info(ctx.aviso_restauracion)
nav.run()
