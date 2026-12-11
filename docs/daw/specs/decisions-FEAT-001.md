# Decisiones FEAT-001: Alta de movimientos (RF-01)

Decisiones aprobadas fuera de la spec durante CODE. La spec queda sellada mientras el gate `spec`
está en pie; lo que el código necesitó decidir y la spec no decía queda acá.

Formato: decisión — quién la aprobó — fecha — bloque.

## Block 1 — Base del proyecto y seguridad de acceso

1. **Validación de Host con `HostPermitido`, subclase de `TrustedHostMiddleware`.** El
   `TrustedHostMiddleware` de Starlette 0.46.2 separa el puerto con `split(":")` y rechazaba siempre
   `[::1]`, que la spec pide aceptar; además su 400 salía sin cabeceras anti-framing (R-12). Detalle
   y opciones en `docs/adr/adr-001-host-permitido-ipv6.md`. — RODERA Roberto (usuario) — 2026-12-11
   — Block 1
2. **`starlette==0.46.2` fijada aparte en `requirements.txt`.** `HostPermitido` reemplaza el
   `__call__` y usa atributos internos de esa versión; actualizar FastAPI o Starlette implica revisar
   la subclase y correr `tests/test_seguridad.py`. — RODERA Roberto (usuario) — 2026-12-11 — Block 1
3. **El puerto de la cabecera Host no se valida como numérico** (misma semántica que Starlette). R-02
   no se debilita porque `VerificarOrigen` compara `Origin` exacto contra el Host. — RODERA Roberto
   (usuario) — 2026-12-11 — Block 1
4. **La app arranca con el valor de ejemplo de `SECRET_KEY` de `.env.example`.** Rechazarlo queda
   para el ticket de login (R-09): en este ticket la clave todavía no firma nada. — RODERA Roberto
   (usuario) — 2026-12-11 — Block 1
5. **Lock de dependencias transitivas.** Se agregan `requirements.lock` (generado con
   `uv pip compile requirements.txt -o requirements.lock --python-version 3.12 --python-platform
   x86_64-unknown-linux-gnu`, solo para Linux/WSL, sin hashes) y `tests/test_dependencias.py`
   (coherencia con `requirements.txt`, solo `==`, sin opciones que cambien el origen de los
   paquetes). Ninguno de los dos figura en la lista de archivos del Block 1 de la spec; se agregan
   por la regla "Lockfile always committed" de `.daw/rules/security.instructions.md`, a pedido de la
   revisión de arquitectura. La instalación reproducible pasa a ser `uv pip sync requirements.lock`.
   — RODERA Roberto (usuario) — 2026-12-11 — Block 1
6. **La instrucción de instalación de `AGENTS.md` ("Cómo correr") pasa a `uv pip sync
   requirements.lock` en el Block 4**, junto con el cambio a esa sección que la spec ya le asigna
   (entrar por `http://localhost:8000`, sin proxy ni túnel). La spec no prevé este agregado. —
   RODERA Roberto (usuario) — 2026-12-11 — Block 1 (se ejecuta en Block 4)

## Block 2 — Tabla de movimientos y migración

7. **`alembic.ini` independiente del directorio de trabajo.** `script_location = %(here)s/alembic`
   (la spec decía `alembic`), con `prepend_sys_path = %(here)s` y `path_separator = os`, para que
   `alembic -c <ruta>/alembic.ini` funcione desde cualquier carpeta. Sigue sin URL fija. — RODERA
   Roberto (usuario) — 2026-12-11 — Block 2
8. **`verificar_conexion(engine)` en `app/db.py`**, función que la spec no lista. Abre una conexión
   al arrancar y, si falla, re-lanza el `OperationalError` con la URL sin contraseña
   (`render_as_string(hide_password=True)`): es el mecanismo de "se propaga al arranque con la ruta
   en el mensaje" de la spec. Efecto aceptado: importar `app.main` crea un `movimientos.db` vacío si
   no existía (`*.db` está en `.gitignore`). — RODERA Roberto (usuario) — 2026-12-11 — Block 2
9. **Restricciones `CHECK` e índice declarados en el modelo y, como texto literal, en la migración
   0001.** La migración describe el esquema de su momento y no importa expresiones de
   `app.modelos`. — RODERA Roberto (usuario) — 2026-12-11 — Block 2
10. **`fileConfig` de `alembic/env.py` desactivable con `config.attributes["configurar_logging"]`.**
    Los tests lo apagan (helpers `config_alembic` y `migrar`, en `tests/ayudas.py` desde la decisión 13) porque `fileConfig` reemplaza los
    handlers del logger raíz y rompía `caplog` y el logger `app` del Block 1. — RODERA Roberto
    (usuario) — 2026-12-11 — Block 2
11. **Test adicional `test_crear_app_guarda_engine_y_fabrica_en_state`** (no listado en la spec): es
    el único que ejercita `obtener_sesion`; los nombres en `app.state` son `engine` y
    `fabrica_sesiones`. — RODERA Roberto (usuario) — 2026-12-11 — Block 2
12. **La app no arranca con una base sin migrar** (agregado a la spec, a pedido de la revisión): al
    arrancar se comprueba que la base esté en la revisión head de Alembic; si no, error con "La base
    no está migrada: correr alembic upgrade head" en lugar de un 500 en el primer pedido. Se
    agregan además tests de monto 0, de coincidencia modelo ↔ migración, de upgrade + downgrade y
    de contraseña oculta en el mensaje, y el cierre de engines (`dispose`) al apagar la app y en los
    tests. — RODERA Roberto (usuario) — 2026-12-11 — Block 2
