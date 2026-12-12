# Test run FEAT-001

Suite completa al cierre de CODE: Blocks 1–4 (HEAD `cbff262`) más las dos rondas de corrección del
cierre (actualización a FastAPI 0.168.0 + Starlette 1.10.0, regresión de CVE y validación del Host
completo; decisiones 32 a 35), con cobertura de líneas y ramas.

| Field | Value |
|---|---|
| Runner | pytest 9.2.0 (con coverage.py 7.6.10) |
| Command | `COVERAGE_FILE=/tmp/.coverage uv run --no-project --offline --python .venv/bin/python --with coverage==7.6.10 python -m coverage run --branch --source=app -m pytest -q -p no:cacheprovider` y después `... python -m coverage report -m` / `... python -m coverage json` |
| Total | 199 |
| Passed | 199 |
| Failed | 0 |
| Skipped | 0 |
| Line coverage | 99.5% (419/421 sentencias de `app/`) |
| Branch coverage | 96.2% (75/78 ramas de `app/`) |
| Function coverage | 100% (46/46 funciones de `app/` con al menos una línea ejecutada, del JSON de coverage) |
| Coverage floor | 80% (method default — .daw/rules/testing.instructions.md) |
| Lint | `uvx --offline ruff check --no-cache app tests alembic` (ruff 0.17.7) — el proyecto no declara linter en `AGENTS.md`; corrida informativa: 9 avisos de estilo, ninguno de error (3 I001 orden de imports, 5 SIM117 `with` anidados en tests, 1 B008 `Depends` en un parámetro, que es el patrón estándar de FastAPI); todos anteriores a las rondas del cierre |

Detalle por archivo de tests: test_alta_movimientos.py 32, test_movimientos_servicio.py 59,
test_migracion.py 24, test_seguridad.py 75, test_regresion_cve.py 2, test_fechas.py 2,
test_dependencias.py 5.

Líneas sin cubrir: `app/registro.py:17` (1 línea y 1 rama parcial), `app/seguridad.py:78` (1 línea y
1 rama parcial) y `app/db.py` rama 41->45 (rama no-SQLite de `crear_engine`). Todas existían antes
de las rondas del cierre.

La única advertencia de la corrida es `StarletteDeprecationWarning` (usar `httpx` con
`starlette.testclient` está deprecado; recomienda `httpx2`), ajena al código de la app y anotada como
pendiente en la decisión 36.

## Failures
(none)

## Skips
(none)
