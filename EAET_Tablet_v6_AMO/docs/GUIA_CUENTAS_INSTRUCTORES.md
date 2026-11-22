# Guía · Cuentas por instructor

Cada instructor trabaja de forma independiente: entra con **su nombre y su clave**, y todo lo que registra
(asistencia, evaluaciones, conducta, observaciones, incidentes) queda a su nombre.

## Para jefatura (una vez que se conozcan los nombres)

1. Abrir la app → **Acceso de jefatura (PIN maestro)** → ingresar el PIN de los secretos.
2. **Admin → 👥 Instructores**.
3. Pegar los nombres, uno por línea. Opcional: `Nombre, M3` deja el módulo 3 asignado (la tablet le muestra ese módulo primero;
   puede cambiar a «Todos» cuando quiera). Elegir el rol (Instructor o Jefatura) y **Crear cuentas**.
4. La app muestra la **clave temporal** de cada persona **una sola vez**. Usar **🖨️ Tarjetas para imprimir** o **CSV** y entregarla en mano.
5. Cada instructor ingresa con su nombre y la clave temporal; la app le pide elegir su **clave personal** antes de continuar.

### Mantención

| Situación | Qué hacer |
|---|---|
| Olvidó su clave | Admin → Instructores → seleccionar → **🔑 Reiniciar clave** (clave temporal nueva; la anterior deja de servir) |
| Deja el equipo | **⏸️ Desactivar cuenta** (pierde el acceso en segundos; lo que registró se conserva a su nombre) |
| Cambia de módulo | Seleccionar → *Módulo asignado* → **Guardar cambios** |
| Otra persona de jefatura | Crear la cuenta con rol *Jefatura* (o cambiar el rol de una existente). Siempre debe quedar al menos una jefatura activa |
| Perdió el acceso jefatura | Entrar con el **PIN maestro** (secreto `PIN`) |

## Reglas de las claves

- Mínimo 8 caracteres, con letras y números; sin espacios; no pueden ser el nombre ni claves típicas (`12345678`…).
- Se guardan **solo cifradas** (PBKDF2-SHA256 con sal). Ni jefatura puede verlas: solo reiniciarlas.
- Tras 5 intentos fallidos la cuenta se bloquea 1 minuto (2, 4… hasta 15 si se repite).

## Qué ve cada rol

| | Instructor | Jefatura |
|---|---|---|
| Turno, Evaluar, Conducta, Hoja de vida, Cierre | ✔ | ✔ |
| 👤 Mi cuenta (cambiar clave, cerrar sesión) | ✔ | ✔ |
| Admin (conexión, respaldo, programación, cuentas, modo prueba) | — | ✔ |

## Persistencia

Las cuentas se guardan en la base de la app **y** viajan en el respaldo a Google Sheets (pestaña `eventos`). Si la app se reinicia,
`RESTAURAR_URL` las devuelve junto con el resto de los datos. Sin `RESTAURAR_URL` y con reinicio, hay que recrearlas con el PIN maestro.
La pestaña `eventos` contiene los hash de las claves: no debe publicarse fuera de la Unidad.

## Probar antes de usar de verdad

**Admin → 🧪 Modo prueba**: *Cargar demostración* (asistencia inventada del Grupo 1, turnos 1–8) y, al terminar, *Borrar datos de prueba y
empezar de cero* (escribir BORRAR). Las cuentas se conservan; en Sheets el borrado queda marcado y una restauración futura ignora lo anterior.
