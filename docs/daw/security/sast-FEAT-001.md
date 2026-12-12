# SAST FEAT-001

| Field | Value |
|-------|-------|
| Ticket | FEAT-001 |
| Tools | revisión del código por el modelo con `grep` sobre `app/`, `alembic/`, `tests/` (excluido `app/static/htmx-2.0.4.min.js`, biblioteca de terceros verificada por SRI); `pip-audit` 2.10.1 sobre `requirements.lock`; triage de `daw-sec-auditor` |
| Date | 2026-12-12 |
| Alcance | HEAD `cbff262` (Blocks 1–4) + rondas 1 y 2 del cierre (FastAPI 0.168.0 + Starlette 1.10.0, Host completo) |
| Intento | 2/3 — el intento 1 quedó BLOQUEADO por F-SAST-13 (ver "Historial") |

| Rule | Verdict | Notes |
|---|---|---|
| F-SAST-01 | ✅ | sin secretos en el código: `SECRET_KEY` y `DATABASE_URL` salen de `.env` (`app/config.py`), `.env` está en `.gitignore:2`, `.env.example` solo trae valores de ejemplo; ningún `.env`, `.pem`, `.key` ni `.db` versionado; ninguna URL con usuario y contraseña en `app/`, `tests/` ni `alembic/` |
| F-SAST-02 | ✅ | todo el acceso a datos es por el ORM de SQLAlchemy con parámetros; no hay `text()` ni SQL armado con strings |
| F-SAST-03 | ✅ | no hay `subprocess`, `os.system` ni `os.popen` |
| F-SAST-04 | ✅ | no hay `eval`, `exec`, `pickle`, `marshal` ni `yaml.load` |
| F-SAST-05 | ✅ | el único acceso a archivos por pedido es `StaticFiles(directory=CARPETA_ESTATICOS)` (`app/main.py:85`), con carpeta fija; Starlette 1.10 corrige además el caso de rutas UNC (CVE-2026-48818) |
| F-SAST-06 | ✅ | plantillas Jinja2 con autoescape (`app/main.py:80`), ningún `\|safe` ni `Markup`; tests de escape en descripción, monto y fecha |
| F-SAST-07 | ✅ | la app no hace pedidos salientes |
| F-SAST-08 | ✅ | no hay criptografía propia ni hashes de contraseñas en este ticket (llegan con el login) |
| F-SAST-09 | ✅ | `debug=False` y documentación de la API desactivada (`docs_url`, `redoc_url`, `openapi_url` en `None`, `app/main.py:73`) |
| F-SAST-10 | ✅ | los registros (`app/seguridad.py:111`, `:220`, `:284`; `app/rutas_movimientos.py:106`) llevan método, ruta, IP e id, nunca descripción, monto ni lo enviado |
| F-SAST-11 | ✅ | no hay subida de archivos (`UploadFile`/`File` no se usan); un campo mandado como archivo responde 422 de texto fijo |
| F-SAST-12 | ✅ | `VerificarOrigen` exige `Origin` igual al origen del pedido en POST/PUT/PATCH/DELETE (403 si falta o difiere); `HostPermitido` valida el `Host` completo, puerto 1–65535 incluido, contra DNS rebinding |
| F-SAST-13 | ✅ | `pip-audit -r requirements.lock`: No known vulnerabilities found. Las 3 CVE High de Starlette 0.46.2 (CVE-2025-62727, CVE-2026-54283, CVE-2026-48818) quedaron corregidas por la actualización (decisión 32, ADR-002), con tests de regresión en `tests/test_regresion_cve.py` |
| F-SAST-14 | ✅ | entrada validada en el borde: los cinco campos del alta en `app/movimientos.py` (errores por campo), `Host` con forma canónica (`app/seguridad.py`, decisiones 33 y 35), formularios limitados a 1000 campos por Starlette 1.10 |
| F-SAST-15 | ✅ | 500 y 422 con texto fijo sin detalles internos (`app/seguridad.py`); 404, 405 y 400 con el JSON estándar sin trazas (decisiones 31 y 34, verificado por test) |
| F-SAST-16 | ✅ | sin CVE conocidas en las dependencias nuevas (`annotated-doc` 0.0.7, `opentelemetry-api` 1.46.1); las 3 CVE Medium de Starlette 0.46.2 (CVE-2026-48710, CVE-2025-54121, CVE-2026-48817) quedaron corregidas por la actualización |
| F-SAST-17 | ✅ | no hay rutas de código dinámicas ni deserialización de datos del pedido |

## Historial
Intento 1 (HEAD `cbff262`): `pip-audit` encontró 7 CVE en `starlette==0.46.2` — 3 High
(CVE-2025-62727, CVE-2026-54283, CVE-2026-48818), 3 Medium (CVE-2026-48710, CVE-2025-54121,
CVE-2026-48817) y 1 Low (CVE-2026-54282, no aplicable; documentada en este historial y corregida
por la misma actualización). Triage de `daw-sec-auditor`: NEEDS FIXES. Se corrigieron
actualizando a FastAPI 0.168.0 + Starlette 1.10.0 (decisión 32, `docs/adr/adr-002-actualizar-fastapi-starlette-por-cve.md`),
revisado en dos rondas por `daw-module-verifier` y `daw-arch-auditor` (`.daw-work/review-cierre.md`).

## Observaciones (no son hallazgos)
- La telemetría nativa de FastAPI 0.168 está inactiva; activarla por `.env` haría fallar el arranque
  sin el SDK (pendiente para otro ticket, decisión 37).

## Suppressions
None.

Total: 17 clean, 0 vulnerabilities (0 critical, 0 high)
Result: PASSED
