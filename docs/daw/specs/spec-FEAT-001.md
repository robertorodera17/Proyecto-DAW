# Spec FEAT-001: Alta de movimientos (RF-01)

| Field | Value |
|-------|-------|
| Ticket | FEAT-001 |
| PRD | docs/daw/prd/prd-FEAT-001.md |
| Tier | FEATURE |
| Date | 2026-12-11 |
| Spec loops | 1 |
| Loops since last human decision | 1 |

## Summary
Primera entrega de la app (repositorio sin código previo). Se arma la base FastAPI con la fábrica
`crear_app`, configuración desde `.env` (`SECRET_KEY` obligatoria) y una capa de seguridad que solo
atiende pedidos de loopback y bloquea CSRF, DNS rebinding y clickjacking (threat model R-01..R-12).
Se crea la tabla `movimientos` con Alembic y restricciones `CHECK` de dominio; un servicio convierte
el formulario (todo texto) en un movimiento validado, aplica el signo según el tipo y lo guarda; y un
formulario Jinja2 con POST HTML común (PRG 303 / re-render 422) usa HTMX solo para recargar el
selector de clasificación según el tipo.

**Decisiones de diseño confirmadas por el usuario en PLAN (2026-12-11):** `SECRET_KEY` obligatoria
desde este ticket; protección CSRF por cabecera `Origin`; filtro estrictamente loopback (desde
Windows se entra por `http://localhost:8000`, verificado en esta máquina WSL2/NAT: `localhost` llega
como 127.0.0.1 y la IP de la VM llega como 172.21.160.1).

## Coverage: PRD → blocks
| Requirement | Covered by |
|---|---|
| FR-01 | Block 2, Block 3, Block 4 |
| FR-02 | Block 3, Block 4 |
| FR-03 | Block 3 |
| FR-04 | Block 2, Block 3, Block 4 |
| FR-05 | Block 1, Block 4 |
| FR-06 | Block 4 |
| FR-07 | Block 3, Block 4 |
| NFR-01 | Strategy: `SECRET_KEY` y `DATABASE_URL` solo en `.env` (ya en `.gitignore`); `.env.example` con valor de ejemplo inservible; la configuración nunca registra el secreto; el SAST de CODE busca credenciales en el código |
| NFR-02 | Block 2 (archivo SQLite anclado a la raíz del proyecto; test de persistencia tras reabrir el engine) |
| NFR-03 | Block 1, Block 4 (tests de 403 desde IP remota sobre GET, POST y estáticos, con 0 filas guardadas) |
| AC-01 | Block 3, Block 4 |
| AC-02 | Block 3, Block 4 |
| AC-03 | Block 4 |
| AC-04 | Block 3, Block 4 |
| AC-05 | Block 1, Block 4 |
| AC-06 | Block 4 |
| AC-07 | Block 3, Block 4 |

## Dependencies between blocks
Block 1 → Block 2 → Block 3 → Block 4, en ese orden. (Los bloques 1, 2 y 4 listan muchos archivos
porque el repositorio arranca vacío: la mayoría son de pocas líneas — paquetes, plantillas,
andamiaje de Alembic —, y partirlos dejaría bloques que no se verifican solos, por ejemplo una
configuración sin su prueba de arranque o un formulario sin su ruta.) Block 2 necesita `app/config.py` y
`tests/conftest.py` del Block 1; Block 3 necesita el modelo del Block 2; Block 4 necesita el servicio
del Block 3 y modifica `app/main.py` y `tests/conftest.py`.

## Block 1 — Base del proyecto y seguridad de acceso

