# Integración del Manual del Entrenamiento en Terreno (EAET 2027) en la tablet

Esta versión de la tablet (**1.2.0**) lleva a la práctica lo que fija el *Manual del Entrenamiento en Terreno AVSEC (EAET) 2027*
(Word, v1.0 borrador de trabajo): práctica diaria unificada, evaluación formativa fácil de aplicar y productos entregables para
reconocer el avance del estudiante y el trabajo del instructor.

## 1. Qué hace cada pieza del manual en la tablet

| Manual | En la tablet | Dónde |
|---|---|---|
| Actividades mínimas obligatorias (AMO), cap. 5 | Catálogo de **100 AMO** por módulo (8 FAM · 13 FIS · 13 PCA · 14 Carga · 16 BHS · 20 PCS · 16 Ejercicios; 34 críticas) | `instrumentos/amo.yaml` |
| Registro R / S / O / NP, cap. 4.2 | Un toque por AMO y estudiante en cada turno de práctica; se arrastra lo que no tiene R o S | **Actividades diarias → Registrar → C · AMO** |
| «Tres focos», cap. 6.4 | La tablet sugiere 1 indicador crítico + 2 de menor nivel anterior; el instructor puede cambiarlos y marca 3·2·1·0 | **Actividades diarias → Registrar → D · Tres focos** |
| Retroalimentación 1·1·1 (Anexo E) | Fortaleza, aspecto a mejorar y compromiso, con frases predefinidas; pregunta si cumplió el compromiso anterior | **Actividades diarias → Registrar → E** |
| Reflexión del estudiante (Anexo F) | Tres preguntas, AMO que no domina, apoyo y confianza 1–4 | **Actividades diarias → Registrar → F** |
| Registro de Práctica Diaria (RPD, Anexo A) | Resumen C·D·E·F por estudiante y turno, con **descarga HTML para imprimir y firmar** | **Actividades diarias → Registrar → Resumen** |
| Ficha de Avance del módulo (Anexo C) | Cobertura, nivel por competencia (primera y última práctica), tendencia, críticos en 0 o 1, brechas y **recomendación** (Listo · Listo con refuerzo · No listo; la tablet sugiere, el instructor decide) con descarga HTML | **Hoja de vida → 🧩 AMO y avance** |
| Bitácora del Instructor (Anexo B) | Briefing y cierre, AMO no cubiertas, casos simulados, destacados y en riesgo, apoyo; las cifras se calculan solas | **Cierre → 📔 Bitácora** |
| Tablero semanal e indicadores del instructor (cap. 7.5–7.6) | Cobertura de AMO por módulo y grupo; AMO foco cubiertas, RPD y retroalimentaciones de los últimos 7 días | **Admin → Avance** |
| Actividades que cada estudiante debe desarrollar en el turno | Vista **Plan del turno**: por puesto, las AMO foco de cada estudiante (las del turno más las arrastradas, ⚠ críticas), estado del RPD y botón **Abrir** | **Actividades diarias → Plan del turno** |
| Entregable digital en PDF | Carpeta del estudiante, RPD de un turno, avance del grupo, RPD del turno de todo el grupo y carpeta completa del grupo | **Actividades diarias → PDF**, Hoja de vida y Cierre |
| Bloqueos y reglas de oro (cap. 2.5) | Sin cambios: regla de oro y PCS desde el turno 11. Se agrega **aviso** (o bloqueo opcional) si falta R o S en una AMO crítica | **Evaluar** |

## 1b. Actividades diarias y PDF (v1.2.0)

La pantalla se llama **Actividades diarias** (pestaña propia, aparte de Evaluar) y tiene tres vistas:

* **📋 Plan del turno** (vista inicial): los estudiantes del turno agrupados por puesto, con el color del módulo, las actividades del puesto (desplegable) y, por estudiante, cuántas AMO foco tiene, cuántas críticas, cuáles arrastra y si su RPD está completo. **Abrir** lleva a Registrar con ese estudiante; en turnos de evaluación el botón lleva a Evaluar.
* **✍️ Registrar**: el flujo de siempre (C · AMO, D · Tres focos, E · Retroalimentación 1·1·1, F · Reflexión, Resumen).
* **📄 PDF**: descargas por estudiante y de todo el grupo.

| PDF | Contenido | Dónde |
|---|---|---|
| Carpeta del estudiante | Resumen y notas, **ruta de actividades por turno** (puesto y AMO foco de cada uno de sus 29 turnos), cobertura de AMO y Ficha de Avance por módulo, RPD de cada turno de práctica con sus firmas | Actividades diarias → PDF · Hoja de vida · Registrar → Resumen |
| RPD de un turno | Una página lista para firmar | Actividades diarias → PDF · Registrar → Resumen |
| Avance del grupo | Matriz de cobertura de AMO por estudiante y módulo, con colores, y resumen por módulo (≈ 3 páginas por grupo) | Actividades diarias → PDF · Cierre |
| RPD del turno del grupo | Plan del turno (actividades de cada estudiante) y un RPD por estudiante en práctica, una página cada uno | Actividades diarias → PDF · Cierre |
| Carpeta completa del grupo | La carpeta de cada estudiante, con marcadores por estudiante y módulo (≈ 1.000 páginas, 4 MB y 25 segundos con 82 estudiantes y 8 turnos de datos); se prepara con una barra de avance | Actividades diarias → PDF |

