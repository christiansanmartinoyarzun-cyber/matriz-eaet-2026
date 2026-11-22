# EAET · Sistema de tablet para instructores

Aplicación **Streamlit** (táctil) para el Entrenamiento en Terreno (EAET): control de turnos de 2 grupos, hoja de vida digital
por estudiante, evaluaciones técnicas rediseñadas, pauta conductual nueva e informe inmediato al cierre del turno,
con respaldo y correos automáticos vía **Make** + Google Sheets.

> Uso exclusivo de **instructores**. Contiene nombres de estudiantes (`data/plan.json`): mantener el repositorio **privado**.

| Quiero… | Ver |
|---|---|
| Entender cómo está armado | [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) |
| Ver cómo se aplica el **Manual del Entrenamiento en Terreno** (AMO, RPD, ficha de avance, bitácora) | [`docs/INTEGRACION_MANUAL_EAET.md`](docs/INTEGRACION_MANUAL_EAET.md) |
| Revisar las pautas rediseñadas y su fundamento | [`docs/PROPUESTA_PEDAGOGICA.md`](docs/PROPUESTA_PEDAGOGICA.md) · [`docs/INSTRUMENTOS_COMPLETOS.md`](docs/INSTRUMENTOS_COMPLETOS.md) |
| Conectar Make y Google Sheets | [`make/GUIA_MAKE_TABLET.md`](make/GUIA_MAKE_TABLET.md) |

---

## Puesta en marcha en 10 pasos

1. **Probar en tu computador** (Python 3.11+):
   ```bash
   python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   streamlit run app.py
   ```
   Sin secretos configurados la app abre **sin PIN** y en **modo local** (guarda todo en `data/eaet_tablet.sqlite`, sin Make).
2. **Ver la app con datos de demostración** (estudiantes reales del plan pero datos inventados):
   ```bash
   python scripts/sembrar_demo.py --hasta-turno 15 --db data/demo.sqlite
   EAET_DB=data/demo.sqlite FECHA_SIMULADA=2027-02-02 streamlit run app.py
   ```
3. **Pruebas automáticas:** `pip install -r requirements-dev.txt && python -m pytest -q` (165 pruebas).
4. **Subir a GitHub** en un repositorio **privado** (no se suben `secrets.toml` ni las bases `*.sqlite`: ya están en `.gitignore`).
5. **Desplegar** en <https://share.streamlit.io> → *New app* → tu repositorio → rama `main` → archivo `app.py`.
6. **Secretos** (*Settings → Secrets*): copia `.streamlit/secrets.toml.example` y completa el PIN de jefatura y los correos. Los instructores **no** se escriben aquí: se crean como cuentas dentro de la app (ver *Cuentas por instructor*).
7. **Make y Google Sheets:** sigue `make/GUIA_MAKE_TABLET.md` (el escenario completo se importa desde `make/blueprint_eaet_tablet.json`; `make/blueprint_setup_hoja.json` deja listas las pestañas calculadas); pega `WEBHOOK_URL` y `WEBHOOK_CLAVE` en los secretos.
8. **Restringir el acceso** a la app en Streamlit Cloud (*Share → Only specific people*) además del PIN.
9. **Probar** con *Admin → Conexión → Enviar evento de prueba* y un cierre de turno de práctica (en un libro de Sheets de pruebas).
10. **En la tablet:** abrir la URL → *Compartir → Agregar a pantalla de inicio* (queda como app a pantalla completa).

*Alternativa sin Streamlit Cloud:* `Dockerfile` incluido (volumen `/app/data` para conservar la base). No se pudo probar la imagen
en el entorno de desarrollo (sin Docker daemon): construirla y verificarla antes de usarla.

---

## Cuentas por instructor

Cada instructor entra con **su nombre y su clave** y todo lo que registra queda a su nombre (`docs/GUIA_CUENTAS_INSTRUCTORES.md`).

1. Jefatura entra con el PIN → **Admin → 👥 Instructores** → pega los nombres (uno por línea; opcional `Nombre, M3` para dejar un módulo asignado) → **Crear cuentas**.
2. La app muestra una **clave temporal** por persona (una sola vez) y una hoja de tarjetas imprimible.
3. En el primer ingreso cada instructor **debe elegir su clave personal** (mínimo 8 caracteres, con letras y números).
4. Si alguien la olvida: **Reiniciar clave**. Si deja el equipo: **Desactivar** (pierde el acceso en segundos; lo registrado se conserva).

Las claves se guardan solo como hash PBKDF2 con sal; las cuentas viajan en el respaldo a Google Sheets y se restauran solas.

## Probar y pasar a datos reales

