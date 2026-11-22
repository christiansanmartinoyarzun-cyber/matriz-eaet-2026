# EAET · Propuesta pedagógica de los instrumentos

> Qué cambia en las pautas, por qué, y cómo se mide con un toque en la tablet.
> El detalle de **cada indicador** está en [`INSTRUMENTOS_COMPLETOS.md`](INSTRUMENTOS_COMPLETOS.md) (generado desde los YAML que usa la app).

---

## 1. Resumen

1. **Una sola escala técnica de 4 niveles de autonomía** (3·2·1·0) para los 6 módulos, en lugar de tres escalas distintas.
2. **Indicadores observables y separados por tipo** (procedimiento, conocimiento, análisis de imagen, registro, comunicación, decisión), con **criterios de nivel** que el instructor ve al evaluar → mayor confiabilidad entre instructores.
3. **Indicadores críticos de seguridad** (⚠): un error en ellos no se compensa con el resto (la nota queda topada en 3,9).
4. **Pauta conductual nueva** (Logrado · En desarrollo · No logrado) por turno, con comentarios predefinidos, que el sistema acumula y traduce solo al **Anexo B** oficial (14 conductas + asistencia + atrasos). Las actitudes dejan de evaluarse dentro de las pautas técnicas (hoy se cuentan dos veces).
5. **Resultado inmediato:** nota, fortalezas y aspectos a reforzar al cerrar la evaluación, sin planilla ni cálculo manual.

---

## 2. Diagnóstico de las pautas actuales

| Pauta (archivo) | Equivale a | Descriptores | Puntaje | Escala |
|---|---|---|---|---|
| «Módulo II» · Personas y vehículos | Evaluación N.º 3 | 12 | 24 | L / ML / NL (2·1·0) |
| «Módulo III» · Carga | Evaluación N.º 4 | 11 | 44 | D / C / B / DF / I (4·3·2·1·0) |
| «Módulo IV» · Equipaje de bodega | Evaluación N.º 5 | 15 | 30 | L / ML / NL (2·1·0) |
| «Módulo V» · Pasajeros y equipaje de mano (PCS) | Evaluación N.º 6 | 20 | 80 | D / C / B / DF / I (4·3·2·1·0) |
| «Módulo VI» · Ejercicios prácticos | Evaluación N.º 7 | 14 | 56 | D / C / B / DF / I (4·3·2·1·0) |
| «Módulo I» · Control y monitoreo | Evaluación N.º 2 | — | — | **No fue entregada** (instrumento en borrador) |

**Problemas detectados**

| # | Hallazgo | Consecuencia | Qué hace el rediseño |
|---|---|---|---|
| 1 | **Dos escalas incompatibles** (3 niveles vs 5 niveles) con puntajes máximos distintos (24, 30, 44, 56, 80) | Un mismo desempeño «aprobado» pesa distinto según el módulo; la nota no es comparable | Una escala 3·2·1·0 y la nota se calcula por **porcentaje de logro** (equivalencia histórica documentada en `escalas.yaml`) |
| 2 | **Descriptores que mezclan constructos** (saber, hacer, actitud) | No está claro qué se está midiendo ni cómo retroalimentar | Cada indicador tiene **un solo tipo** y **una sola conducta observable** |
| 3 | **Actitudes dentro de las pautas técnicas** («Demuestra buen trato», «proactividad», «cortesía») | Se evalúan dos veces (técnica y conductual) | Se **migran** a la pauta conductual (D2, D3, D5); trazabilidad registrada |
| 4 | **Todos los descriptores pesan igual**, aunque un paso omitido comprometa la seguridad | Se puede aprobar fallando en lo esencial | **Indicadores críticos** (peso ×2 y tope de nota 3,9) |
| 5 | **Descriptores duplicados o compuestos** (p. ej. en PCS, armas/gases de defensa aparecen dos veces; el detector manual y la revisión física comparten ítems) | Se castiga o premia dos veces; difícil de calificar | Se **fusionan o separan por contexto** (ver §7) |
| 6 | **Descriptores casi totalmente orales** («Explica…») en Carga | No evidencia el desempeño real | Nota de diseño: evaluar sobre **documentos y casos reales o simulados** |
| 7 | **Sin indicadores situacionales** (hechos que pueden no ocurrir en el turno) | Se califica en 0 algo que no se presentó | Opción «No se presentó»: se **excluye del cálculo** y queda como pendiente |
| 8 | **Numeración distinta a la del Manual** (la pauta «Módulo II» es la Evaluación N.º 3) y **encabezados desactualizados** («AVSEC 2024», sigla «EEAT») | Confusión al archivar y consolidar | El sistema usa el **N.º del Manual** y nombres oficiales |
| 9 | **Sin criterios de nivel** por descriptor | Dos instructores califican distinto | **Anclas observables** por tipo de indicador, visibles en la pantalla |
| 10 | **Cálculo manual de notas** | Errores y demora | Cálculo automático y reporte inmediato |