**Files**
- `requirements.txt` (new) — versiones exactas: `fastapi`, `uvicorn[standard]`, `jinja2`, `python-multipart`, `sqlalchemy` 2.x, `alembic`, `python-dotenv`, `tzdata`, `pytest`, `httpx`. Sin `passlib`/`bcrypt` (llegan con el login; entonces `bcrypt==4.0.1`).
- `.env.example` (new) — `SECRET_KEY=` con valor de ejemplo y el comando para generarla, `DATABASE_URL` comentada, recomendación `chmod 600 .env`.
- `app/__init__.py` (new) — paquete.
- `app/config.py` (new) — `Config` (dataclass: `secret_key`, `database_url`), `ConfigError`, `cargar_config()`; carga `.env` de la raíz del proyecto (`BASE_DIR`) con `python-dotenv` sin pisar variables ya definidas.
- `app/fechas.py` (new) — `ZONA = ZoneInfo("America/Argentina/Buenos_Aires")`, `hoy() -> date`, `ahora() -> datetime` (con zona).
- `app/registro.py` (new) — `configurar_registro()`: logger `app` a la consola con hora de Argentina (`Formatter.converter` basado en `ahora()`).
- `app/seguridad.py` (new) — middlewares ASGI: `FiltroLoopback`, `VerificarOrigen`, `CabecerasSeguridad`, y la lista `HOSTS_PERMITIDOS = ["localhost", "127.0.0.1", "[::1]"]` para `TrustedHostMiddleware`.
- `app/main.py` (new) — `RUTAS_PUBLICAS: frozenset[str] = frozenset()` (documentada: reservada para el login; no exime del filtro de loopback), `crear_app(config: Config | None = None, iniciar_programador: bool = True) -> FastAPI`, y `app = crear_app()` a nivel de módulo para `uvicorn app.main:app`.
- `tests/__init__.py` (new) — paquete.
- `tests/conftest.py` (new) — define `SECRET_KEY` y `DATABASE_URL` de prueba en `os.environ` ANTES de importar `app.main`; fixture `config_prueba(tmp_path)`; fixture `cliente` = `TestClient(crear_app(config_prueba, iniciar_programador=False), base_url="http://localhost:8000", client=("127.0.0.1", 50000))`.
- `tests/test_seguridad.py` (new) — tests de este bloque sobre una ruta de prueba agregada solo en el test.
- `tests/test_fechas.py` (new) — tests de `hoy()`/`ahora()`.

**Logic**
Implementa FR-05 y las mitigaciones R-01, R-02, R-03, R-04, R-09, R-11 y R-12.
- `crear_app`: carga `config` (o usa la recibida), configura el registro, crea el engine y la fábrica de sesiones (Block 2 los usa vía `app.state`), `FastAPI(debug=False, docs_url=None, redoc_url=None, openapi_url=None)` (sin superficie extra). `iniciar_programador` se acepta y en este ticket no hace nada (el programador de mails es de otro ticket); el valor por defecto es `True` para que producción lo tenga cuando exista.
- Orden de middlewares, de afuera hacia adentro: `FiltroLoopback` → `TrustedHostMiddleware(allowed_hosts=HOSTS_PERMITIDOS)` → `VerificarOrigen` → `CabecerasSeguridad` → rutas.
- `FiltroLoopback` (solo `scope["type"] == "http"`; deja pasar `lifespan`): toma `scope["client"]`; si es `None` → 403; normaliza con `ipaddress.ip_address(host)` y `.ipv4_mapped` si existe; si no `is_loopback` → 403 con cuerpo fijo "Acceso permitido solo desde esta máquina" y registro (método, ruta, IP). **Prohibido** agregar listas blancas de la IP del gateway de Windows o de rangos privados, y prohibido confiar en cabeceras `X-Forwarded-*` (uvicorn se arranca con sus valores por defecto; no se pone proxy ni túnel delante).
- `VerificarOrigen`: para `POST`, `PUT`, `PATCH`, `DELETE`, exige `Origin` igual a `f"{scheme}://{host}"` tomado del propio pedido (cabecera `Host`); si falta o difiere → 403 "Origen no permitido" y registro.
- `CabecerasSeguridad`: agrega a toda respuesta `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'` y `X-Content-Type-Options: nosniff`.
- `cargar_config`: `SECRET_KEY` vacía o ausente → `ConfigError` con el mensaje "Falta SECRET_KEY en .env; generarla con python -c \"import secrets; print(secrets.token_urlsafe(32))\"". `DATABASE_URL` por defecto `sqlite:///{BASE_DIR}/movimientos.db` (ruta absoluta, independiente del directorio de trabajo). El secreto nunca se imprime ni se registra.

