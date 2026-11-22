# Verificación del plan importado desde el Excel

**15 comprobaciones · 0 con error · 0 aviso(s).**

| Comprobación | Resultado | Detalle |
|---|---|---|
| Lectura de las listas diarias | ✔ CUMPLE | 168 estudiantes · 4872 filas |
| Cantidad de estudiantes y por sección (RESUMEN, PANORAMA, GRUPO y listas coinciden) | ✔ CUMPLE | G1: 82 · G2: 86 |
| Nombres únicos entre ambos grupos (sin duplicados) | ✔ CUMPLE | 168 nombres distintos |
| El archivo no contiene RUT | ✔ CUMPLE | ningún RUT en el Excel |
| Calendario: 29 turnos por grupo, fechas crecientes, coinciden con GRUPO, y los grupos no comparten día | ✔ CUMPLE | G1 04-01-2027 → 01-03-2027 · G2 05-01-2027 → 02-03-2027 |
| Estructura por estudiante: Fam. 1 · FIS/PCA/CAR/BHS 2P+1E · EJ 1P+1E · PCS 13P+1E | ✔ CUMPLE | todos los estudiantes cumplen |
| Regla de oro: la última práctica de cada módulo es anterior a la primera evaluación (por grupo) | ✔ CUMPLE | FIS, PCA, CAR, BHS y EJ en ambos grupos |
| PCS: ningún estudiante se evalúa antes de su turno PCS n.º 11 | ✔ CUMPLE | cumple en los 168 |
| Aforo por módulo y turno (no supera el aforo de cada grupo) | ✔ CUMPLE | máximos: G1 FIS 10/PCA 10/CAR 10/BHS 10/EJ 6/PCS 42 · G2 FIS 10/PCA 10/CAR 10/BHS 10/EJ 7/PCS 44 |
| Tope por puesto y franja (08–16 / 16–20) y máximo de PCS por terminal | ✔ CUMPLE | dentro de los topes de INSTRUCTORES |
| Rotación de las 16:00: PCA y BHS rotan, FIS cambia de terminal, BHS/PCS no cambian de terminal, CAR/EJ no rotan | ✔ CUMPLE | cumple en todos los turnos |
| No hay puestos CCTV en el programa | ✔ CUMPLE | ningún puesto CCTV |
| Las listas diarias coinciden con PANORAMA (módulo y evaluación por estudiante y turno) | ✔ CUMPLE | 4872 celdas iguales |
| Las listas diarias coinciden con GRUPO 1/2 (orden de visita, puestos y evaluación) | ✔ CUMPLE | 4872 celdas iguales |
| Aforos e instructores coinciden entre RESUMEN e INSTRUCTORES | ✔ CUMPLE | 10 instructores por día |
