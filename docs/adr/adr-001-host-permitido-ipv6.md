# ADR-001: Validación de la cabecera Host con una subclase de TrustedHostMiddleware

| Field | Value |
|-------|-------|
| Date | 2026-12-11 |
| Ticket | FEAT-001 |
| Status | Accepted |

## Context
La spec de FEAT-001 (Block 1) pedía `TrustedHostMiddleware` con los hosts `localhost`, `127.0.0.1`
y `[::1]`, "con o sin puerto", como defensa contra DNS rebinding (R-02 del modelo de amenazas). En
la revisión del bloque se comprobó que el `TrustedHostMiddleware` de Starlette 0.46.2 separa el
puerto con `host.split(":")[0]`: para `[::1]:8000` obtiene `[`, así que `[::1]` nunca era aceptado.
Además, su respuesta 400 salía sin las cabeceras anti-framing que R-12 pedía en toda respuesta.

## Options considered

### Option 1: `TrustedHostMiddleware` tal cual, sin `[::1]`
- **Pros:** cero código propio; sin dependencia de detalles internos de Starlette.
- **Cons:** contradecía la validación de entrada de la spec; la lista de hosts quedaba con una
  entrada muerta; el 400 seguía sin cabeceras anti-framing.

### Option 2: middleware de Host escrito desde cero
- **Pros:** control total del parseo; independiente de Starlette.
- **Cons:** reimplementaba comodines y validaciones que Starlette ya trae; se apartaba más de la spec.

### Option 3: subclase `HostPermitido(TrustedHostMiddleware)`
- **Pros:** conservaba la configuración y semántica de TrustedHost (lista, comodines, `allow_any`);
  solo cambiaba el parseo del host (corchetes IPv6) y armaba el 400 con las cabeceras de seguridad.
- **Cons:** reescribía `__call__` y usaba atributos internos (`allowed_hosts`, `allow_any`), lo que
  la ataba a la versión de Starlette.

## Decision
Se eligió la opción 3: cumplía a la vez las dos frases de la spec (usar TrustedHost y aceptar
`[::1]`) con el menor código propio, y se fijó `starlette==0.46.2` en `requirements.txt` porque la
subclase dependía de sus internos. `www_redirect` quedó siempre apagado (no aplica a una app local).

## Consequences
- `app/seguridad.py` incorporó `host_sin_puerto()`, `HostPermitido` y `error_interno()`;
  `app/main.py` usó `HostPermitido` en el lugar de `TrustedHostMiddleware`.
- `requirements.txt` fijó `starlette==0.46.2`; actualizar FastAPI o Starlette implicaba revisar la
  subclase y correr `tests/test_seguridad.py`.
- El puerto de la cabecera Host no se validaba como numérico (misma semántica que Starlette); no
  debilitaba R-02 porque `VerificarOrigen` comparaba `Origin` exacto contra el Host.