**Input validation**
- `scope["client"]`: tupla (host, puerto) o `None`; host debe ser una IP loopback (127.0.0.0/8, ::1 o IPv4 mapeada a loopback); cualquier otro valor, incluido un host no parseable, → 403.
- Cabecera `Host`: uno de `localhost`, `127.0.0.1`, `[::1]` (con o sin puerto); otro → 400 (TrustedHostMiddleware).
- Cabecera `Origin` en métodos que escriben: obligatoria, exactamente igual a `scheme://host[:puerto]` del pedido.
- `SECRET_KEY`: texto no vacío tras quitar espacios.

**Error handling**
- Pedido desde IP no loopback (ej. 172.21.160.1 o 192.168.1.20) — 403 con cuerpo fijo; la ruta no se ejecuta; se registra.
- `scope["client"]` ausente (`None`) — 403; la ruta no se ejecuta.
- `Host` ajeno (ej. `evil.example`) — 400; la ruta no se ejecuta.
- `POST` sin `Origin` o con `Origin` ajeno — 403 "Origen no permitido"; la ruta no se ejecuta; se registra.
- `SECRET_KEY` faltante o vacía — `ConfigError` al arrancar; la app no levanta y el mensaje indica cómo generarla.

**Required tests**
- [ ] test_pedido_loopback_aceptado — GET desde 127.0.0.1 con Host `localhost:8000` → 200 — validates AC-05
- [ ] test_pedido_desde_ip_remota_rechazado_403 — `client=("192.168.1.20", …)` y `("172.21.160.1", …)` → 403 — validates AC-05
- [ ] test_cliente_none_rechazado_403 — scope sin cliente → 403 (rechazado)
- [ ] test_ipv4_mapeada_loopback_aceptada — `::ffff:127.0.0.1` → 200
- [ ] test_host_ajeno_rechazado_400 — `Host: evil.example` → 400 (rechazado)
- [ ] test_post_sin_origin_rechazado_403 — POST sin `Origin` → 403 (faltante, rechazado)
- [ ] test_post_origin_ajeno_rechazado_403 — `Origin: http://evil.example` → 403 (rechazado)
- [ ] test_post_mismo_origen_aceptado — `Origin: http://localhost:8000` → pasa a la ruta
- [ ] test_cabeceras_antiframing_presentes — `X-Frame-Options: DENY` y `frame-ancestors 'none'` en 200 y en 403
- [ ] test_config_sin_secret_key_error — `cargar_config()` sin `SECRET_KEY` → `ConfigError` (faltante)
- [ ] test_hoy_usa_hora_argentina — con el reloj en 2026-10-21 01:30 UTC, `hoy()` → 2026-10-20
- [ ] test_ahora_tiene_zona_argentina — `ahora().tzinfo` es America/Argentina/Buenos_Aires

**Completion criterion**
Los 12 tests pasan; `python -c "import app.main"` con `.env` válido no falla y sin `SECRET_KEY` falla con `ConfigError`.

## Block 2 — Tabla de movimientos y migración

**Files**
- `app/db.py` (new) — `crear_engine(url)` (para SQLite: `connect_args={"check_same_thread": False}`), `crear_fabrica_sesiones(engine)`, dependencia `obtener_sesion(request)` que toma la fábrica de `request.app.state`.
- `app/modelos.py` (new) — `Base(DeclarativeBase)` y `Movimiento`.
- `app/main.py` (modified) — `crear_app` guarda `engine` y fábrica en `app.state`.
- `alembic.ini` (new) — `script_location = alembic`, sin URL fija.
- `alembic/env.py` (new) — URL desde `config.get_main_option("sqlalchemy.url")` si está definida (tests), si no desde `cargar_config().database_url`; `target_metadata = Base.metadata`; `render_as_batch=True`.
- `alembic/script.py.mako` (new) — plantilla estándar de Alembic.
- `alembic/versions/0001_crear_movimientos.py` (new) — crea `movimientos` con las restricciones de abajo.
- `tests/conftest.py` (modified) — `config_prueba` corre `alembic upgrade head` sobre la BD temporal (el esquema de los tests sale de la migración, nunca de `create_all`).
- `tests/test_migracion.py` (new) — tests de este bloque.