Los PDF se calculan siempre desde los eventos registrados hasta la fecha operativa (no se guarda nada aparte) y se pueden filtrar por módulo. Usan reportlab (`requirements.txt`) y la fuente DejaVu Sans Condensed incluida en `assets/fonts/` (licencia libre en `LICENCIA_DejaVu.txt`), de modo que las tildes y los símbolos salen bien en cualquier servidor.

## 2. Reglas implementadas

* **R** (realizada) y **S** (simulada) cuentan como cubiertas. **O** (observada) cuenta solo para dar por cumplido un turno **P1** y no reemplaza a R o S en las críticas. **NP** deja una brecha que pasa al siguiente turno.
* **Turno cumplido:** al menos el 80 % de las AMO foco del turno en R o S (en P1 también O) y todas las críticas del turno en R o S. Si no, queda como **práctica con brecha** (no impide continuar).
* **AMO foco del turno:** las del turno según el manual (P1, P2, bloque A–D de PCS, P de Ejercicios) más las arrastradas que aún no tienen R o S. En el bloque D de PCS, todas las pendientes.
* **Cobertura del módulo** = AMO con R o S ÷ AMO del módulo. Meta antes de evaluar: 100 % en críticas y 90 % en el total.
* **PCS, cuota mínima:** toda AMO con al menos un R o S, las críticas con al menos dos y las situacionales (PCS-08, PCS-20) con una simulación.
* **Antes de evaluar:** si hay AMO críticas sin R o S (o la cuota PCS está incompleta), Evaluar muestra un aviso. Con `bloquea_evaluacion: true` pide excepción de jefatura, igual que la regla de oro.
* **Recomendación sugerida:** *Listo* si cumple las metas y no hay críticos en nivel 0 o 1; *No listo* si faltan dos o más críticas o hay un crítico en 0; en otro caso, *Listo con refuerzo*.

## 3. Qué se edita sin programar

`instrumentos/amo.yaml`:

* `modulos.<M>.amo[]` — cada AMO: `id`, `texto`, `evidencia`, `turnos` (P1, P2, P, E, T1, A–D), `indicadores` (códigos de las pautas), `critico`, `situacional`, `pendiente_pro`.
* `reglas` — **parámetros propuestos en el manual, pendientes de validación**: `cumplimiento_turno_pct` (80), `cobertura_meta_criticas_pct` (100), `cobertura_meta_total_pct` (90), `bloquea_evaluacion` (false).
* `focos` — cantidad de indicadores foco (3) y cuántos críticos (1).

Después de editar: `python -m pytest -q` (valida ids únicos, indicadores existentes y recuentos).

## 4. Datos y envío a Make

Eventos nuevos (todos viajan en la pestaña `eventos`; **no hay que tocar Make ni las pestañas de Sheets**):

| `tipo` | Clave | Contenido |
|---|---|---|
| `amo` | `amo|est|módulo|T{n}|AMO` | `amo`, `estado` (R/S/O/NP; vacío = limpiado), `puesto` |
| `focos` | `focos|est|módulo|T{n}` | indicadores foco del turno |
| `retro` | `retro|est|módulo|T{n}` | `fortaleza`, `mejora`, `compromiso`, `previo`, `chips` |
| `reflexion` | `reflex|est|módulo|T{n}` | `bien`, `costo`, `distinto`, `amo_sin_dominar`, `apoyo`, `confianza` |
| `ficha_reco` | `fichareco|est|módulo` | `recomendacion` (listo · refuerzo · no_listo), `tareas` |
| `bitacora` | `bitacora|fecha|grupo|instructor` | respuestas de la bitácora y cifras automáticas |

Para ahorrar operaciones de Make, `amo` viaja agrupado como `amo_turno` y `focos`/`retro`/`reflexion`/`ficha_reco` como `rpd_turno` (una fila por fecha y grupo, igual que la asistencia); la restauración los expande sola. Las marcas 3·2·1·0 de los focos usan los mismos eventos `marca` de **Evaluar**, así que se ven en ambas pantallas y cuentan para el logro de práctica y la semaforización.

## 5. Pendientes del manual que afectan a la tablet

* Los procedimientos citados desde el **PRO 17 00 / PRO 17 55** (8 AMO) quedan marcados `pendiente_pro` y se muestran como «procedimiento por confirmar» hasta contar con el texto.
* **Ponderaciones** del Programa 2027 contra el Manual 2025/26 (PCA y PCS +5, Informe −10): la tablet usa las de `escalas.yaml`; falta la decisión de la Unidad Académica.
* **Ejercicio 2** de Ejercicios prácticos sin pauta: EJP-16 queda como evidencia formativa.
* Parámetros de `reglas` (80 %, 100/90 %) y recomendación: propuestas del manual, por validar en la calibración inicial con los instructores.
* Funciones exactas de los puestos AVI, OSR y CBRA (BHS): las AMO de BHS se registran por módulo y el puesto queda anotado en cada marca.