13. **Ronda corta final del Block 2** (a pedido de la revisión): el test de contraseña oculta prueba
    directamente la función que la enmascara, con una URL armada por partes y sin ninguna URL con
    credencial escrita en el código; mensaje propio cuando la base está en una revisión desconocida
    para el código (ahí `alembic upgrade head` no la arregla); el control de migración lee
    `alembic/` sin agregar entradas a `sys.path`; test del `dispose` cuando el arranque falla; las
    funciones auxiliares de los tests pasan de `conftest.py` a `tests/ayudas.py`. — RODERA Roberto
    (usuario) — 2026-12-11 — Block 2
14. **`AGENTS.md` documenta en el Block 4 el caso `--reload` con la base sin migrar**: la consola de
    uvicorn parece andar pero la app no atiende pedidos, y correr la migración no la reinicia; hay
    que reiniciar uvicorn. Va junto con el cambio de la decisión 6. — RODERA Roberto (usuario) —
    2026-12-11 — Block 2
15. **`MovimientoValido`** (la spec lo nombra sin definirlo) es un dataclass congelado con el monto
    sin signo, tal como lo escribió el operador; el signo se aplica recién en `registrar_alta`. —
    RODERA Roberto (usuario) — 2026-12-11 — Block 3
16. **"Solo espacios" cuenta como campo faltante en los 5 campos** (la spec lo dice solo para la
    descripción): da "Este campo es obligatorio". Los valores no vacíos no se recortan (`"Ingreso "`
    es "Tipo inválido"; la descripción se guarda tal como se escribió). — RODERA Roberto (usuario) —
    2026-12-11 — Block 3
17. **La obligatoriedad de la clasificación se controla siempre; su pertenencia al tipo, solo si el
    tipo es válido**: tipo inválido + clasificación vacía dan 2 errores. — RODERA Roberto (usuario)
    — 2026-12-11 — Block 3
18. **Monto con más de 19 dígitos significativos → "El monto es demasiado grande" sin pasar por
    `int()`**: Python 3.12 lanza `ValueError` con más de 4300 dígitos, que terminaría en un 500. Se
    agrega el caso `5000-digitos` a `test_monto_desborde_rechazado`. Los ceros a la izquierda se
    aceptan; el monto se valida con `re.fullmatch` (rechaza `"5\n"`). — RODERA Roberto (usuario) —
    2026-12-11 — Block 3
19. **`creado_en` se guarda en hora de Argentina sin zona** (`fechas.ahora().replace(tzinfo=None)`),
    consistente con la columna `DateTime` sin zona de la migración 0001. `eliminado` no se asigna y
    toma el DEFAULT 0 de la base. — RODERA Roberto (usuario) — 2026-12-11 — Block 3
20. **Los errores de base al hacer `commit` en `registrar_alta` se propagan sin capturar** (la spec no
    pide manejarlos; la sesión hace rollback al cerrarse). El Block 4 lee los atributos del
    movimiento dentro de la sesión de la ruta. — RODERA Roberto (usuario) — 2026-12-11 — Block 3
21. **Ronda de corrección del Block 3** (a pedido de la revisión): `app/modelos.py` (Block 2) arma
    los CHECK de tipo y clasificación desde `app.dominio`, sin cambiar el SQL, para que el test
    modelo ↔ migración ate también el dominio; la regla del signo pasa al dominio
    (`INGRESO`/`EGRESO` y una función pura); tests nuevos de pares válidos, conjuntos exactos,
    montos en el límite, fechas mal escritas, clasificación cruzada en los dos sentidos, descripción
    sin recortar, todos los campos inválidos y solo espacios en cada campo; los fixtures `engine` y
    `fabrica` pasan a `conftest.py` y `_cantidad_filas` a `tests/ayudas.py`. — RODERA Roberto
    (usuario) — 2026-12-11 — Block 3
22. **Supuestos de la ronda 2 del Block 3**: (a) el test de todos los campos inválidos tiene dos
    casos, porque con tipo inválido no se evalúa la pertenencia de la clasificación (decisión 17):
    `los-cinco-campos` (5 errores) y `clasificacion-de-otro-tipo` (Ingreso + SUELDOS con otros 3
    campos inválidos, 4 errores); (b) `monto_con_signo` lanza `ValueError` con un tipo que no es
    Ingreso ni Egreso (no puede llegar desde el servicio, que valida el tipo antes); (c) el helper
    pasa a llamarse `cantidad_filas`, público, en `tests/ayudas.py`, lo que cambia el nombre en 2
    llamadas de `tests/test_migracion.py` sin cambiar ningún test. — RODERA Roberto (usuario) —
    2026-12-11 — Block 3
23. **Ronda corta final del Block 3** (a pedido de la revisión): tests de fecha con el año en
    dígitos de ancho completo, de tipo con espacios o con otras mayúsculas (`"Ingreso "`,
    `" Egreso"`, `"ingreso"`, `"EGRESO"`) → "Tipo inválido" y de monto `"5\n"` rechazado;
    imports ordenados en `app/modelos.py`; constante para "Tipo inválido" en los tests. —
    RODERA Roberto (usuario) — 2026-12-11 — Block 3