**Logic**
Persistencia del movimiento (FR-01) con integridad de dominio en la base como segunda defensa de FR-04 (threat model: Tampering de `app/db.py`). Baja lógica prevista desde el inicio (RF-12 de PRD-002, columna `eliminado`), sin borrado físico.

**Rollback de la migración:** `0001_crear_movimientos.downgrade()` elimina el índice y la tabla
`movimientos`. Como es la primera migración de un proyecto sin datos previos, revertirla devuelve la
base a vacía; en producción, antes de un `alembic downgrade` se copia `movimientos.db` (es un único
archivo), porque el downgrade borra los movimientos cargados.

**Data model**
- Tabla `movimientos`:
  - `id` INTEGER PK autoincrement (alias de rowid en SQLite).
  - `descripcion` TEXT NOT NULL.
  - `tipo` VARCHAR(7) NOT NULL, `CHECK (tipo IN ('Ingreso','Egreso'))` (`ck_movimientos_tipo`).
  - `monto` BIGINT NOT NULL; `CHECK ((tipo = 'Egreso' AND monto <= 0) OR (tipo = 'Ingreso' AND monto >= 0))` (`ck_movimientos_signo`; `<= 0` / `>= 0` porque RF-07 está fuera de alcance y un 0 no debe terminar en error 500).
  - `clasificacion` VARCHAR(20) NOT NULL; `CHECK ((tipo = 'Ingreso' AND clasificacion IN ('SERVICIOS-PRESTADOS','ALQUILERES','FINANCIEROS')) OR (tipo = 'Egreso' AND clasificacion IN ('SUELDOS','IMPUESTOS-TASAS','VIATICOS','PAGO-PROVEEDORES','TURISMO')))` (`ck_movimientos_clasificacion`).
  - `fecha` DATE NOT NULL.
  - `eliminado` BOOLEAN NOT NULL DEFAULT 0 (`server_default=sa.false()`).
  - `creado_en` DATETIME NOT NULL — hora de Argentina sin zona (`app.fechas.ahora().replace(tzinfo=None)`; SQLite no guarda zona y la convención del proyecto es hora de Argentina).
  - Índice `ix_movimientos_fecha` sobre (`fecha`, `id`).

**Error handling**
- Inserción que viola un `CHECK` (tipo inválido, signo incoherente, clasificación de otro tipo) — `IntegrityError` de SQLAlchemy; nada se guarda. El servicio del Block 3 valida antes, así que en uso normal no ocurre.
- `DATABASE_URL` apunta a una carpeta inexistente o sin permisos — `OperationalError` al conectar; se propaga al arranque con la ruta en el mensaje (sin credenciales).

**Required tests**
- [ ] test_migracion_crea_tabla_movimientos — `upgrade head` crea la tabla con sus 8 columnas
- [ ] test_check_tipo_invalido_rechazado — insertar `tipo='Otro'` → `IntegrityError` (rechazado)
- [ ] test_check_signo_invalido_rechazado — `Egreso` con monto 500 → `IntegrityError` (rechazado)
- [ ] test_check_clasificacion_invalida_rechazada — `Egreso` con `ALQUILERES` → `IntegrityError` (rechazado) — validates AC-04
- [ ] test_url_base_invalida_error — URL a carpeta inexistente → `OperationalError` (error)
- [ ] test_movimiento_persiste_tras_reabrir — insertar, desechar el engine, abrir uno nuevo y leerlo (NFR-02)

**Completion criterion**
Los 6 tests pasan y `alembic upgrade head` seguido de `alembic downgrade base` corre sin errores sobre una base vacía.

## Block 3 — Dominio y servicio de alta

**Files**
- `app/dominio.py` (new) — `TIPOS = ("Ingreso", "Egreso")`, `CLASIFICACIONES_POR_TIPO` (Ingreso: SERVICIOS-PRESTADOS, ALQUILERES, FINANCIEROS; Egreso: SUELDOS, IMPUESTOS-TASAS, VIATICOS, PAGO-PROVEEDORES, TURISMO), `clasificaciones_de(tipo) -> tuple[str, ...]` (vacía si el tipo no existe), `MONTO_MAXIMO = 9_223_372_036_854_775_807`.
- `app/movimientos.py` (new) — `DatosAlta` (dataclass de 5 `str`), `ErroresValidacion(Exception)` con `errores: dict[str, str]` (campo → mensaje), `validar_alta(datos) -> MovimientoValido`, `registrar_alta(sesion, datos) -> Movimiento`.
- `tests/test_movimientos_servicio.py` (new) — tests de este bloque.

