# EAET · Sistema de tablet para instructores — Arquitectura

> Alcance: aplicación **solo para instructores** (el estudiante nunca opera el dispositivo, según el Manual EAET).
> Cubre: control de turnos (2 grupos), hoja de vida digital, evaluaciones técnicas rediseñadas, pauta conductual nueva,
> informe inmediato al cierre del turno y automatización con Make.

---

## 1. Vista general

```
                         ┌──────────────────────────────────────────────────────┐
                         │                TABLET DEL INSTRUCTOR                 │
                         │   navegador (Safari / Chrome) → URL de la app        │
                         └───────────────────────────┬──────────────────────────┘
                                                     │ HTTPS (toques → eventos)
                                                     ▼
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                 STREAMLIT (Community Cloud o contenedor propio)  ·  app.py                  │
│                                                                                            │
│  ┌──────────── views/ (interfaz táctil) ────────────┐   ┌───────── eaet_tablet/ (núcleo) ─────────┐ │
│  │ turno     asistencia · Mi puesto · Panorama       │   │ turnos      plan.json → quién está dónde │ │
│  │ evaluar   indicadores 1 toque + resultado         │──▶│ acciones    cada toque = 1 evento        │ │
│  │ conducta  pauta conductual por excepción          │   │ eventos     almacén append-only (SQLite) │ │
│  │ hoja_vida ficha del estudiante + línea de tiempo  │◀──│ puntajes    notas, críticos, topes       │ │
│  │ cierre    pendientes + informe + envío            │   │ hoja_vida   métricas acumuladas + semáforo│ │
│  │ admin     conexión, respaldo, avance, calendario  │   │ informes    HTML de cierre / ficha       │ │
│  └───────────────────────────────────────────────────┘   │ transporte  compactar → webhook / CSV    │ │
│                                                           └─────────────────────┬───────────────────┘ │
│  instrumentos/*.yaml  (pautas, escalas, conductas: se editan SIN tocar código)  │                     │
│  data/plan.json       (generado desde el Excel de programación 2027)            │                     │
│  data/eaet_tablet.sqlite (almacén local, efímero en Community Cloud)            │                     │
└────────────────────────────────────────────────────────────────────────────────┼─────────────────────┘
                                                                                 │ POST JSON server→server
                                                                                 │ (con «clave»)
                                                                                 ▼
                           ┌─────────────────────────────  MAKE  ─────────────────────────────┐
                           │ Webhook «EAET Tablet» → Filtro de clave → Router por «tipo»       │
                           │                                                                   │
                           │  evaluacion_final ─▶ Sheets «evaluaciones» (+ «eventos»)          │
                           │  incidente ────────▶ Sheets «incidentes» ─▶ si alerta=SI: Gmail   │
                           │  cierre_turno ─────▶ Sheets «eventos»   (1 llamada, todas las filas)│
                           │                  ├─▶ Sheets «hoja_vida» (1 llamada)               │
                           │                  └─▶ Gmail: informe HTML al correo institucional  │
                           │  respaldo ─────────▶ Sheets «eventos»   (1 llamada)               │
                           └───────────────┬───────────────────────────────┬───────────────────┘
                                           ▼                               ▼
                         ┌──────────────────────────────┐    ┌───────────────────────────┐
                         │   GOOGLE SHEETS (registro    │    │  GMAIL / correo           │
                         │   de verdad y respaldo)      │    │  institucional            │
                         │   eventos · evaluaciones ·   │    │  informe de cierre,       │
                         │   incidentes · hoja_vida     │    │  alertas de incidentes    │
                         └──────────────┬───────────────┘    └───────────────────────────┘
                                        │ «Publicar en la web» (CSV de la pestaña eventos)
                                        └──────────────▶  RESTAURAR_URL: si la app se reinicia y la
                                                          base local está vacía, se reconstruye sola
```

**Idea central:** la tablet nunca pierde un toque (se guarda al instante en el servidor de la app) y Make es el
*respaldo y la salida* (planilla, correo, alertas), no un punto único de falla: si Make cae, la app sigue operando y
reenvía lo pendiente después.

---

## 2. Flujo de un turno (de punta a punta)

