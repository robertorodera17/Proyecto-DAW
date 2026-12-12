# Verification FEAT-001

Verificación del módulo completo "Alta de movimientos (RF-01)" en HEAD `10fd2fc`, contra
`docs/daw/prd/prd-FEAT-001.md`, `docs/daw/specs/spec-FEAT-001.md` (4 bloques) y
`docs/daw/specs/decisions-FEAT-001.md` (37 decisiones). Verificación cruzada hecha por
`daw-module-verifier`, que no escribió el código. Ronda 1.

| Field | Value |
|---|---|
| Module | app/ (config, fechas, registro, seguridad, db, modelos, dominio, movimientos, rutas_movimientos, main, plantillas) + alembic/ |
| Tests | 199 passed, 0 failed, 0 skipped (`.venv/bin/python -m pytest -q -p no:cacheprovider`) |
| Line coverage | 99.5% (419/421) |
| Branch coverage | 96.2% (75/78) |
| Function coverage | 100% (46/46) |
| Coverage floor | 80% (method default — .daw/rules/testing.instructions.md) |
| Lint | el proyecto no declara linter ni type checker en `AGENTS.md`; corrida informativa `uvx --offline ruff check --no-cache app tests alembic`: 0 errores, 9 avisos de estilo (3 I001, 5 SIM117, 1 B008 falso positivo de `Depends`); `--select F401,F841,F811` limpio |

## Acceptance criteria
- ✅ AC-01 — egreso guardado con monto negativo: `app/movimientos.py:registrar_alta`, `app/dominio.py:monto_con_signo`, `app/rutas_movimientos.py:guardar_alta` → `test_alta_egreso_guarda_monto_negativo`, `test_alta_ac68_registra_egreso` (verifican la fila guardada; mutación del signo detectada)
- ✅ AC-02 — ingreso guardado con monto positivo: mismo código → `test_alta_ingreso_guarda_monto_positivo`, `test_alta_ingreso_registra_monto_positivo`
- ✅ AC-03 — tipos y clasificaciones por tipo: `app/dominio.py:clasificaciones_de`, `app/rutas_movimientos.py:formulario_alta` y `selector_clasificaciones`, plantillas → `test_formulario_ofrece_tipos_exactos`, `test_selector_clasificaciones_por_tipo` (opciones deshabilitadas "Elegí…" por decisiones 24 y 29); el cambio del selector en el navegador lo cubren el fragmento y el cableado `hx-get`/`hx-target`/`hx-swap`
- ✅ AC-04 — clasificación de otro tipo rechazada: `app/movimientos.py:validar_alta` y el CHECK `ck_movimientos_clasificacion` → `test_clasificacion_de_otro_tipo_rechazada`, `test_clasificacion_de_otro_tipo_rechazada_422`, `test_check_clasificacion_invalida_rechazada`, `test_ingreso_con_clasificacion_de_egreso_rechazado`
- ✅ AC-05 — solo desde la propia máquina: `app/seguridad.py:FiltroLoopback` → `test_pedido_remoto_rechazado_403`, `test_pedido_desde_ip_remota_rechazado_403`, `test_cliente_none_rechazado_403`; además uvicorn real: 403 por la IP de la VM, 200/303 por 127.0.0.1
- ✅ AC-06 — mensaje "Movimiento guardado" y formulario vacío: `guardar_alta` (303) y `formulario_alta` → `test_guardado_muestra_mensaje_y_formulario_vacio`
- ✅ AC-07 — datos inválidos rechazados conservando lo escrito: `validar_alta`, `guardar_alta` (422) → `test_datos_invalidos_rechazados_conservan_valores`, `test_monto_invalido_rechazado`, `test_fecha_invalida_rechazada`, `test_campo_faltante_rechazado`

## Spec blocks
- ✅ Block 1 — base y seguridad de acceso: 13 archivos, orden de middlewares, `debug=False` sin docs, `FiltroLoopback`, `HostPermitido` (decisión 1, ADR-001, endurecido por 33 y 35), `VerificarOrigen`, `CabecerasSeguridad`, `cargar_config` (sin `SECRET_KEY` → `ConfigError`, verificado)
- ✅ Block 2 — tabla y migración: `db.py`, `modelos.py`, `alembic.ini`, `env.py`, migración 0001 (8 columnas, 3 CHECK, índice, downgrade); `upgrade head` + `downgrade base` por CLI sin errores
- ✅ Block 3 — dominio y servicio de alta: `dominio.py`, `movimientos.py` con las reglas por campo (decisiones 15 a 23)
- ✅ Block 4 — formulario de alta: rutas, plantillas, HTMX 2.0.4 con SHA-256 fijado, `AGENTS.md` "Cómo correr" (decisiones 6, 14, 28); 422 "Datos inválidos" (decisiones 29 y 30)
- ✅ Mitigaciones R-01 a R-12 del modelo de amenazas presentes en el código y con test