**Logic**
Implementa FR-01, FR-02 (conjuntos cerrados), FR-03, FR-04 y FR-07. `validar_alta` junta TODOS los errores por campo (no corta en el primero) y, si hay alguno, lanza `ErroresValidacion`; si no, devuelve los valores convertidos. `registrar_alta` aplica el signo (Egreso → `-monto`, Ingreso → `monto`), fija `creado_en`, hace `add` + `commit` y devuelve el `Movimiento`. Solo consultas parametrizadas del ORM (R-05).

**Input validation**
- `descripcion`: obligatoria (vacía o solo espacios cuenta como faltante); se guarda tal como se escribió (el recorte y el máximo de 200 son RF-73/74, fuera de alcance).
- `tipo`: obligatorio; exactamente uno de `TIPOS`.
- `monto`: obligatorio; debe coincidir con `^[0-9]+$` (solo dígitos ASCII: rechaza `abc`, `+5`, `-5`, `1.5`, `1_000`, `1.200`, `１２`, `²`); valor ≤ `MONTO_MAXIMO`. El 0 se acepta (RF-07 fuera de alcance).
- `clasificacion`: obligatoria; debe estar en `clasificaciones_de(tipo)` (solo se evalúa si el tipo es válido).
- `fecha`: obligatoria (RF-43 fuera de alcance); debe coincidir con `^[0-9]{2}/[0-9]{2}/[0-9]{4}$` y ser una fecha real según `datetime.strptime(valor, "%d/%m/%Y")` (rechaza `30/02/2026`, `2026-10-20`).

**Error handling**
- Campo faltante — error "Este campo es obligatorio" en ese campo; nada se guarda.
- Tipo desconocido — error "Tipo inválido" en `tipo`; nada se guarda.
- Monto no numérico o con signo/separadores — error "El monto debe escribirse solo con dígitos, sin signo ni separadores" en `monto`; nada se guarda.
- Monto mayor que `MONTO_MAXIMO` — error "El monto es demasiado grande" en `monto`; nada se guarda (evita el desborde de R-07).
- Clasificación que no corresponde al tipo — error "La clasificación no corresponde al tipo de movimiento" en `clasificacion`; nada se guarda (AC-04).
- Fecha inválida o con otro formato — error "Fecha inválida: usar dd/mm/aaaa" en `fecha`; nada se guarda.

**Required tests**
- [ ] test_alta_egreso_guarda_monto_negativo — "Sueldo marzo", Egreso, "1000", SUELDOS, "20/10/2026" → fila con monto -1000 y fecha 2026-10-20 — validates AC-01
- [ ] test_alta_ingreso_guarda_monto_positivo — "Alquiler local", Ingreso, "500", ALQUILERES → monto 500 — validates AC-02
- [ ] test_campo_faltante_rechazado — parametrizado sobre los 5 campos (incluida descripción de solo espacios) → error en ese campo, 0 filas — validates AC-07
- [ ] test_tipo_invalido_rechazado — tipo "Otro" → error en `tipo`
- [ ] test_monto_invalido_rechazado — parametrizado: `abc`, `+5`, `-5`, `1.5`, `1_000`, `1.200`, `１２`, `²` → error en `monto` — validates AC-07
- [ ] test_monto_desborde_rechazado — `9223372036854775808` → error en `monto`, 0 filas
- [ ] test_clasificacion_de_otro_tipo_rechazada — Egreso + ALQUILERES → error en `clasificacion`, 0 filas — validates AC-04
- [ ] test_fecha_invalida_rechazada — `30/02/2026` y `2026-10-20` → error en `fecha`, 0 filas — validates AC-07
- [ ] test_errores_se_juntan_por_campo — monto y fecha inválidos a la vez → 2 errores

**Completion criterion**
Los 9 tests pasan y ningún caso inválido deja filas en la tabla.

## Block 4 — Formulario de alta

