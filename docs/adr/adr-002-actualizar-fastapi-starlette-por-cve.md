# ADR-002: Actualización de FastAPI y Starlette por vulnerabilidades conocidas

| Field | Value |
|-------|-------|
| Date | 2026-12-12 |
| Ticket | FEAT-001 |
| Status | Accepted |

## Context
En el cierre de CODE de FEAT-001, `pip-audit -r requirements.lock` encontró 7 CVE en
`starlette==0.46.2`, la versión fijada por ADR-001. Tres eran de severidad alta: CVE-2025-62727
(`Range` en `StaticFiles`; un solo pedido congeló la app 17,6 s), CVE-2026-54283 (formulario
urlencoded sin límite de campos) y CVE-2026-48818 (rutas UNC; no aplicaba en Linux). El catálogo
SAST del proyecto no admite suprimir hallazgos altos. Las siete se corregían recién en Starlette
1.3.1, y FastAPI 0.115 no admitía Starlette 1.x. El triage está en `docs/daw/security/sast-FEAT-001.md`.

## Options considered

### Option 1: FastAPI 0.133.1 + Starlette 1.3.1 (la mínima que corregía todo)
- **Pros:** el salto más chico; sumaba una sola dependencia transitiva (`annotated-doc`).
- **Cons:** quedaba varias versiones atrás de la actual, más cerca de la próxima CVE sin corrección.

### Option 2: FastAPI 0.168.0 + Starlette 1.10.0 (la versión actual)
- **Pros:** 153/153 tests y `pip-audit` limpio en la prueba; ignora un `Range` de más de 100
  rangos (responde 200 con el archivo entero, al instante) y responde 400 a más de 1000 campos de
  formulario.
- **Cons:** sumaba `annotated-doc` y `opentelemetry-api` (inactiva sin configuración).

### Option 3: quedarse en 0.115 + 0.46.2 y mitigar con código propio
- **Pros:** sin cambio de versiones.
- **Cons:** los altos no se podían suprimir; reimplementar límites que Starlette ya trae.

## Decision
Se eligió la opción 2 (decisión 32 del registro): corregía las siete CVE con el mismo esfuerzo que
la mínima y dejaba el proyecto en la versión mantenida. Starlette siguió fijada aparte porque
`HostPermitido` (ADR-001) seguía dependiendo de sus internos, y en la misma ronda pasó a validar el
`Host` completo, puerto numérico incluido (decisión 33).

## Consequences
- `requirements.txt` y `requirements.lock` cambiaron de versión; `AGENTS.md` (Stack) también.
- Se sumaron tests de regresión de CVE-2025-62727 y CVE-2026-54283.
- Cambiar dependencias quedó atado a dos controles: `tests/test_seguridad.py` y `pip-audit` sobre
  el lock.
- El 400 por demasiados campos quedó con el JSON estándar de Starlette (decisión 34).
- La consecuencia de ADR-001 sobre el puerto no numérico dejó de valer.
