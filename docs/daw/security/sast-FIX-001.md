# SAST FIX-001

| Field | Value |
|-------|-------|
| Ticket | FIX-001 |
| Tools | revisión del código por el modelo sobre el diff de la rama contra `main` (`app/templates/movimientos/alta.html`, `tests/test_alta_movimientos.py`); `pip-audit` sobre `requirements.lock` |
| Date | 2026-12-21 |

El diff cambia una línea de texto estático en un template (`alta.html:56`, "Guardar" → "Aceptar")
y agrega un test. No toca código Python de `app/`, ni rutas, ni middlewares, ni dependencias.

| Rule | Verdict | Notes |
|---|---|---|
| F-SAST-01 | ✅ | el diff no tiene secretos; `.env` sigue en `.gitignore` (línea 2) |
| F-SAST-02 | ✅ | el diff no tiene consultas |
| F-SAST-03 | ✅ | nada llega a exec/spawn/system |
| F-SAST-04 | ✅ | sin eval ni deserialización |
| F-SAST-05 | ✅ | sin rutas de archivo armadas con datos del usuario |
| F-SAST-06 | ✅ | el texto nuevo es estático, sin interpolar; el autoescape de Jinja2 sigue igual y no hay `\|safe` |
| F-SAST-07 | ✅ | sin pedidos salientes |
| F-SAST-08 | ✅ | sin criptografía en el diff |
| F-SAST-09 | ✅ | no cambia la configuración de debug |
| F-SAST-10 | ✅ | no agrega logging |
| F-SAST-11 | ✅ | no hay subida de archivos |
| F-SAST-12 | ✅ | el formulario sigue siendo un POST cubierto por `VerificarOrigen` y `HostPermitido`; el botón conserva `type="submit"` |
| F-SAST-13 | ✅ | `pip-audit -r requirements.lock`: No known vulnerabilities found |
| F-SAST-14 | ✅ | la validación de entrada del alta no cambia |
| F-SAST-15 | ✅ | el manejo de errores no cambia |
| F-SAST-16 | ✅ | no hay dependencias nuevas |
| F-SAST-17 | ✅ | sin rutas de código dinámico |

## Suppressions
None.

Total: 17 clean, 0 vulnerabilities (0 critical, 0 high)
Result: PASSED