**Files**
- `app/rutas_movimientos.py` (new) — `APIRouter` con las rutas de abajo; registra cada alta exitosa (id e IP, hora de Argentina).
- `app/templates/base.html` (new) — esqueleto HTML; carga `/static/htmx-2.0.4.min.js`.
- `app/templates/movimientos/alta.html` (new) — formulario `method="post" action="/movimientos"`: descripción (texto), tipo (`<select>` Ingreso/Egreso con `hx-get="/movimientos/clasificaciones" hx-target="#clasificacion" hx-swap="outerHTML" hx-trigger="change"`), monto (texto, `inputmode="numeric"`), clasificación (incluye `_clasificaciones.html`), fecha (texto, placeholder `dd/mm/aaaa`); mensaje "Movimiento guardado" si corresponde; mensaje de error junto a cada campo.
- `app/templates/movimientos/_clasificaciones.html` (new) — `<select id="clasificacion" name="clasificacion">` con las clasificaciones del tipo (marcando la elegida); sin tipo válido: una sola opción deshabilitada "Elegí primero el tipo".
- `app/static/htmx-2.0.4.min.js` (new) — HTMX 2.0.4 descargado de `https://unpkg.com/htmx.org@2.0.4/dist/htmx.min.js`, verificado contra el hash SRI publicado en la documentación de htmx para 2.0.4; licencia 0BSD. Su SHA-256 queda fijado como constante en `tests/test_alta_movimientos.py` (R-10). No se escribe a mano.
- `app/main.py` (modified) — `include_router`, `Jinja2Templates(directory=app/templates)` (autoescape por defecto), `mount("/static", StaticFiles(directory=app/static))`, `GET /` → 303 a `/movimientos/nuevo`.
- `AGENTS.md` (modified, fuera del bloque gestionado por DAW) — en "Cómo correr": desde Windows entrar por `http://localhost:8000` (por la IP de la VM devuelve 403), y no poner proxy inverso ni túnel delante de la app mientras no exista HTTPS/login (R-04).
- `tests/conftest.py` (modified) — helper `post_alta(cliente, **campos)` que envía `Origin: http://localhost:8000`.
- `tests/test_alta_movimientos.py` (new) — tests de integración con `TestClient`.

**Logic**
Implementa FR-01, FR-02, FR-04, FR-05 (sobre las rutas reales), FR-06 y FR-07 en la interfaz. El envío es un POST de formulario HTML común (sin `hx-post`), para que el 303 cambie la URL y el 422 se vea sin JavaScript; HTMX solo recarga el selector de clasificación. Los parámetros llegan como `str = Form("")`, así FastAPI nunca devuelve su propio 422 en JSON y todo el parseo lo hace `validar_alta`. Ninguna plantilla usa `|safe` sobre datos del usuario (R-06).

**API contract**
- Method + path: `GET /` — Request: ninguno — Response: 303 `Location: /movimientos/nuevo` — Error codes: 400, 403 — Auth: sin sesión; solo loopback (Block 1).
- Method + path: `GET /movimientos/nuevo` — Request: query `guardado` (str, opcional; `1` muestra el mensaje) — Response: 200 `text/html` con el formulario vacío — Error codes: 400 (Host ajeno), 403 (IP remota) — Auth: sin sesión; solo loopback.
- Method + path: `GET /movimientos/clasificaciones` — Request: query `tipo` (str) — Response: 200 `text/html`, fragmento `<select id="clasificacion">` con las clasificaciones del tipo, o la opción deshabilitada si el tipo no es válido — Error codes: 400, 403 — Auth: sin sesión; solo loopback.
- Method + path: `POST /movimientos` — Request: `application/x-www-form-urlencoded` con `descripcion` (str), `tipo` (str), `monto` (str), `clasificacion` (str), `fecha` (str) — Response: 303 `Location: /movimientos/nuevo?guardado=1` si se guardó; 422 `text/html` con el formulario, los valores escritos y los errores por campo si no — Error codes: 400 (Host ajeno), 403 (IP remota, `Origin` faltante o ajeno), 422 (validación) — Auth: sin sesión; solo loopback + `Origin` del mismo origen.

