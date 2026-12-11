# PRD FEAT-001: Alta de movimientos (RF-01)

| Field | Value |
|-------|-------|
| Ticket | FEAT-001 |
| Tracker | none |
| Date | 2026-12-11T15:45:00Z |
| PRD loops | 1 |
| Loops since last human decision | 0 |

## Context and Problem

Hoy el operador carga a mano en un Excel, desde comprobantes de papel, todos los movimientos de
dinero de la empresa (unos 200 por día), sin ninguna validación. El PRD del producto (`PRD.md`,
PRD-002) define la app completa; este ticket es la primera porción entregable: **dar de alta un
movimiento** según su RF-01 y su criterio AC-68.

El repositorio todavía no tiene aplicación. Este ticket entrega la primera pantalla que un operador
puede usar: un formulario de alta que registra el movimiento.

**Decisiones del usuario (2026-12-11):**
- Alcance: solo RF-01 + AC-68 de PRD-002. Las validaciones finas del alta, la clasificación
  propuesta por palabra clave, la grilla, la modificación, la baja y el mail quedan para tickets
  siguientes.
- Sesión: este ticket no incluye login. Mientras no exista, la app atiende únicamente pedidos de la
  propia máquina y rechaza los de cualquier otra máquina de la red. El login (RF-18..21, RF-41 de
  PRD-002) va en un ticket aparte.
- Después de guardar se muestra "Movimiento guardado" y el formulario vacío (FR-06); un alta con un
  campo faltante o un monto o fecha que no se pueden interpretar se rechaza conservando lo escrito
  (FR-07). Ambos se propusieron como supuestos y el usuario los confirmó al aprobar el PRD.

## Goals

- Que el operador pueda registrar un movimiento con descripción, tipo, monto, clasificación y fecha,
  y que quede guardado con el signo que corresponde a su tipo.
- Que no se pueda registrar un movimiento desde otra máquina mientras la app no tenga login.

## Functional Requirements

- FR-01: El sistema debe permitir al operador dar de alta un movimiento con los campos descripción, tipo de movimiento, monto, clasificación y fecha, y conservarlo registrado (RF-01 de PRD-002).
- FR-02: El sistema debe ofrecer como tipo de movimiento solo Ingreso y Egreso, y como clasificación solo las del tipo elegido: para Ingreso SERVICIOS-PRESTADOS, ALQUILERES y FINANCIEROS; para Egreso SUELDOS, IMPUESTOS-TASAS, VIATICOS, PAGO-PROVEEDORES y TURISMO.
- FR-03: El sistema debe registrar el monto con signo negativo cuando el tipo es Egreso y con signo positivo cuando el tipo es Ingreso; el operador escribe el monto sin signo.
- FR-04: El sistema debe rechazar el alta de un movimiento cuya clasificación no pertenezca a su tipo, aunque el pedido llegue sin pasar por el formulario.
- FR-05: El sistema debe atender solo los pedidos que se originan en la propia máquina donde corre, y rechazar los que llegan desde cualquier otra máquina, sin mostrar el formulario ni registrar nada.
- FR-06: Después de registrar un movimiento, el sistema debe mostrar el mensaje "Movimiento guardado" y el formulario vacío, listo para cargar el siguiente. **[Confirmado por el usuario el 2026-12-11. PRD-002 no dice qué se ve después de guardar; la grilla (RF-08) está fuera de este ticket, y el operador carga unos 200 movimientos por día, uno detrás de otro.]**
- FR-07: El sistema debe rechazar, sin registrar nada, un alta en la que falte un campo o en la que el monto o la fecha no se puedan interpretar como un número o una fecha, y mostrar un mensaje de error conservando lo que el operador escribió. **[Confirmado por el usuario el 2026-12-11: es el piso mínimo para que el formulario no falle con datos inválidos; las reglas finas (RF-02, RF-07, RF-43, RF-44, RF-58, RF-64, RF-70..74) son del ticket de validaciones.]**

## Non-Functional Requirements

- NFR-01: El código y el repositorio deben contener 0 credenciales (contraseñas, claves o secretos); toda configuración sensible vive fuera del repositorio (RNF-04 de PRD-002).
- NFR-02: El 100 % de los movimientos registrados debe seguir disponible después de reiniciar la aplicación.
- NFR-03: 0 de los pedidos que llegan desde otra máquina de la red debe recibir el formulario o registrar un movimiento.