---

## 3. Marco de competencias rediseñado

### 3.1 Estructura

```
Módulo (M2…M7)
 └─ Competencia (3 a 7 por módulo)  →  «Resultado esperado» (qué debe poder hacer)
     └─ Indicador observable (9 a 18 por módulo)
         ├─ tipo:       procedimiento · conocimiento · análisis de imagen · registro · comunicación · decisión
         ├─ crítico:    sí / no   (seguridad operacional)
         ├─ situacional: sí / no  (puede no ocurrir en el turno)
         └─ «qué se mira»: la evidencia concreta que justifica el nivel
```

### 3.2 Escala única de autonomía

| Nivel | Nombre | Significado general |
|---|---|---|
| **3** | Logrado | Lo hace completo, correcto y **sin apoyo** |
| **2** | Logrado con apoyo | Lo hace bien con **una ayuda puntual** o una omisión menor que corrige |
| **1** | En desarrollo | Omisiones o errores; **depende del instructor** |
| **0** | No logrado | No lo hace, o lo hace de forma que **compromete la seguridad** |

Cada tipo de indicador tiene sus **anclas** (ejemplo, *procedimiento*): 3 = «ejecuta todos los pasos, en orden, sin ayuda ni omisiones»; 2 = «completo, pero necesitó una ayuda puntual…»; 1 = «omite o altera dos o más pasos o requiere guía constante»; 0 = «no lo ejecuta o compromete la seguridad».
El instructor las abre con **ℹ️ Criterios de cada nivel** sin salir de la pantalla.

### 3.3 Prácticas (formativas) y evaluación (sumativa)

- **Turnos de práctica:** se usa el mismo instrumento; el resultado es *logro provisorio* (sin nota) y alimenta la hoja de vida («Logro en práctica»). Cada indicador muestra el nivel obtenido en la práctica anterior (**«antes: 2»**) para ver la evolución.
- **Turno de evaluación:** se marcan todos los indicadores aplicables y se **cierra** (no se puede cerrar con indicadores sin marcar).
- **Recalificación:** «Nuevo intento»; la política (última nota o mejor nota) es configurable (`reintento` en `escalas.yaml`; hoy: última).

### 3.4 Cálculo de la nota

1. Puntos por indicador = nivel (0–3) × peso (1; **2** si es crítico).
2. Porcentaje de logro = puntos obtenidos / puntos posibles (los indicadores «No se presentó» no cuentan ni en el numerador ni en el denominador).
3. Nota chilena 1,0–7,0 con exigencia *e* (hoy **60 %**, supuesto a confirmar):
   - si logro ≥ *e*:  nota = 4,0 + 3,0 × (logro − *e*) / (1 − *e*)
   - si logro < *e*:  nota = 1,0 + 3,0 × logro / *e*
4. **Regla crítica:** si algún indicador crítico queda en **0**, la nota no puede superar **3,9** (se muestra la nota sin tope y la causa). Un crítico en **1** no topa la nota pero deja una **alerta** en la hoja de vida.
5. Aprobación del módulo: nota ≥ 4,0 (Manual EAET 2026).

*Ejemplo real de la app:* logro 91,2 % → 4,0 + 3,0 × (0,912 − 0,60)/0,40 = **6,3**.

### 3.5 Retroalimentación automática