## Tests
Los 38 tests que la spec nombra (39 menciones: `test_post_sin_origin_rechazado_403` figura en los
Blocks 1 y 4, y existe en los dos archivos) existen con su nombre y pasan:
- ✅ Block 1: `test_pedido_loopback_aceptado`, `test_pedido_desde_ip_remota_rechazado_403`, `test_cliente_none_rechazado_403`, `test_ipv4_mapeada_loopback_aceptada`, `test_host_ajeno_rechazado_400`, `test_post_sin_origin_rechazado_403`, `test_post_origin_ajeno_rechazado_403`, `test_post_mismo_origen_aceptado`, `test_cabeceras_antiframing_presentes`, `test_config_sin_secret_key_error`, `test_hoy_usa_hora_argentina`, `test_ahora_tiene_zona_argentina`
- ✅ Block 2: `test_migracion_crea_tabla_movimientos`, `test_check_tipo_invalido_rechazado`, `test_check_signo_invalido_rechazado`, `test_check_clasificacion_invalida_rechazada`, `test_url_base_invalida_error`, `test_movimiento_persiste_tras_reabrir`
- ✅ Block 3: `test_alta_egreso_guarda_monto_negativo`, `test_alta_ingreso_guarda_monto_positivo`, `test_campo_faltante_rechazado`, `test_tipo_invalido_rechazado`, `test_monto_invalido_rechazado`, `test_monto_desborde_rechazado`, `test_clasificacion_de_otro_tipo_rechazada`, `test_fecha_invalida_rechazada`, `test_errores_se_juntan_por_campo`
- ✅ Block 4: `test_alta_ac68_registra_egreso`, `test_alta_ingreso_registra_monto_positivo`, `test_formulario_ofrece_tipos_exactos`, `test_selector_clasificaciones_por_tipo`, `test_selector_tipo_invalido_deshabilitado`, `test_clasificacion_de_otro_tipo_rechazada_422`, `test_pedido_remoto_rechazado_403`, `test_post_sin_origin_rechazado_403`, `test_guardado_muestra_mensaje_y_formulario_vacio`, `test_datos_invalidos_rechazados_conservan_valores`, `test_descripcion_con_script_escapada`, `test_htmx_hash_verificado`
- ✅ Sad-path tests: cada punto de entrada tiene casos inválidos — `GET /movimientos/nuevo` (`guardado` raro), `GET /movimientos/clasificaciones` (tipo inválido, vacío, ausente), `POST /movimientos` (validación, sin `Origin`, `Origin` ajeno, IP remota, campo como archivo, más de 1000 campos), `validar_alta`, `monto_con_signo`, `cargar_config`, `host_sin_puerto`/`HostPermitido`, `FiltroLoopback`, `verificar_conexion`, `verificar_migracion`
- ✅ W-VER-03: sin tests frágiles — base propia por test en `tmp_path`, reloj fijado con `monkeypatch`, ids leídos de la base

## Warnings
- ⚠️ W-VER-01: lógica inalcanzable con la configuración actual — en `app/seguridad.py:HostPermitido`, el camino `allow_any` y la rama de comodines de `_es_permitido` no se ejecutan (`HOSTS_PERMITIDOS` es fija y sin comodines); ramas defensivas sin cubrir en `app/registro.py:17` y `app/seguridad.py:78`
- ⚠️ Verificación manual de la spec (Block 4 y "Verificación"): la carga del caso AC-68 desde el navegador de Windows en `http://localhost:8000` y el 403 por la IP de la VM quedan para el usuario; aproximadas con uvicorn real por TCP (200/303 por 127.0.0.1 con la fila guardada; 403 por 172.21.165.37)

## Evidencia TDD
El verificador cruzado marcó como FAIL de su propio protocolo no haber encontrado, en el scratchpad,
la salida en rojo de los implementadores de los Blocks 1 a 3 (sí encontró la del Block 4 y las de
las dos rondas del cierre). No es una regla F-VER de §5. La evidencia TDD de esos bloques la
comprobó y reprodujo en CODE el `daw-module-verifier` de cada bloque, y quedó registrada en
`.daw-work/review-block-1.md`, `review-block-2.md` y `review-block-3.md` (por ejemplo, Block 1:
"2 failed por FileNotFoundError antes"; Block 2: "ModuleNotFoundError; luego 1 failed + 11 errors";
Block 3: "esqueleto 23/23 fallan; stub ingenuo 22 failed / 1 passed").

Result: PASSED