**Admin → 🧪 Modo prueba:** *Cargar demostración* (asistencia del Grupo 1, turnos 1–8) para ver la app con información, y *Borrar datos de prueba y empezar de cero* (pide escribir BORRAR; conserva las cuentas). El borrado queda marcado y una restauración futura desde Sheets ignora lo anterior.

---

## Cómo se usa en terreno

| Pestaña | Para qué |
|---|---|
| **Turno** | Asistencia con un toque (Presente · Atraso · Ausente · Justificado · Retiro). «Mi puesto»: elige módulo y puesto y toca al estudiante |
| **Actividades diarias** | Plan del turno (qué debe desarrollar cada estudiante), Registro de Práctica Diaria del manual (AMO en R/S/O/NP, tres indicadores foco, retroalimentación 1·1·1, reflexión) y **PDF** por estudiante y del grupo completo |
| **Evaluar** | Indicadores observables con un toque (3·2·1·0); práctica = logro provisorio, evaluación = nota inmediata y retroalimentación. Avisa si faltan AMO críticas |
| **Conducta** | Pauta conductual por excepción (L / ED / NL) + reconocimiento 🌟, incidente ⚠️ y observación 📝 |
| **Hoja de vida** | Ficha por estudiante: resumen, evaluaciones, conducta, línea de tiempo, asistencia y **AMO y avance** (cobertura y Ficha de Avance por módulo); exporta la ficha HTML y la **carpeta en PDF** |
| **Cierre** | Pendientes, **Bitácora del instructor**, informe del turno, PDF del RPD y del avance del grupo, «Cerrar turno y enviar» (correo + Google Sheets) |
| **Admin** *(solo jefatura)* | Conexión, respaldo y restauración, avance del curso y **tablero de AMO**, calendario, programación, **Instructores** (cuentas) y **Modo prueba** |
| 👤 *(cabecera)* | Quién soy, cambiar mi clave, cerrar sesión |

---

## Qué se edita sin programar

Todo el contenido pedagógico está en `instrumentos/`:

- `escalas.yaml` → escala 3·2·1·0, criterios por tipo de indicador, **exigencia (60 %)**, indicadores críticos, pesos de la nota final, reglas del semáforo.
- `conductual.yaml` → las 14 conductas, comentarios predefinidos, incidentes y gravedades, bandas del Anexo B.
- `modulos/M2.yaml … M7.yaml` → competencias e indicadores por módulo.
- `amo.yaml` → **actividades mínimas obligatorias (AMO)** de cada módulo, reglas de cobertura y de cumplimiento del turno (propuestas del manual, por validar).

Después de editar: `python -m pytest -q` (valida la estructura) y `python scripts/exportar_instrumentos_md.py` (regenera el documento legible).
La planificación (`data/plan.json`) **sale del Excel de programación** (`data/fuente/PROGRAMACION_EAET_2027_FINAL.xlsx`):

```bash
python scripts/importar_excel_programacion.py data/fuente/PROGRAMACION_EAET_2027_FINAL.xlsx --previo data/plan.json
```

El importador lee las listas diarias (puesto de 08:00–16:00 y de 16:00–20:00, marca de evaluación), las contrasta con PANORAMA y GRUPO 1/2,
comprueba las reglas (regla de oro, aforos, PCS desde el turno 11, rotaciones, calendario) y **no escribe el plan si algo falla**.
Informe: `docs/VERIFICACION_PLAN.md`. Guía de actualización: `docs/GUIA_ACTUALIZAR_PROGRAMACION.md`.

## Variables de configuración (secretos)

| Variable | Descripción |
|---|---|
| `PIN` | **PIN maestro de jefatura**: entra como jefatura aunque existan cuentas (recuperación) y es el acceso inicial mientras no haya cuentas (vacío = app abierta, solo pruebas) |
| `INSTRUCTORES` | Solo se usa antes de crear cuentas (nombres del acceso inicial con PIN); después las cuentas manda |
| `WEBHOOK_URL` / `WEBHOOK_CLAVE` | Webhook de Make y clave que valida el filtro |
| `CORREOS_CIERRE` | Destinatarios (separados por coma) del informe y de las alertas |
| `AUTO_RESPALDO_MIN` | Respaldo automático cada N min (60 por defecto; 0 = apagado) |
| `RESTAURAR_URL` | CSV publicado de la pestaña `eventos` (restauración automática) |
| `FECHA_SIMULADA` | Solo pruebas: fecha AAAA-MM-DD fuera del calendario |

## Supuestos pendientes de validar

Exigencia 60 % de la escala de notas · Pauta del Módulo I (Fiscalización · control y monitoreo, sin CCTV) en **borrador** · ausencia justificada no cuenta
como asistida · umbrales de equivalencia conductual al Anexo B. Detalle en `docs/PROPUESTA_PEDAGOGICA.md` §8.