| Momento | Qué hace el instructor | Qué ocurre en el sistema |
|---|---|---|
| Inicio | Abre la app, ingresa con PIN | Se detecta la fecha → **Grupo y N.º de turno** (`plan.json`); lista a los estudiantes del turno con módulo, fase y **puesto de 08:00–16:00 y de 16:00–20:00** (franja automática según la hora); la vista **Panorama** muestra aforos, dotación y regla de oro por módulo |
| Asistencia | Un toque por estudiante: Presente · Atraso · Ausente · Justificado · Retiro | Evento `asistencia` (último valor por estudiante y fecha) |
| Práctica / evaluación | «Mi puesto» → toca al estudiante → **Practicar / Evaluar**; un toque por indicador (3·2·1·0) | Evento `marca` por toque; avance y logro provisorio en vivo; indicadores situacionales «No se presentó» |
| Conducta | Marca solo lo que observa (L / ED / NL) o usa botones rápidos 🌟 ⚠️ 📝 | Eventos `conductual`, `felicitacion`, `incidente`, `observacion` |
| Cierre de evaluación | «Cerrar evaluación» | Nota 1,0–7,0, críticos, retroalimentación → `evaluacion_final` → **Make al instante** |
| Incidente grave | Registra el incidente | Si gravedad ≥ grave → `alerta=SI` → **correo de alerta inmediato** |
| Fin de turno | Pestaña **Cierre**: revisa pendientes, confirma «sin novedades» | Calcula KPIs y la **hoja de vida de cada estudiante** |
| Envío | «Cerrar turno y enviar» | **Un solo POST** con filas ya armadas (matrices JSON) + informe HTML → Make → Sheets + correo |

---

## 3. Estructura del repositorio

```
eaet_tablet/
├── app.py                          # punto de entrada (navegación superior táctil, ingreso por cuenta individual)
├── requirements.txt                # streamlit, pandas, pyyaml, requests, tzdata
├── requirements-dev.txt            # pytest
├── README.md                       # puesta en marcha en 10 pasos
├── Dockerfile                      # alternativa a Community Cloud (opcional)
├── .streamlit/
│   ├── config.toml                 # tema claro, color primario
│   └── secrets.toml.example        # PIN, INSTRUCTORES, WEBHOOK_URL, WEBHOOK_CLAVE, CORREOS_CIERRE, RESTAURAR_URL
├── views/                          # una página por función (lo que ve el instructor)
│   ├── turno.py                    #   franja 08–16 / 16–20, asistencia, «Mi puesto» y Panorama (colores, aforos, regla de oro)
│   ├── evaluar.py                  #   formulario de indicadores + resultado inmediato
│   ├── conducta.py                 #   pauta conductual por excepción + reconocimiento/incidente/observación
│   ├── hoja_vida.py                #   ficha digital: resumen, evaluaciones, conducta, línea de tiempo, asistencia
│   ├── cierre.py                   #   pendientes, informe de cierre y envío a Make
│   └── admin.py                    #   conexión, respaldo/restauración, avance global, calendario, nota del informe, programación (Excel)
├── eaet_tablet/                    # lógica de negocio (sin interfaz → testeable)
│   ├── config.py                   #   rutas, secretos, zona horaria America/Santiago
│   ├── turnos.py                   #   Plan: turnos, grupos, fechas, asignación estudiante-puesto
│   ├── eventos.py                  #   EventStore (SQLite append-only) + Estado (reducción a estado vigente)
│   ├── acciones.py                 #   una función por tipo de toque; arma el evento y dispara el envío
│   ├── instrumentos.py             #   carga y valida los YAML de pautas
│   ├── puntajes.py                 #   puntaje, críticos, tope 3,9, nota chilena, conductual Anexo B
│   ├── hoja_vida.py                #   ficha y semáforo; fila plana para Sheets
│   ├── informes.py                 #   HTML del informe de cierre y de la ficha; retroalimentación
│   ├── transporte.py               #   compactación, troceo, webhook, restauración desde CSV
│   ├── programacion.py             #   importador del Excel + verificación (solo se usa al importar)
│   ├── reglas.py                   #   regla de oro en terreno (asistencia real) y excepciones de jefatura
│   ├── fechas.py · sesion.py · ui.py · auth.py · dialogos.py
├── instrumentos/                   # ← el «contenido pedagógico»; se edita sin programar
│   ├── escalas.yaml                #   escala 3·2·1·0, anclas, exigencia, críticos, pesos, semáforo
│   ├── conductual.yaml             #   14 conductas en 5 dimensiones, comentarios, incidentes, bandas Anexo B
│   └── modulos/M2.yaml … M7.yaml   #   competencias e indicadores observables por módulo
├── data/
│   ├── plan.json                   # plan v2 que lee la app (generado desde el Excel; no se edita a mano)
│   └── fuente/PROGRAMACION_EAET_2027_FINAL.xlsx  # Excel de programación = fuente de verdad
├── make/
│   ├── GUIA_MAKE_TABLET.md         # paso a paso del escenario
│   ├── payload_ejemplo_*.json      # JSON reales para «Redetermine data structure»
│   └── plantillas_sheets/*.csv     # encabezados de las 4 pestañas de Google Sheets
├── scripts/
│   ├── importar_excel_programacion.py # Excel → data/plan.json + docs/VERIFICACION_PLAN.md (verifica las reglas)
│   ├── sembrar_demo.py             # base de demostración con datos ficticios
│   ├── generar_payloads_ejemplo.py # regenera los ejemplos y plantillas de make/
│   ├── generar_blueprint_make.py   # escenario de Make importable (webhook + router + Sheets + Gmail)
│   └── generar_blueprint_setup_hoja.py # fórmulas de hoja_vida_actual/ficha y limpieza (una ejecución)
├── docs/
│   ├── ARQUITECTURA.md             # este documento
│   ├── GUIA_ACTUALIZAR_PROGRAMACION.md # cómo cambia el plan cuando cambia el Excel
│   ├── VERIFICACION_PLAN.md        # resultado de las 15 comprobaciones al importar el Excel
│   └── PROPUESTA_PEDAGOGICA.md     # instrumentos rediseñados y fundamentos
└── tests/                          # 102 pruebas (reglas de nota, eventos, transporte, hoja de vida, interfaz, importador y reglas del plan)
```

