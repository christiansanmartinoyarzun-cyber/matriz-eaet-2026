# Matriz EAET 2026 · Administración del Recurso Humano en Terreno

Aplicación web que **genera automáticamente** la matriz de puestos del Entrenamiento en Terreno AVSEC (EAET),
organizando a cada estudiante según el Manual EAET.

## Reglas que aplica

- **Régimen de turnos** día–día / libre–libre (los dos grupos alternan), turno de día 08:00–20:00.
- **29 turnos** por grupo, del 05-ene al 03-mar 2026 (fechas configurables).
- **Familiarización** en el turno 1 para todos.
- **Rotación de puestos** por cuadrado latino (los estudiantes se reparten parejo entre los puestos de cada módulo).
- La **última clase de cada módulo es evaluación (PRUEBA)**, y ninguna prueba se rinde hasta que **todo el grupo**
  completó las clases prácticas previas de ese módulo (bloqueo estricto de grupo).

## Módulos

| Módulo | Prácticas | Evaluación | Rota entre puestos | Puestos |
|---|---|---|---|---|
| Familiarización U.A. | 1 | — | No | único |
| Pasajeros y equipaje de mano | 13 | 1 | Sí (AM/PM) | Nac. Oriente/Poniente, Internacional, Transbordo, Prov. Oriente/Poniente |
| Control y monitoreo | 2 | 1 | Sí | FISCA T1, FISCA T2 |
| Inspección de personas y vehículos | 2 | 1 | Sí | PCA 1, PCA 4, PCA 5 |
| Carga | 2 | 1 | No | CARGA |
| Equipaje de bodega (BHS) | 2 | 1 | Sí | Nivel 2, Oversize, CBRA T1, CBRA Pon. T2, AVI T2, OSR T2 |
| Ejercicios prácticos | 1 | 1 | No | Ejercicios prácticos |

## Uso

Abrir `index.html` (o la URL publicada). Botones:

- **Generar matriz** – recalcula.
- **Exportar a Excel** – descarga `Matriz_EAET_2026.xlsx` con una hoja por grupo.
- **Imprimir** – versión imprimible.
- **Cargar otra nómina (.xlsx)** – reemplaza la lista de estudiantes usando un archivo con la hoja `GRUPOS EAET`
  (mismo formato que `PUESTOS DE TRABAJO EAET.xlsx`).

## Archivos

- `index.html` – interfaz.
- `scheduler.js` – lógica de rotación y bloqueo de evaluaciones (aquí se editan módulos y puestos).
- `roster.js` – nómina embebida.