Al cerrar, el sistema entrega por competencia el % de logro, redacta **Fortalezas** (competencias con logro ≥ 85 %) y **A reforzar** (competencias < 60 %, indicadores críticos en 0 o 1), junto con los comentarios predefinidos («⭐» = destacar) que el instructor haya elegido, y permite **mostrar la nota al estudiante** en pantalla (sin que toque el dispositivo). El mismo texto viaja en el informe de cierre y en la hoja de vida.

---

## 4. Instrumentos por módulo (resumen)

| Módulo | Eval. Manual | Peso | Competencias | Indicadores | Críticos | Situacionales | Estado |
|---|---|---|---|---|---|---|---|
| M2 Fiscalización (control y monitoreo) | 2 | 10 % | 3 | 9 | 4 | 2 | **Borrador** (sin pauta original) |
| M3 Personas y vehículos | 3 | 10 % | 4 | 12 | 7 | 1 | Vigente |
| M4 Carga | 4 | 10 % | 4 | 11 | 2 | 0 | Vigente |
| M5 Equipaje de bodega | 5 | 10 % | 4 | 14 | 5 | 1 | Vigente |
| M6 PCS | 6 | 15 % | 7 | 18 | 9 | 1 | Vigente |
| M7 Ejercicios prácticos (bulto abandonado) | 7 | 10 % | 5 | 15 (14 / 13 según escenario) | 7 | 0 | Vigente |
| Conductual | 8 | 15 % | 5 dimensiones | 14 conductas + asistencia + atrasos | — | — | Nueva |
| Informe EAET | 9 | 20 % | — | lo evalúa el docente del informe (se ingresa en Admin) | — | — | Manual |

### Ítems clave por módulo

**M3 · Personas y vehículos** — control de identidad y acreditación (zonas de la credencial TICA, datos del PAV vs vehículo y conductor, documentos para zona restringida); secuencia completa con detector manual y espejo; ingreso de ambulancias y valores; registro y comunicación con el usuario.

**M4 · Carga** — verificación documental (manifiesto, Anexo H, documentos de mercancías peligrosas) ⚠; ingreso e inspección en bodegas; instalaciones y medios tecnológicos; segregación de MEP incompatibles ⚠.

**M5 · Equipaje de bodega** — nivel 2: decisión aceptar/rechazar ⚠ e interpretación de imágenes ⚠; CBRA y nivel 4: muestreo ETD ⚠ y retiro de MEP ⚠; fiscalización de la protección del equipaje ⚠; documentación y resolución de problemas.

**M6 · PCS** — pórtico y detector manual (Anexo E, comprobar cada alarma ⚠); revisión física: consentimiento previo ⚠, secuencia establecida ⚠, personas en silla de ruedas ⚠; equipaje de mano sin omitir espacios ⚠; normativa de elementos prohibidos y explosivos/IED ⚠; operación de rayos X (reconocer permitidos/prohibidos/peligrosos ⚠); atención al pasajero.

**M7 · Bulto abandonado** — primera respuesta (no tocar, no usar radio cerca ⚠, delimitar ⚠, informar ⚠); búsqueda del propietario; aislamiento, evacuación y control de acceso ⚠; coordinación con K9 y GOPE ⚠; conducción en secuencia y tiempos (indicador nuevo). **Escenarios:** «amenaza confirmada por K9», «descartada» o «ambas» (el estudiante explica la rama no simulada) → no se califican pasos que el escenario no activó.

**M2 · Fiscalización · control y monitoreo (BORRADOR)** — ronda de vigilancia del terminal (T1/T2; el CCTV se eliminó del programa 2027), detección de situaciones anómalas ⚠, comunicación de novedades ⚠, abordaje de personas/vehículos no autorizados ⚠, respuesta a hallazgos ⚠. *Enviar la «Pauta Módulo I» para reemplazarlo; está marcado en pantalla para que no se use con nota sin validar.*

---

## 5. Nueva pauta conductual (Evaluación N.º 8 · 15 %)

### 5.1 Principios