---

## 4. Decisiones de diseño (y por qué)

**4.1 Registro de eventos (event sourcing) en vez de «celdas editables».**
Cada toque es un evento inmutable con `event_id` único. Los eventos con `clave` son de *estado* (vale el último:
la asistencia de un estudiante en una fecha); los demás son de *registro* (se acumulan: incidentes, observaciones).
«Deshacer» es un evento `anulacion`, no un borrado. Consecuencias: historial auditable, cero pérdidas por doble
toque, reenvíos idempotentes y la hoja de vida se **recalcula** desde los eventos en cualquier momento.

**4.2 SQLite local + Google Sheets como respaldo.**
SQLite es suficiente para ~2.700 estudiantes-turno y no requiere servidor. Streamlit Community Cloud tiene sistema de
archivos **efímero**: si la app se reinicia, la base local se pierde. Por eso cada cierre y cada evaluación salen a
Sheets, y con `RESTAURAR_URL` (CSV publicado de la pestaña `eventos`) la app **se reconstruye sola** al arrancar con base vacía.
La importación es idempotente (los `event_id` repetidos se ignoran).
Como red de seguridad, además del cierre de turno hay un **respaldo automático cada 60 min** (`AUTO_RESPALDO_MIN`) mientras existan
eventos pendientes, y en Admin un botón de **recuperación** que reenvía todo el historial si Make falló.

**4.3 Make solo recibe del servidor, nunca del navegador.**
El POST sale de Streamlit (servidor), por lo que la URL del webhook y la clave **no viajan a la tablet**. El escenario
valida la `clave` antes de hacer nada.

**4.4 Compactación y troceo del lote (cuidar las operaciones de Make).**
Un turno genera miles de toques. Antes de enviar, los eventos de estado se agrupan: una fila por turno para
asistencia, una por evaluación para sus marcas, etc. (solo la última versión de cada clave). Cada fila se **trocea**
para no superar los 50.000 caracteres que admite una celda de Sheets. Los eventos críticos (`evaluacion_final`,
`incidente`) salen **al instante**, sin esperar al cierre. Al restaurar, las filas compactas se expanden de nuevo.

**4.4b Formato de envío a Make (una operación por pestaña).**
`transporte.para_sheets()` convierte las filas en matrices JSON de texto (`v_eventos`, `v_evaluaciones`,
`v_incidentes`, `v_hoja_vida`, con las columnas en el orden de cada pestaña). Make las pasa tal cual a
`values:append` de la API de Google Sheets: un cierre de turno cuesta ~4 operaciones en Make en vez de ~140.

