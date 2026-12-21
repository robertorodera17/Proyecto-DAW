# Test run FIX-001

Suite completa al cierre de CODE de FIX-001: el botón de envío del alta pasa de "Guardar" a
"Aceptar" (`app/templates/movimientos/alta.html:56`), con su test de regresión
`test_boton_de_envio_dice_aceptar`. Antes del cambio del template ese test falló con
`AssertionError` en `tests/test_alta_movimientos.py:520` porque la página traía
`<button type="submit">Guardar</button>`, y después del cambio pasa.

| Field | Value |
|---|---|
| Runner | pytest 9.2.0 (con coverage.py 7.6.10) |
| Command | `COVERAGE_FILE=<scratch>/.coverage uv run --no-project --offline --python .venv/bin/python --with coverage==7.6.10 python -m coverage run --branch --source=app -m pytest -q -p no:cacheprovider` y después `... python -m coverage report` / `... python -m coverage json` |
| Total | 200 |
| Passed | 200 |
| Failed | 0 |
| Skipped | 0 |
| Line coverage | 99.5% (419/421 sentencias de `app/`) |
| Branch coverage | 96.2% (75/78 ramas de `app/`) |
| Function coverage | 100% (56/56 funciones de `app/` con al menos una línea ejecutada, del JSON de coverage) |
| Coverage floor | 80% (method default — .daw/rules/testing.instructions.md) |
| Lint | `uvx --offline ruff check --no-cache app tests alembic` (ruff 0.17.7). El proyecto no declara linter en `AGENTS.md`, así que la corrida es informativa: los mismos 9 avisos de estilo que en FEAT-001, todos anteriores a este ticket y ninguno en las líneas que cambió |

Es un test más que en FEAT-001 (199): el de regresión agregado en `test_alta_movimientos.py`.
La cobertura de `app/` no cambia porque el cambio es solo de texto en un template.

La única advertencia de la corrida es `StarletteDeprecationWarning`, que ya estaba en FEAT-001 y no
tiene relación con este cambio.

## Failures
(none)

## Skips
(none)
