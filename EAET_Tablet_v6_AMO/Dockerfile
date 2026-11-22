# Alternativa a Streamlit Community Cloud: contenedor propio (servidor institucional, VPS, etc.).
#   docker build -t eaet-tablet .
#   docker run -d --name eaet -p 8501:8501 -v eaet_data:/app/data \
#       -e PIN=123456 -e INSTRUCTORES="Instructor 1,Instructor 2" \
#       -e WEBHOOK_URL=https://hook.us2.make.com/XXXX -e WEBHOOK_CLAVE=clave \
#       -e CORREOS_CIERRE=coordinacion@institucion.cl eaet-tablet
# El volumen /app/data conserva la base SQLite entre reinicios (en este modo NO se pierde nada al reiniciar).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 EAET_DB=/app/data/eaet_tablet.sqlite
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN useradd -m eaet && mkdir -p /app/data && chown -R eaet /app
USER eaet

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8501/_stcore/health').status==200 else 1)"
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