**4.5 Pautas en YAML.**
Indicadores, comentarios predefinidos, pesos, exigencia y reglas de semáforo viven en `instrumentos/`. La Unidad
Académica puede cambiar un descriptor o la exigencia (60 %) sin tocar Python; una prueba automática valida que
cada indicador tenga tipo, ancla y origen trazable.

**4.6 Interfaz táctil.**
Objetivos de toque ≥ 48 px, `st.segmented_control` con color por nivel (verde/azul/ámbar/rojo), tarjetas con la
asistencia y las acciones rápidas, `st.fragment` para que marcar un indicador no recargue la página, diseño que se
reorganiza en tablet vertical (los 4 niveles pasan bajo el texto del indicador).

**4.7 El Excel de programación es la fuente de verdad.**
La tablet no recalcula turnos: `scripts/importar_excel_programacion.py` lee las listas diarias del Excel (puesto de 08:00–16:00 y de
16:00–20:00 por estudiante y turno), las contrasta con PANORAMA y GRUPO 1/2, verifica las reglas (regla de oro, aforos, PCS desde el
turno 11, rotaciones, calendario) y solo entonces escribe `data/plan.json`. Los identificadores de estudiantes se conservan entre
importaciones (`--previo`) para no desconectar lo ya registrado. La app solo lee el plan; los colores de cada módulo, aforos,
topes por puesto y dotación de instructores también vienen del Excel.

**4.8 Regla de oro vigilada con la asistencia real.**
`reglas.py` cuenta, por estudiante, las prácticas del módulo a las que realmente asistió (presente / atraso / retiro). Si alguien del
grupo no completó las suyas, las evaluaciones de ese módulo se marcan con 🔒 y no abren hasta que jefatura registre una excepción
(quién autoriza y motivo), que queda como observación en la hoja de vida y en Sheets. En PCS la evaluación depende del turno PCS n.º 11
de cada estudiante y solo se avisa si asistió a menos prácticas de las esperadas.

---

## 5. Reglas de negocio ya implementadas

- Estructura de turnos del plan (del Excel): **29 turnos × 12 h (08:00–20:00)**, ciclo Día-Día-Libre-Libre; G1 parte el
  4-ene-2027 (82 estudiantes: secc. 1-2-4) y G2 el 5-ene-2027 (86: secc. 3-5-6); cada fecha pertenece a un solo grupo.
- Módulos estándar (Fiscalización, PCA, Carga, BHS): 2 prácticas + 1 evaluación, con **regla de oro**; Ejercicios 1P + 1E;
  PCS 13P + 1E con evaluación desde el turno PCS n.º 11. Aforos por módulo (G1: 10/10/10/10/6/42 · G2: 10/10/10/10/7/44) y
  topes por puesto y franja vienen del Excel.
  *(El importador verifica estas reglas al leer el Excel; en terreno, `reglas.py` vigila la regla de oro con la asistencia real:
  si falta alguien por completar prácticas, la evaluación del módulo queda **bloqueada** hasta que jefatura registre una excepción.)*
- Rotación de las 16:00: PCA, Fiscalización, BHS y PCS rotan (PCS puede quedarse); Carga y Ejercicios no. BHS y PCS no cambian
  de terminal en el turno; Fiscalización siempre pasa de un terminal al otro.
- Notas: escala 1,0–7,0 con exigencia 60 % (configurable), aprobación 4,0 por módulo; ponderación del Manual
  (M2 10 · M3 10 · M4 10 · M5 10 · M6 15 · M7 10 · Conductual 15 · Informe 20).
- Hoja de vida: asistencia 100 % obligatoria, atrasos y ausencias, incidentes por gravedad, reconocimientos,
  observaciones, notas por módulo, nota conductual provisoria, **nota final proyectada** (sobre el peso ya evaluado)
  y **semáforo** (verde / amarillo / rojo) con reglas editables.

---

## 6. Seguridad y privacidad