- **Se observa por turno** (no solo al final) y **por excepción**: el instructor marca únicamente lo que ve; al cerrar confirma con **un toque** «sin novedades» y lo no marcado cuenta como *Logrado implícito* con **medio peso** (0,5) para no diluir los hallazgos.
- **Tres niveles simples** en terreno — Logrado (2) · En desarrollo (1) · No logrado (0) — con **comentarios predefinidos** por conducta y nivel (se elige uno, no se escribe).
- El sistema **acumula** y convierte a la escala oficial del **Anexo B del Manual**: Siempre (3) · Frecuente (2) · Ocasionalmente (1) · Nunca (0).
- Se mantienen las **14 conductas del Anexo B** (se agrupan en 5 dimensiones solo para la pantalla).

### 5.2 Dimensiones y conductas

| Dimensión | Conductas (N.º Anexo B) |
|---|---|
| **D1 Presentación e imagen profesional** | B01 Cuida su imagen personal · B09 Proyecta imagen profesional coherente con la identidad AVSEC |
| **D2 Responsabilidad en el puesto** | B03 Se mantiene en el puesto · B04 Realiza correctamente las tareas asignadas · B08 Trabaja con buena disposición y entusiasmo |
| **D3 Convivencia y trabajo en equipo** | B05 Clima positivo con instructores · B06 Clima positivo con compañeros · B10 Trabajo en equipo · B14 Trato cordial y respetuoso |
| **D4 Autorregulación bajo presión** | B07 Controla sus emociones bajo presión · B11 Revisa críticamente su desempeño tras un error |
| **D5 Disposición al aprendizaje** | B02 Esfuerzos por mejorar · B12 Interés por aprender · B13 Acepta sugerencias de los instructores |

### 5.3 Criterio de nivel (ejemplo, B03 «Se mantiene en el puesto asignado»)

| Logrado | En desarrollo | No logrado |
|---|---|---|
| Permanece en el puesto; avisa y pide autorización cuando debe ausentarse | Se ausenta brevemente sin avisar, pero regresa por sí mismo | Abandona el puesto o no regresa al ser requerido |

Comentarios predefinidos (ED): «Se ausenta brevemente sin avisar» · (L): «Permanece en su puesto durante todo el turno». Cada una de las 14 conductas tiene sus tres anclas y sus comentarios (ver `INSTRUMENTOS_COMPLETOS.md`).

### 5.4 Conversión al Anexo B

Para cada conducta, *s* = suma ponderada de puntos / (2 × suma de pesos) (las observaciones explícitas pesan 1; las implícitas, 0,5).

| Anexo B | Criterio | Condición |
|---|---|---|
| 3 | Siempre | s ≥ 0,95 y ningún «No logrado» |
| 2 | Frecuente | s ≥ 0,80 y como máximo 1 «No logrado» |
| 1 | Ocasionalmente | s ≥ 0,60 |
| 0 | Nunca | resto |

**Asistencia y puntualidad (automático desde el control de turnos):** asistencia 100 % = 3 · 99–80 % = 2 · 79 % o menos = 1 · no se presenta = 0; atrasos: ninguno = 3 · 1–4 = 2 · 5–7 = 1 · más de 7 = 0. La ausencia justificada **no** cuenta como asistencia (lectura literal de «100 % obligatorio»; configurable).

**Nota conductual:** puntos obtenidos (14 conductas + asistencia + atrasos, 0–3 cada una) / puntos posibles → misma escala con exigencia 60 %. Es **provisoria** mientras falten componentes y **no exige 4,0 para aprobar el EAET** (Manual).

### 5.5 Incidentes, reconocimientos y observaciones (Hoja de Vida)

- **Incidentes** (12 tipos predefinidos + «Otro»): leve · grave · gravísima. Cada uno se asocia a la conducta afectada (que queda en «No logrado» ese turno). **Gravedad grave o superior → alerta inmediata** por correo.
  Ejemplos: abandona el puesto sin autorización (leve) · usa celular sin autorización (leve) · graba o fotografía instalaciones (grave) · no acata una instrucción (grave) · error operacional que compromete la seguridad (grave) · acoso o discriminación (gravísima) · consumo de sustancias (gravísima).
- **Reconocimientos** (7 tipos + «Otro»): detección destacada, iniciativa, apoyo a compañeros, excelente atención al usuario, resolución destacada, puntualidad y presentación ejemplares, aporte al aprendizaje.
- **Observaciones rápidas:** botones predefinidos *A mejorar*, *Positivas* y *Seguridad* + texto libre opcional.

