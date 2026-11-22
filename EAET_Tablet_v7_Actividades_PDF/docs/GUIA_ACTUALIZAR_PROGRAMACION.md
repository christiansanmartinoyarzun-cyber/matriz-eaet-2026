# Guía · cómo cambia el plan cuando cambia el Excel

El plan de la tablet (`data/plan.json`) **no se edita a mano**: sale del Excel de programación.
Si hay bajas, cambios de fecha, de aforos o de puestos, se corrige el Excel y se vuelve a importar.

## 1. Probar el Excel nuevo (sin tocar nada en uso)
En la app → **Admin → 📑 Programación** → «Probar un Excel nuevo». Sube el `.xlsx` y revisa las 15 comprobaciones.
Si alguna falla, el detalle dice qué estudiante, turno y puesto incumple la regla. No se genera plan hasta que todo cumpla.

## 2. Generar el plan nuevo
```bash
python scripts/importar_excel_programacion.py RUTA/PROGRAMACION_EAET_2027_FINAL.xlsx --previo data/plan.json
```
- `--previo` conserva el identificador de cada estudiante que ya existía (las evaluaciones, asistencia y hoja de vida ya registradas
  siguen apuntando a la misma persona aunque cambie el orden de la lista). Quien entra nuevo recibe el siguiente número libre.
- Si una regla falla, el script termina con error y **no escribe** el plan. El informe queda en `docs/VERIFICACION_PLAN.md`.
- Copia el Excel a `data/fuente/` para que el repositorio guarde la fuente exacta (huella en Admin → Programación).

## 3. Publicar
Reemplazar `data/plan.json` (y el Excel de `data/fuente/`) en el repositorio. Streamlit reinicia la app sola.
**Antes**, en Admin → Respaldo → «Enviar respaldo completo ahora»: un reinicio borra lo que aún no esté en Make.

## Qué lee el importador del Excel
| Hoja | Para qué |
|---|---|
| G1 / G2 LISTAS DIARIAS | Fuente principal: estudiante, sección, módulo, **puesto 08:00–16:00 y 16:00–20:00**, marca `[E]` de evaluación, fecha del turno |
| PANORAMA · GRUPO 1 / 2 | Contraste celda por celda (módulo, evaluación, orden de visita, puestos) y colores de cada módulo |
| RESUMEN · INSTRUCTORES | Estructura por módulo, aforos, instructores por día y topes por puesto |
Nunca lee ni escribe RUT.

## Reglas que verifica
Estructura por estudiante (Fam. 1 · FIS/PCA/Carga/BHS 2P+1E · Ejercicios 1P+1E · PCS 13P+1E) · **regla de oro** por grupo ·
PCS evaluable desde su turno n.º 11 · aforo por módulo y turno · tope por puesto y franja (PCS máx. por terminal) · rotación de las 16:00 ·
calendario (29 turnos, fechas crecientes, grupos en días distintos) · sin CCTV · sin RUT · coincidencia entre hojas.