| Tema | Medida |
|---|---|
| Acceso | **Cuentas individuales** (`usuarios.py`): nombre + clave, PBKDF2-HMAC-SHA256 con sal propia (200 000 vueltas), comparación en tiempo constante, clave temporal que se cambia al primer ingreso (mín. 8 caracteres), bloqueo creciente tras 5 fallos (1 min, 2, 4… tope 15). Roles `instructor` y `jefatura` (Admin solo para jefatura; siempre queda ≥ 1 jefatura activa). El `PIN` de `secrets` queda como llave maestra de jefatura. Las cuentas son eventos `usuario` (último por clave) y viajan en el respaldo a Sheets. En Community Cloud, además restringir la app a correos específicos («Who can view this app»). |
| Datos personales | `data/plan.json` contiene **nombres de estudiantes**: el repositorio debe ser **privado**. Las bases `*.sqlite` y `secrets.toml` están en `.gitignore`. |
| Webhook | Solo se llama desde el servidor; `clave` validada por filtro en Make; la URL del webhook solo vive en `secrets`. |
| Dispositivos | Pensada para uso exclusivo del instructor; el estudiante solo ve la pantalla si el instructor activa «Mostrar al estudiante». |
| Trazabilidad | Cada evento guarda instructor, fecha-hora (America/Santiago) y turno; nada se borra. |
| Correos | Los destinatarios se definen en `CORREOS_CIERRE` (secreto), no en el código. |

---

## 7. Despliegue (resumen)

1. Repositorio **privado** en GitHub con esta carpeta.
2. share.streamlit.io → *New app* → repositorio, rama `main`, archivo `app.py`.
3. *Settings → Secrets*: pegar el contenido de `.streamlit/secrets.toml.example` con valores reales.
4. Crear el escenario de Make según `make/GUIA_MAKE_TABLET.md`; copiar la URL del webhook a `WEBHOOK_URL`.
5. Publicar la pestaña `eventos` como CSV y pegar el enlace en `RESTAURAR_URL`.
6. Probar con «Admin → Conexión → Enviar evento de prueba».
7. En la tablet: abrir la URL → «Agregar a pantalla de inicio» (queda como app).

Alternativa sin Community Cloud: `Dockerfile` incluido (`docker build` + volumen en `/app/data` para que la base sobreviva).

---

## 7b. Práctica diaria del manual (v1.1.0)

`eaet_tablet/amo.py` concentra la lógica del Manual del Entrenamiento en Terreno: catálogo de AMO (`instrumentos/amo.yaml`), cobertura, cumplimiento del turno, tres focos, ficha de avance, resumen de grupo y tablero. Los eventos nuevos (`amo`, `focos`, `retro`, `reflexion`, `ficha_reco`, `bitacora`) siguen el mismo modelo append-only: el último evento por clave vale y las AMO/RPD viajan compactadas (`amo_turno`, `rpd_turno`). Pantalla nueva `views/actividades.py` (Actividades diarias: plan del turno, registro y PDF) y módulo `eaet_tablet/pdf.py` (reportlab) que arma la carpeta del estudiante, el RPD de un turno y el entregable del grupo desde los eventos; cambios en Evaluar (aviso de AMO críticas), Hoja de vida (pestaña AMO y avance), Cierre (bitácora) y Admin (tablero). Detalle en `docs/INTEGRACION_MANUAL_EAET.md`.

## 8. Límites conocidos y supuestos

- **Exigencia 60 %** de la escala de notas es un supuesto (las pautas no la declaran): confirmar con la Unidad Académica.
- **Módulo 2 (Fiscalización · control y monitoreo)** no tenía pauta adjunta: el instrumento es un **borrador** marcado en pantalla (sin CCTV, que se eliminó del programa 2027).
- La asistencia justificada **no** cuenta como asistida (lectura literal de «100 % obligatorio»); es configurable.
- Las cuentas individuales dependen del respaldo a Sheets para sobrevivir a un reinicio de la app (hoy el disco de Community Cloud es efímero): con `RESTAURAR_URL` se restauran solas; sin ella, jefatura debe crearlas de nuevo con el PIN. Los hash de clave viajan en la pestaña `eventos`: no publicar esa hoja fuera de la Unidad.
- La app no reemplaza el control de acceso del GitHub/Make/Sheets: esos permisos los administra la Unidad.
- Si dos instructores marcan el mismo estudiante a la vez, prevalece el último toque (queda ambos en el historial).