## Acceptance Criteria
*(EARS — see `.daw/rules/validation-rules.instructions.md` §1 for the five patterns)*

- AC-01 (FR-01, FR-03): WHEN el operador carga descripción "Sueldo marzo", tipo Egreso, monto 1000, clasificación SUELDOS y fecha 20/10/2026 y guarda, THE sistema SHALL registrar el movimiento con descripción "Sueldo marzo", tipo Egreso, monto -1000, clasificación SUELDOS y fecha 20/10/2026 (AC-68 de PRD-002).
- AC-02 (FR-03): WHEN el operador carga descripción "Alquiler local", tipo Ingreso, monto 500, clasificación ALQUILERES y fecha 20/10/2026 y guarda, THE sistema SHALL registrar el movimiento con monto 500.
- AC-03 (FR-02): WHEN el operador elige el tipo Egreso en el formulario de alta, THE sistema SHALL ofrecer en el selector de clasificación exactamente SUELDOS, IMPUESTOS-TASAS, VIATICOS, PAGO-PROVEEDORES y TURISMO; y con el tipo Ingreso, exactamente SERVICIOS-PRESTADOS, ALQUILERES y FINANCIEROS; y en el selector de tipo, exactamente Ingreso y Egreso.
- AC-04 (FR-04): IF llega un alta de tipo Egreso con clasificación ALQUILERES, THEN THE sistema SHALL rechazarla sin registrar el movimiento y mostrar un error en el campo clasificación.
- AC-05 (FR-05): IF un pedido de cualquier pantalla o acción llega desde otra máquina de la red, THEN THE sistema SHALL responder con acceso prohibido (403), sin mostrar el formulario y sin registrar ningún movimiento.
- AC-06 (FR-06): WHEN el operador guarda un alta válida, THE sistema SHALL mostrar el mensaje "Movimiento guardado" y el formulario con todos los campos vacíos.
- AC-07 (FR-07): IF el operador guarda con el monto "abc", o con la fecha "30/02/2026", o con la descripción vacía, THEN THE sistema SHALL rechazar el alta sin registrar nada, mostrar un mensaje de error y conservar en el formulario los valores escritos.

## Out of Scope

- Login, operadores, contraseñas y expiración de sesión (RF-18..21, RF-41, RNF-02, RNF-03 de PRD-002). Ticket aparte.
- Acceso por HTTPS desde otra máquina de la red (RNF-05): mientras no haya login, desde otra máquina no se atiende nada.
- Validaciones finas del alta: campos obligatorios marcados por campo, monto entero mayor que 0, sin decimales ni separador de miles, tope del monto, fecha por defecto del día, fecha vacía, rango de fechas, largo y recorte de la descripción (RF-02, RF-03, RF-07, RF-43, RF-44, RF-58, RF-64, RF-70..74).
- Clasificación propuesta según palabra clave de la descripción (RF-15, RF-16, RF-42, RF-66, RNF-01).
- Grilla de movimientos, botón "Agregar movimiento", modificación y baja lógica (RF-08..12, RF-26..28, RF-45..47, RF-59..61, RF-65, RF-75, RF-76).
- Mail diario a los socios y alta de socios.
- Integración con bancos o billeteras virtuales (FA-02/03).

## Risks and Mitigations

- **Riesgo: cualquier persona con acceso a la máquina puede cargar movimientos sin identificarse**
  (no se cumple todavía RF-21 de PRD-002). Mitigación: la app rechaza todo pedido que llegue desde
  otra máquina (FR-05, AC-05) hasta que exista el login; el pendiente queda anotado aquí y en el
  ticket de login.
- **Riesgo: sin las validaciones finas se pueden registrar datos de mala calidad** (montos con
  decimales, fechas futuras, descripciones muy largas). Mitigación: FR-07 rechaza lo que no se
  puede interpretar; las reglas de negocio llegan con el ticket de validaciones, antes de que la app
  reemplace al Excel.
- **Riesgo: la clasificación propuesta automáticamente no está**, así que el operador elige siempre
  a mano. Mitigación: el selector ofrece solo las clasificaciones válidas para el tipo (FR-02) y el
  sistema rechaza combinaciones inválidas (FR-04).

## Dependencies

- Ninguna funcionalidad previa: es la primera entrega de la aplicación.
- Glosario y clasificaciones: `AGENTS.md` ("Domain glossary") y PRD-002 (RF-13, RF-14).
