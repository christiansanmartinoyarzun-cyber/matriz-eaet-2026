# Guía Make · Escenario «EAET Tablet»

Captura lo que registra la tablet (evaluaciones, incidentes, cierre de turno, respaldos) y lo convierte en:
**filas en Google Sheets** (registro y respaldo), **hoja de vida por estudiante** y **correos** (informe de cierre y alertas).
Con el blueprint incluido el montaje toma **~15 min**; a mano, 40–60 min.

```
Webhook «EAET Tablet» ──▶ [Filtro: clave válida] ──▶ Router
                                                      ├─ A  tipo = cierre_turno ................ Gmail: informe de cierre
                                                      ├─ B  tipo = cierre_turno | respaldo ..... Sheets «eventos»      (1 llamada, TODAS las filas)
                                                      ├─ C  tipo = cierre_turno ................ Sheets «hoja_vida»    (1 llamada)
                                                      ├─ D  tipo = evaluacion_final ............ Sheets «evaluaciones» + «eventos»
                                                      └─ E  tipo = incidente ................... Sheets «incidentes» + «eventos» ──▶ (alerta=SI) Gmail
```

**Cómo viajan los datos (por qué gasta pocas operaciones).** La app arma las filas y las envía como *matrices JSON en
texto*: `v_eventos`, `v_evaluaciones`, `v_incidentes`, `v_hoja_vida`. Make las entrega tal cual a la API de Google Sheets
(`values:append`, `valueInputOption=RAW`): **una sola operación por pestaña**, sin Iterators ni «Add a Row» fila a fila.

Archivos de esta carpeta:

| Archivo | Para qué |
|---|---|
| `blueprint_eaet_tablet.json` | **Escenario completo importable** (webhook, filtro, router, 6 llamadas a Sheets, 2 correos) |
| `blueprint_setup_hoja.json` | Escenario de **una sola ejecución** que escribe las fórmulas de `hoja_vida_actual` y `ficha` y limpia filas de prueba |
| `plantillas_sheets/*.csv` | Encabezados exactos de las 4 pestañas de datos |
| `payload_estructura_completa.json` | Para que el webhook «aprenda» todos los campos (una sola vez) |
| `payload_ejemplo_*.json` | Ejemplos reales de cada envío (para probar) |

> **Importante:** el orden de las columnas de cada matriz **coincide con los encabezados de las pestañas**. No los cambies.

---

## Camino rápido (con el blueprint)

1. **Libro de Google Sheets:** Paso 1 (4 pestañas con sus encabezados). Copia el **ID del libro** (el texto largo de la URL, entre `/d/` y `/edit`).
2. **Blueprint con tus datos:**
   ```bash
   python scripts/generar_blueprint_make.py --libro <ID_DEL_LIBRO> --google <ID_CONEXION_GOOGLE> --gmail <ID_CONEXION_GMAIL> --salida mi_blueprint.json
   ```
   Los IDs de conexión salen de *Make → Credentials*. Si no los tienes, omite `--google/--gmail`: al importar eliges las conexiones a mano.
3. **Importar:** Make → *Create a new scenario* → menú **⋯ → Import Blueprint** → `mi_blueprint.json` (o `blueprint_eaet_tablet.json` y reemplazas `ID_DEL_LIBRO_DE_GOOGLE_SHEETS` en la URL de los 6 módulos de Sheets).
4. **Webhook:** abre el primer módulo → *Create a webhook* → nombre `EAET Tablet` → *Save*. Copia la URL (Paso 6). Para que Make conozca los campos: *Detect new values* y, en esos segundos, envía:
   ```bash
   curl -X POST "<URL_DEL_WEBHOOK>" -H "Content-Type: application/json" --data @make/payload_estructura_completa.json
   ```
   (la clave de ese archivo es falsa a propósito: el filtro la descarta, no se escribe ni se envía nada).
5. **Tu clave:** clic en la línea Webhook → Router (filtro **«Clave válida»**) → reemplaza **`CAMBIAR_CLAVE`** por una clave larga y única (≥ 32 caracteres). Esa misma clave va en `WEBHOOK_CLAVE` de la app.
6. **Correos:** abre los dos módulos Gmail y comprueba que *Content* trae `informe_html` (módulo 3) y `alerta_html` (módulo 10). Si aparece vacío, mapéalo con el panel de variables.
7. **Ajustes (Paso 5)** y **guardar**. No actives el escenario hasta haber puesto la clave (paso 5).
8. **Hoja de vida automática (Paso 8):** importa `blueprint_setup_hoja.json` en un escenario nuevo → *Run once* → bórralo.
9. **Pruebas (Paso 7)** y activar el escenario.