---

## 6. Hoja de vida digital

Se **reconstruye sola** desde los eventos y se envía a Google Sheets al cierre de cada turno (una fila por estudiante).

| Bloque | Contenido |
|---|---|
| Identidad | Nombre, sección, grupo, avance (turnos cumplidos / 29) |
| Asistencia | % de asistencia, atrasos, ausencias, justificadas |
| Académico | Práctica (logro por módulo), nota por módulo, críticos en alerta o en 0, recalificaciones |
| Conductual | Nota conductual provisoria, conductas por dimensión, observaciones |
| Registro | Incidentes (por gravedad), reconocimientos, observaciones, línea de tiempo |
| Síntesis | **Nota final proyectada** (sobre el peso ya evaluado y con pendientes listados) y **semáforo** |

**Semáforo (reglas en `escalas.yaml`):**

| Color | Se activa con cualquiera de… |
|---|---|
| 🔴 Rojo | incidente grave o gravísimo · evaluación reprobada · 5 o más atrasos · 2 o más ausencias injustificadas |
| 🟡 Amarillo | 2 o más atrasos · 1 ausencia injustificada · algún incidente leve · crítico en «En desarrollo» · conducta con equivalencia ≤ 1 · logro de práctica < 50 % |
| 🟢 Verde | ninguna de las anteriores |

---

## 7. Trazabilidad con las pautas originales

Cada descriptor de las 5 pautas está **conservado, fusionado o migrado**, y cada indicador conserva su `origen` (p. ej. `P4-9`). Una prueba automática falla si queda algún descriptor sin destino.

| Decisión | Detalle |
|---|---|
| Reformulado | P2-11 «Demuestra buen trato» → indicador procedimental de comunicación (M3.4.2); el trato general queda en D3 |
| Migrado a conductual | P4-15 «proactividad» → D2/D5 · P5-20 (trato) → D3 (B14) |
| Fusionado | P5-12 y P5-16 (armas / gases de defensa) → M6.5.1 |
| Separado por contexto | P5-5 y P5-9 (repetidos) → detector manual (M6.2) y revisión física (M6.3) |
| Nuevo | M7.5.1 «secuencia y tiempos del procedimiento» (antes implícito en descriptores generales) |
| Sugerencia | Carga (M4): evaluar M4.1.1, M4.1.3 y M4.4.2 sobre documentos y casos reales o simulados, no solo por pregunta oral |

---

## 8. Supuestos y puntos a validar por la Unidad Académica

1. **Exigencia 60 %** para la escala de notas (las pautas no la declaran). Cambia en una línea de `escalas.yaml`.
2. **Pauta del Módulo I** (Control y monitoreo): enviar el documento para reemplazar el borrador.
3. **Indicadores críticos:** revisar la lista (⚠) con jefatura de instrucción; el tope 3,9 y el peso ×2 son configurables.
4. **Conductual:** umbrales de equivalencia al Anexo B (0,95 / 0,80 / 0,60) y peso 0,5 del «sin novedades» son propuestas de calibración.
5. **Asistencia justificada:** hoy no cuenta como asistida; si el Manual la considera válida, se cambia `justificada_cuenta_como_asistencia`.
6. **Recalificación:** política «última nota» (alternativa: «mejor nota»).
7. **Informe EAET (20 %)** lo evalúa otro docente; se ingresa a mano en Admin.

## 9. Implementación sugerida

1. **Semana 0:** validar este documento y los supuestos con la jefatura.
2. **Turnos 1–3 (familiarización, sin nota):** capacitar a los instructores en la app y calibrar la pauta conductual con casos reales.
3. **Primera práctica de cada módulo:** *calibración entre instructores*: dos instructores califican el mismo desempeño y comparan niveles; ajustar anclas en el YAML si hay discrepancias.
4. **Primeras evaluaciones:** revisar el reporte inmediato y el correo de cierre; afinar umbrales.
5. **Mitad del EAET:** revisión de datos (distribución de notas, críticos más fallados) para mejorar las prácticas.