**Data model**
- Reutiliza `movimientos` del Block 2 — sin cambio de esquema; restricciones como se declararon allí: NOT NULL en todas las columnas, `ck_movimientos_tipo`, `ck_movimientos_signo`, `ck_movimientos_clasificacion`, `eliminado` DEFAULT 0, índice `ix_movimientos_fecha`.

**Input validation**
- Los 5 campos del POST: `str`, por defecto `""`; las reglas son las de `validar_alta` (Block 3), sin duplicarlas en la ruta.
- `guardado` (query): solo el valor `1` muestra el mensaje; cualquier otro se ignora.
- `tipo` (query del fragmento): si no está en `TIPOS`, se devuelve el selector con la opción deshabilitada.

**Error handling**
- Alta inválida (`ErroresValidacion`) — 422 con el formulario re-renderizado: valores escritos conservados (incluido el selector de clasificación del tipo elegido, con la opción marcada) y el mensaje de cada campo; nada se guarda.
- Pedido desde IP remota a cualquier ruta, incluido `/static` — 403 del Block 1; no se muestra el formulario ni se guarda nada.
- POST sin `Origin` o con `Origin` ajeno — 403 del Block 1; nada se guarda.
- Tipo desconocido en el fragmento — 200 con el selector deshabilitado (no es un error para el operador).

**Required tests**
- [ ] test_alta_ac68_registra_egreso — POST AC-68 → 303 a `?guardado=1` y fila con monto -1000 — validates AC-01
- [ ] test_alta_ingreso_registra_monto_positivo — Ingreso 500 ALQUILERES → monto 500 — validates AC-02
- [ ] test_formulario_ofrece_tipos_exactos — el `<select name="tipo">` tiene exactamente Ingreso y Egreso — validates AC-03
- [ ] test_selector_clasificaciones_por_tipo — fragmento con `tipo=Egreso` → las 5 de Egreso; con `tipo=Ingreso` → las 3 de Ingreso — validates AC-03
- [ ] test_selector_tipo_invalido_deshabilitado — `tipo=Otro` → solo la opción deshabilitada (inválido)
- [ ] test_clasificacion_de_otro_tipo_rechazada_422 — Egreso + ALQUILERES → 422, error en clasificación, 0 filas — validates AC-04
- [ ] test_pedido_remoto_rechazado_403 — desde `192.168.1.20`: GET `/movimientos/nuevo`, GET `/static/htmx-2.0.4.min.js` y POST `/movimientos` → 403 y 0 filas — validates AC-05
- [ ] test_post_sin_origin_rechazado_403 — POST válido sin `Origin` → 403, 0 filas (faltante, rechazado)
- [ ] test_guardado_muestra_mensaje_y_formulario_vacio — tras el 303, GET muestra "Movimiento guardado" y los campos vacíos — validates AC-06
- [ ] test_datos_invalidos_rechazados_conservan_valores — monto `abc`, fecha `30/02/2026`, descripción vacía → 422, mensajes de error y valores escritos presentes, 0 filas — validates AC-07
- [ ] test_descripcion_con_script_escapada — descripción `<script>alert(1)</script>` con monto inválido → el 422 la muestra escapada (`&lt;script&gt;`) (R-06, error)
- [ ] test_htmx_hash_verificado — SHA-256 de `app/static/htmx-2.0.4.min.js` igual a la constante (R-10)

**Completion criterion**
Los 12 tests pasan, `pytest` completo pasa, y el formulario guarda un movimiento desde el navegador de Windows en `http://localhost:8000`.

## Final verification
- `pytest` pasa completo (39 tests de los 4 bloques) y `validate_spec.py --tier FEATURE` pasa sobre este documento.
- Desde cero: `uv venv`, `uv pip install -r requirements.txt`, `cp .env.example .env` + `SECRET_KEY`, `alembic upgrade head`, `uvicorn app.main:app --host 0.0.0.0`.
- Verificación manual en este WSL2 (modo NAT): navegador de Windows en `http://localhost:8000` → formulario; cargar el caso AC-68 → "Movimiento guardado" y la fila en `movimientos.db` con monto -1000; por `http://<IP de la VM>:8000` → 403.
- `grep` sin credenciales en el código; `.env` y `movimientos.db` no aparecen en `git status`.