> Verificado de punta a punta el 30-oct-2026 con envíos de prueba: las 5 rutas escriben en las pestañas correctas y los 3 tipos de correo salen.

---

## Paso 1 · Google Sheets (el «registro de verdad»)

1. Crea un libro: **«EAET Tablet · Registro»** (¡hazlo en una cuenta institucional con acceso controlado!).
2. Crea 4 pestañas con **estos nombres exactos** e importa los encabezados de cada CSV
   (*Archivo → Importar → Subir → «Reemplazar hoja actual»*, o pega la fila 1):

| Pestaña | CSV | Columnas | Qué guarda |
|---|---|---|---|
| `eventos` | `eventos.csv` | 11 | Historial completo (respaldo y base para restaurar) |
| `evaluaciones` | `evaluaciones.csv` | 12 | Una fila por evaluación cerrada (nota, %, críticos, comentarios) |
| `incidentes` | `incidentes.csv` | 9 | Una fila por incidente (con gravedad) |
| `hoja_vida` | `hoja_vida.csv` | 27 | Foto de cada estudiante al cierre de cada turno |

3. Fila 1 de cada pestaña: **congelar** (*Ver → Congelar → 1 fila*).
4. **Comparte el libro** con la cuenta con la que conectaste Google en Make (rol *Editor*).

> Las filas se escriben con `valueInputOption=RAW`: Sheets **no** convierte fechas ni recorta textos, no hace falta dar formato a las columnas.
> ⚠ Una celda de Sheets admite 50.000 caracteres. La app **trocea** automáticamente las filas grandes (máx. ~40.000).

---

## Paso 2 · Webhook y estructura de datos

1. Make → **Create a new scenario** → nombre **«EAET Tablet»**.
2. Primer módulo: **Webhooks → Custom webhook** → *Add* → nombre `EAET Tablet` → *Save*. **Copia la URL** (Paso 6).
3. Pulsa **Detect new values** (o *Redetermine data structure*) y envía `payload_estructura_completa.json` con `curl` (ver arriba). Make detecta los 21 campos de todos los tipos de envío. *Save*.

---

## Paso 3 · Filtro de seguridad

Haz clic en la **línea** entre el webhook y el router → *Set up a filter*:

- Label: `Clave válida`
- Condition: `clave` · *Text operators → Equal to* · valor = **la misma clave** que pondrás en `WEBHOOK_CLAVE` (larga y única, p. ej. 32 caracteres).

Sin clave correcta, el escenario termina y no se consume ninguna operación posterior.

---

## Paso 4 · Router y rutas (solo si NO usas el blueprint)

Agrega un **Router** después del filtro. Crea las 5 rutas (clic en la línea de cada ruta → *Set up a filter*).

**Las rutas B, C, D y E usan el mismo módulo:** *Google Sheets → **Make an API Call*** con

| Campo | Valor |
|---|---|
| Connection | tu cuenta de Google |
| URL | `/spreadsheets/<ID_DEL_LIBRO>/values/<pestaña>:append` ← **sin `/v4`** (el módulo ya lo antepone) |
| Method | `POST` |
| Query String | `valueInputOption` = `RAW` · `insertDataOption` = `INSERT_ROWS` |
| Body | `{"majorDimension":"ROWS","values":{{1.v_xxx}}}` (`v_xxx` según la ruta) |

### Ruta A · Correo del informe de cierre
- **Filtro:** `tipo` *Equal to* `cierre_turno`
- **Módulo:** Gmail → **Send an Email**
  - To: `{{split(1.destinatarios; ",")}}`  *(activa «Map» en el campo; `1` = número del módulo webhook)*
  - Subject: `asunto` · Body type: **Raw HTML** · Content: `informe_html`

> El informe (asistencia, evaluaciones del turno, incidentes, reconocimientos, KPIs) llega al instante, aunque Sheets falle.

### Ruta B · Historial de eventos (cierre y respaldo)
- **Filtro:** (`tipo` *Equal to* `cierre_turno` **AND** `v_eventos` *Exists*) **OR** (`tipo` *Equal to* `respaldo` **AND** `v_eventos` *Exists*)
- **Módulo:** Make an API Call → pestaña `eventos`, Body con `{{1.v_eventos}}`

### Ruta C · Hoja de vida por estudiante
- **Filtro:** `tipo` *Equal to* `cierre_turno` **AND** `v_hoja_vida` *Exists*
- **Módulo:** Make an API Call → pestaña `hoja_vida`, Body con `{{1.v_hoja_vida}}`

### Ruta D · Evaluación cerrada (llega al instante)
- **Filtro:** `tipo` *Equal to* `evaluacion_final` **AND** `v_evaluaciones` *Exists*
- **D1:** Make an API Call → pestaña `evaluaciones`, Body con `{{1.v_evaluaciones}}`
- **D2:** Make an API Call → pestaña `eventos`, Body con `{{1.v_eventos}}`

### Ruta E · Incidente (llega al instante, con alerta)
- **Filtro:** `tipo` *Equal to* `incidente` **AND** `v_incidentes` *Exists*
- **E1:** Make an API Call → pestaña `incidentes`, Body con `{{1.v_incidentes}}`
- **E2:** Make an API Call → pestaña `eventos`, Body con `{{1.v_eventos}}`
- **E3:** (filtro en la línea: `alerta` *Equal to* `SI`) Gmail → **Send an Email**
  - To: `{{split(1.destinatarios; ",")}}` · Subject: `alerta_asunto` · Body type: Raw HTML · Content: `alerta_html`

> La app marca `alerta = SI` para incidentes **grave o gravísima** (configurable en `instrumentos/conductual.yaml`).

### Tipos que no necesitan ruta
`prueba` (botón «Enviar evento de prueba» de Admin) llega, pasa el filtro de clave y termina sin hacer nada: sirve para verificar la conexión.

> **Límite de Google:** ~60 escrituras por minuto por usuario. Con una llamada por pestaña (cientos de filas en un solo `append`) no hay riesgo.

---

## Paso 5 · Ajustes del escenario (no te los saltes)

*Scenario settings* (engranaje inferior):

- **Scheduling:** *Immediately* (los webhooks se procesan al llegar).
- **Process data in order (sequential):** **No**. Con *Sí*, una sola ejecución fallida y guardada bloquea toda la cola: Make deja de procesar envíos nuevos hasta que resuelvas esa ejecución a mano. Como la app solo *agrega* filas (`append`) y cada lote es independiente, el orden no importa y no hay riesgo de choques.
- **Store incomplete executions:** **Sí** (si algo falla, queda guardado y puedes reintentarlo desde *Incomplete executions*).
- **Notifications:** deja activadas las de error en tu correo.
- Activa el escenario (interruptor *ON*, abajo a la izquierda).

> El webhook responde «Accepted» apenas recibe los datos; por eso la app no se queda esperando a Sheets. La contrapartida: si Sheets falla después, la app ya marcó el lote como enviado. Para eso existen las *Incomplete executions* y, en la app, **Admin → Respaldo → Reenviar todo el historial**.

---

## Paso 6 · Conectar la app

En Streamlit Cloud → *Settings → Secrets* (o `.streamlit/secrets.toml` local):

```toml
PIN = "un-pin-de-6-digitos"
INSTRUCTORES = ["Instructor 1", "Instructor 2"]
WEBHOOK_URL   = "https://hook.us2.make.com/XXXXXXXXXXXXXXXXXXXXXXXX"   # Paso 2
WEBHOOK_CLAVE = "la-misma-clave-del-filtro"                           # Paso 3
CORREOS_CIERRE = "coordinacion@tu-institucion.cl,jefatura@tu-institucion.cl"
AUTO_RESPALDO_MIN = 60
RESTAURAR_URL = ""    # se completa en el Paso 9
```

---

## Paso 7 · Pruebas (hazlas con un libro de PRUEBAS, no con el real)

1. **Conexión:** app → **Admin → Conexión → Enviar evento de prueba**. En Make (*History*) debe aparecer una ejecución **sin errores** (termina en el filtro/router).
2. **Evaluación:** en la app, cierra una evaluación → aparece **1 fila en `evaluaciones`** y **1 en `eventos`** en pocos segundos.
3. **Incidente grave:** registra uno → fila en `incidentes` + **correo de alerta**.
4. **Cierre:** pestaña **Cierre → Cerrar turno y enviar** → llega el **correo con el informe**, se llena `eventos` y `hoja_vida` (una fila por estudiante del turno).
5. **Sin la app (opcional):** prueba el escenario con un JSON de ejemplo (edita `clave` en el archivo para que coincida con la tuya y `destinatarios` con tu correo):

```bash
curl -X POST "https://hook.us2.make.com/XXXX" \
     -H "Content-Type: application/json" \
     --data @make/payload_ejemplo_cierre_turno.json
```

> Los ejemplos usan estudiantes **ficticios** («ESTUDIANTE EJEMPLO UNO…»). Antes de pasar a producción, vacía las filas de prueba (basta con `blueprint_setup_hoja.json`, que también limpia los datos).

---

## Paso 8 · Hoja de vida automática de cada estudiante (en Google Sheets)

La pestaña `hoja_vida` acumula una «foto» por estudiante y turno. Con 2 pestañas más tienes la ficha viva:
`hoja_vida_actual` (última foto de cada estudiante) y `ficha` (datos del estudiante elegido en `B1` + historial turno a turno).

**Forma automática:** importa `blueprint_setup_hoja.json` en un escenario nuevo, elige tu conexión de Google, *Run once* y bórralo.
Escribe las fórmulas como fórmulas **nativas** de Google (y vacía las filas de prueba de las 4 pestañas de datos).

> No las pegues vía `.xlsx`: al importar un Excel, Google no entiende `SORTN` ni los rangos abiertos (`A2:AA`) y muestra `#NAME?`/`#ERROR!`.
>
> **Usa columnas completas (`hoja_vida!A:AA`), no rangos como `A2:AA`.** El módulo de Make agrega filas con `INSERT_ROWS`; si `hoja_vida` solo tiene el encabezado, la primera inserción cae en la fila 2 y Sheets desplaza `A2:AA` a `A5:AA`: las filas anteriores quedan fuera del cálculo y `hoja_vida_actual` se ve vacía. (Se detectó en la prueba de punta a punta.) Las columnas completas no se desplazan.

**Forma manual (equivalente):**

**8.1 · `hoja_vida_actual`** — copia la fila 1 de `hoja_vida` y en `A2` escribe:

```
=IFERROR(SORTN(SORT(FILTER(hoja_vida!A:AA;hoja_vida!C:C<>"";ROW(hoja_vida!C:C)>1);FILTER(ROW(hoja_vida!C:C);hoja_vida!C:C<>"";ROW(hoja_vida!C:C)>1);FALSE);9^9;2;3;TRUE);"")
```
*(ordena de la fila más reciente a la más antigua y deja la primera aparición de cada `estudiante_id`; si tu hoja usa coma como separador, reemplaza `;` por `,`.)*

**8.2 · `ficha`** — ficha imprimible de un estudiante
- `B1`: menú desplegable (*Datos → Validación → Lista de un intervalo* → `hoja_vida_actual!C2:C`).
- `A4:A30`: nombres de los 27 campos (los mismos de la fila 1 de `hoja_vida`).
- `B4` (y arrastra hasta B30):
```
=IFERROR(INDEX(hoja_vida_actual!$A:$AA;MATCH($B$1;hoja_vida_actual!$C:$C;0);MATCH($A4;hoja_vida_actual!$A$1:$AA$1;0));"")
```
- `A34`: `=ARRAYFORMULA(hoja_vida!A1:AA1)` (encabezados) · `A35`: `=IFERROR(FILTER(hoja_vida!A:AA;hoja_vida!C:C=$B$1;ROW(hoja_vida!C:C)>1);"Sin registros todavía")` → **historial turno a turno**.

**8.3 · Semáforo visual:** en `hoja_vida_actual`, columna `semaforo` → *Formato → Formato condicional* → «El texto es exactamente» `rojo` (fondo rojo), `amarillo`, `verde`.

**8.4 · Detalle fino** (incidentes, comentarios de cada evaluación): se obtiene de las pestañas `incidentes` y `evaluaciones` filtrando por `estudiante_id`; la app muestra todo ello en **Hoja de vida → Línea de tiempo** y exporta la **Ficha (HTML)** por estudiante.

---

## Paso 9 · Restauración si la app se reinicia (Streamlit Cloud borra su disco)

1. En Sheets: *Archivo → Compartir → Publicar en la web* → elige la pestaña **`eventos`** y el formato **CSV** → *Publicar* → copia el enlace.
2. Pégalo en `RESTAURAR_URL`.
3. Al arrancar con la base vacía, la app **se reconstruye sola** (asistencia, marcas, evaluaciones, conducta, incidentes). Es idempotente.

> ⚠ **Privacidad:** el enlace publicado es público para quien lo tenga y `payload_json` incluye textos de observaciones e incidentes (con `estudiante_id`, no nombres). Si no quieres publicar nada, deja `RESTAURAR_URL` vacío y restaura manualmente: *Admin → Respaldo → Restaurar desde el archivo* (sube el CSV descargado de la pestaña `eventos`). Con `AUTO_RESPALDO_MIN` el riesgo de perder datos es de ≤ 1 hora.

---

## Operaciones de Make (estimación)

Cada ejecución de módulo cuenta como 1 operación (el disparador del webhook también); el Router y los filtros no cuentan.

| Evento | Operaciones |
|---|---|
| Cierre de turno (Webhook + Gmail + `eventos` + `hoja_vida`) | **4** |
| Evaluación cerrada (Webhook + `evaluaciones` + `eventos`) | **3** |
| Incidente con alerta (Webhook + `incidentes` + `eventos` + Gmail) | **4** (3 sin alerta) |
| Respaldo automático (Webhook + `eventos`) | **2** cada uno |
| **Turno completo (10 evaluaciones + 1 incidente + cierre + 4 respaldos)** | **≈ 46** |
| **EAET completo (58 turnos)** | **≈ 2.700** |

*Estimación con datos de demostración; varía según cuántas evaluaciones e incidentes se registren.*
Plan gratuito de Make: 1.000 operaciones al mes → insuficiente. Un plan de 10.000/mes cabe con holgura (≈ 1.400/mes en el ritmo de dos meses). Verifica los límites vigentes de tu plan.

---

## Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| La app dice «Make conectado» pero no llegan filas | Filtro de clave distinto (o sigue `CAMBIAR_CLAVE`) | Copiar la clave exacta (sin espacios) a `WEBHOOK_CLAVE` y al filtro |
| Sheets devuelve una **página HTML «Page Not Found»** | La URL del módulo repite `/v4` (Make ya lo antepone) | Usar `/spreadsheets/<ID>/values/<pestaña>:append` |
| Error `403`/`404` de la API de Sheets (en JSON) | El libro no está compartido con la cuenta de la conexión Google | Compartirlo como *Editor* con esa cuenta |
| El correo llega sin cuerpo | *Content* vacío en el módulo Gmail | Mapear `informe_html` / `alerta_html` en *Content* |
| El correo llega con HTML en texto plano | *Body type* en texto | Cambiar a **Raw HTML** en el módulo Gmail |
| `To` del correo da error | Se mapeó un texto en lugar de una lista | Usar `{{split(1.destinatarios; ",")}}` con *Map* activado |
| Error «exceeds the limit of 50000 characters» | Fila muy grande (versión antigua de la app) | Actualizar la app (troceo automático) |
| Faltan filas en `eventos` tras una falla | La app marcó como enviado lo que Make aceptó | Admin → Recuperación → **Reenviar todo** (puede duplicar filas; es seguro) |
| `#NAME?` / `#ERROR!` en `hoja_vida_actual` o `ficha` | Fórmulas pegadas desde un `.xlsx` | Usar `blueprint_setup_hoja.json` o escribir las fórmulas del Paso 8 |
| `hoja_vida_actual` / `ficha` quedan **vacías** aunque `hoja_vida` tiene filas | La fórmula usa `A2:AA`; el `INSERT_ROWS` de Make la desplazó a `A5:AA`… (verifícalo con `=FORMULATEXT(A2)`) | Reescribir las fórmulas con columnas completas (`A:AA`) como en el Paso 8, o volver a ejecutar `blueprint_setup_hoja.json` |
| Make avisa «not processing new executions… incomplete executions» y no entran filas nuevas | *Process data in order* está en **Sí** y hay una ejecución incompleta pendiente | Ajustes del escenario → *Process data in order* = **No**; luego resolver o descartar la ejecución en *Incomplete executions* |
| La app no restaura tras reiniciar | `RESTAURAR_URL` vacía o apunta a otra pestaña | Publicar la pestaña `eventos` como **CSV** |

---

## Checklist final

- [ ] Libro con 4 pestañas y encabezados exactos, compartido con la cuenta de Make
- [ ] Escenario importado; webhook con los 21 campos detectados
- [ ] Filtro «Clave válida» con **tu** clave (no `CAMBIAR_CLAVE`)
- [ ] Gmail con *Content* mapeado (módulos 3 y 10)
- [ ] Escenario *Immediately* + *Process data in order = No* + *Store incomplete executions = Sí* + escenario **ON**
- [ ] Secrets de la app completos (`WEBHOOK_URL`, `WEBHOOK_CLAVE`, `CORREOS_CIERRE`)
- [ ] `blueprint_setup_hoja.json` ejecutado (fórmulas listas, filas de prueba vacías)
- [ ] Cuatro pruebas del Paso 7 exitosas
- [ ] `RESTAURAR_URL` configurada (o restauración manual acordada)
- [ ] Plan de Make con suficientes operaciones
