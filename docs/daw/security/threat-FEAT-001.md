# Threat model FEAT-001: Alta de movimientos (RF-01)

| Field | Value |
|-------|-------|
| Ticket | FEAT-001 |
| Spec | docs/daw/specs/spec-FEAT-001.md |
| Tier | FEATURE |
| Date | 2026-12-11 |

## Components
| Component | Source in the spec |
|---|---|
| `app/seguridad.py` | Block 1 (filtro solo-loopback, `TrustedHostMiddleware`, verificación de `Origin` en POST, cabeceras anti-framing) |
| `app/config.py` | Block 1 (lee `SECRET_KEY` y `DATABASE_URL` de `.env`) |
| `app/db.py` | Block 2 (engine y sesiones sobre el archivo SQLite `movimientos.db`, tabla creada por la migración `0001_crear_movimientos`) |
| `app/movimientos.py` (parseo, validación, signo y guardado del alta) | Block 3 |
| `app/rutas_movimientos.py` | Block 4 (`GET /movimientos/nuevo`, `GET /movimientos/clasificaciones`, `POST /movimientos` y sus plantillas Jinja2) |
| `app/static/htmx-2.0.4.min.js` | Block 4 (dependencia de terceros servida localmente) |

## Trust boundaries
- Red local (otras PCs, incluida la IP del gateway de Windows `172.21.160.1` cuando se entra por la IP de la VM) → uvicorn escuchando en `0.0.0.0:8000`: cualquier pedido HTTP; el filtro solo-loopback de `app/seguridad.py` lo corta con 403 antes de llegar a una ruta.
- Navegador del operador (loopback, confiable) ↔ páginas web de terceros abiertas en ese mismo navegador (no confiables): pueden disparar pedidos a `http://127.0.0.1:8000` (CSRF), encuadrar la app en un iframe (clickjacking) o resolver un dominio propio a 127.0.0.1 (DNS rebinding).
- Formulario del navegador → `POST /movimientos`: datos escritos por el operador (descripción, tipo, monto, clasificación, fecha), no confiables hasta que `app/movimientos.py` los valida.
- `app/movimientos.py` → SQLite (`movimientos.db`): el movimiento validado cruza hacia el almacenamiento persistente; las restricciones `CHECK` de la migración son la segunda línea de defensa.
- Sistema de archivos (`.env`) → `app/config.py`: el secreto entra a la memoria del proceso al arrancar.

## STRIDE analysis
### `app/seguridad.py`
- **Spoofing:** un pedido desde otra PC no puede hacerse pasar por local: el filtro mira `scope["client"]` (IP de la conexión TCP, no una cabecera), normaliza `::ffff:127.0.0.1` y rechaza `client=None` (R-03). Uvicorn se arranca con su valor por defecto `forwarded_allow_ips=127.0.0.1`, así que solo un proceso local podría reescribir la IP con `X-Forwarded-For`, y eso solo puede volverla remota (falla hacia el 403). Queda prohibido poner un proxy inverso o túnel delante (R-04).
- **Tampering:** el filtro no modifica el pedido; la verificación de `Origin` impide que una página de terceros envíe un POST que altere la base (R-01).
- **Repudiation:** cada 403 se registra en la consola de uvicorn con hora de Argentina, IP de origen, método y ruta.
- **Information Disclosure:** el 403 lleva un cuerpo fijo ("Acceso permitido solo desde esta máquina") sin datos de la app; `TrustedHostMiddleware` con `localhost`, `127.0.0.1` y `[::1]` impide que una página por DNS rebinding lea respuestas (R-02).
- **Denial of Service:** el filtro es una comparación en memoria, O(1); no agrega costo apreciable. Un flood desde la red recibe 403 sin tocar la base.
- **Elevation of Privilege:** queda prohibido en la spec agregar a una lista blanca la IP del gateway o rangos privados (`172.16.0.0/12`, `192.168.0.0/16`, `10.0.0.0/8`): eso le daría a cualquier PC de la red el mismo acceso que el operador local (R-03). `RUTAS_PUBLICAS` no exime del filtro de loopback.

### `app/config.py`
- **Spoofing:** no aplica: la configuración no autentica a nadie en este ticket.
- **Tampering:** quien puede escribir `.env` ya tiene la cuenta del operador; fuera del alcance de la app. `DATABASE_URL` se ancla a la raíz del proyecto para que un cambio de directorio de trabajo no apunte a otra base.
- **Repudiation:** el arranque registra qué base se abrió (ruta, sin credenciales).
- **Information Disclosure:** `SECRET_KEY` nunca se imprime ni se registra; `.env` está en `.gitignore` y solo `.env.example` (con un valor de ejemplo que no sirve) se versiona (R-09).
- **Denial of Service:** sin `SECRET_KEY` la app no arranca, que es el comportamiento que pide AGENTS.md; el error dice qué variable falta y cómo generarla.
- **Elevation of Privilege:** no aplica: no hay roles ni permisos en este ticket.

### `app/db.py`
- **Spoofing:** no aplica: SQLite es un archivo local sin autenticación de red.
- **Tampering:** solo consultas parametrizadas de SQLAlchemy (sin SQL armado con texto del usuario) (R-05); restricciones `CHECK` de tipo, clasificación por tipo y signo del monto, para que ni un pedido que se salteara el servicio deje un estado incoherente.
- **Repudiation:** cada movimiento guarda `creado_en` con hora de Argentina (`app.fechas.ahora()`).
- **Information Disclosure:** el archivo `*.db` está en `.gitignore`, así que nunca llega al repositorio; vive en el disco del operador con los permisos de su usuario.
- **Denial of Service:** un monto mayor que 2^63−1 desbordaría el entero de SQLite; el servicio lo rechaza antes como error de campo (R-07).
- **Elevation of Privilege:** no aplica: la base no tiene usuarios ni permisos propios.

### `app/movimientos.py`
- **Spoofing:** no aplica: no hay identidad en este ticket (ver R-08).
- **Tampering:** todo valor del formulario se trata como texto no confiable: monto `^[0-9]+$` ASCII (rechaza `+5`, `1_000`, `１２`, `²`), fecha `dd/mm/aaaa` con `strptime`, tipo y clasificación contra los conjuntos cerrados de `app/dominio.py`, pertenencia de la clasificación al tipo aunque el pedido no venga del formulario (FR-04).
- **Repudiation:** cada alta exitosa se registra en la consola de uvicorn con hora de Argentina, id del movimiento e IP de origen (R-08).
- **Information Disclosure:** los errores son mensajes por campo; ninguna excepción interna llega al navegador (`debug=False`) (R-11).
- **Denial of Service:** ver R-07 (desborde del monto); el resto del parseo es lineal sobre campos cortos.
- **Elevation of Privilege:** no aplica: el servicio no expone operaciones privilegiadas.

### `app/rutas_movimientos.py`
- **Spoofing:** las rutas solo son alcanzables pasando por `app/seguridad.py` (loopback + Host + Origin).
- **Tampering:** `POST /movimientos` exige `Origin` igual al propio origen del pedido; sin `Origin`, o con otro, devuelve 403 sin guardar (R-01). Los parámetros llegan como `str = Form("")` para que todo el parseo lo haga el servicio.
- **Repudiation:** cubierto por el registro del servicio.
- **Information Disclosure:** autoescape de Jinja2 activo en todas las plantillas `.html` y prohibido `|safe` sobre datos del usuario: una descripción con `<script>` re-renderizada tras un error (FR-07) se muestra como texto (R-06).
- **Denial of Service:** las rutas son síncronas y cortas; el límite real es el filtro de loopback.
- **Elevation of Privilege:** cabeceras `X-Frame-Options: DENY` y `Content-Security-Policy: frame-ancestors 'none'` en toda respuesta: una página de terceros no puede encuadrar el formulario y hacer que el operador haga click en "Guardar" sin saberlo (clickjacking, R-12).

### `app/static/htmx-2.0.4.min.js`
- **Spoofing:** se sirve desde el propio servidor; no hay CDN que suplantar.
- **Tampering:** el archivo se versiona en el repo, con la versión en el nombre y su SHA-256 anotado en la spec; se verifica contra el publicado por el proyecto antes de agregarlo (R-10).
- **Repudiation:** no aplica: archivo estático.
- **Information Disclosure:** al no usar CDN, el navegador no avisa a terceros de cada visita.
- **Denial of Service:** no aplica: archivo estático pequeño detrás del mismo filtro.
- **Elevation of Privilege:** HTMX se usa solo para recargar el selector de clasificación (`hx-get`); el envío del alta es un POST de formulario HTML común, así que no se usan extensiones ni `hx-on` con código.

## Data classification
| Data | Class | At rest | In transit |
|---|---|---|---|
| Movimiento (descripción, tipo, monto, clasificación, fecha, creado_en) | financial | archivo SQLite fuera del repositorio (`*.db` en `.gitignore`), con los permisos del usuario del operador; sin cifrado de aplicación | solo por loopback (127.0.0.1/::1), no sale de la máquina; desde la red se rechaza con 403 antes de mostrar o recibir datos |
| `SECRET_KEY` | credentials | en `.env`, fuera del repositorio (`.gitignore`), permisos 600 recomendados en `.env.example`; texto plano, sin cifrado de aplicación (ver R-09) | no se transmite nunca: se lee del disco local al arrancar y no viaja por la red ni se registra |
| IP de origen en los registros de consola | public | solo en la salida de la consola de uvicorn, no se persiste | no se transmite |

## Risks and mitigations
| ID | Risk | STRIDE | Likelihood | Impact | Mitigation |
|---|---|---|---|---|---|
| R-01 | CSRF: una página de terceros abierta en el navegador del operador envía un POST de formulario a `http://127.0.0.1:8000/movimientos` y registra un movimiento contable falso | T | M | H | `POST` exige cabecera `Origin` igual al origen del pedido (`http://localhost:8000` / `http://127.0.0.1:8000`); sin `Origin` o con otro → 403 sin guardar. Tests: POST con `Origin` ajeno y sin `Origin` → 403 y 0 filas |
| R-02 | DNS rebinding: un dominio del atacante resuelve a 127.0.0.1 y su página lee respuestas de la app | I | L | M | `TrustedHostMiddleware(allowed_hosts=["localhost", "127.0.0.1", "[::1]"])`; test con `Host: evil.example` → 400 |
| R-03 | Acceso desde otra PC de la red (la app escucha en `0.0.0.0`) o lista blanca indebida de la IP del gateway | S | H | H | Filtro estrictamente loopback sobre `scope["client"]`, `client=None` → 403, normalización de IPv4 mapeada; prohibición escrita en la spec de listas blancas de rangos privados; verificación manual en WSL NAT: `localhost` → 200 y `172.21.x` → 403 (probado en PLAN: llegan como 127.0.0.1 y 172.21.160.1) |
| R-04 | Un proxy inverso o túnel local delante de la app hace que todo pedido parezca 127.0.0.1 y anula el filtro | S | L | H | La spec y la documentación prohíben poner un proxy o túnel delante hasta el ticket de HTTPS/login; uvicorn sin `--forwarded-allow-ips` extra |
| R-05 | Inyección SQL desde la descripción | T | L | H | Solo ORM/consultas parametrizadas de SQLAlchemy; prohibido SQL armado con texto |
| R-06 | XSS almacenado o reflejado vía descripción | I | M | M | Autoescape de Jinja2 activo, prohibido `\|safe` con datos del usuario; test con `<script>` en la descripción re-renderizada tras error |
| R-07 | Monto mayor que 2^63−1 provoca un desborde en SQLite y un error 500 | D | L | L | Validar `^[0-9]+$` y rechazar como error del campo monto si supera 9.223.372.036.854.775.807 |
| R-08 | Sin login no se puede saber quién cargó un movimiento | R | M | L | Registro de cada alta (hora de Argentina, id, IP) y `creado_en`; la identidad del operador llega con el ticket de login (RF-18..21), decisión del usuario registrada en el PRD |
| R-09 | `SECRET_KEY` en texto plano en `.env` podría filtrarse si se copia el archivo o se lo sube al repo | I | L | M | `.env` en `.gitignore`, `.env.example` sin valor real, nunca se registra; el texto plano en disco está en "Accepted risks" |
| R-10 | Archivo de HTMX alterado o de origen dudoso | T | L | M | Versión fijada en el nombre, SHA-256 anotado en la spec y verificado; versiones fijadas en `requirements.txt` |
| R-11 | Trazas de error con detalles internos llegan al navegador | I | L | L | `debug=False`; el parseo convierte toda entrada inválida en errores de campo (422 con formulario), sin excepciones sin manejar |
| R-12 | Clickjacking: una página de terceros encuadra el formulario y hace que el operador guarde sin darse cuenta (el POST encuadrado sale con el `Origin` propio y pasaría R-01) | E | M | H | `X-Frame-Options: DENY` y `Content-Security-Policy: frame-ancestors 'none'` en toda respuesta; test que verifica ambas cabeceras |

## Accepted risks
### R-09
- **Accepted by:** RODERA Roberto (usuario y responsable del repositorio), aprobado por mensaje el 2026-12-11 durante PLAN
- **Justification:** Convención del proyecto (AGENTS.md, RNF-04): los secretos viven en `.env`, fuera del repositorio. La app es de un solo operador y solo atiende a la propia máquina; en este ticket `SECRET_KEY` se exige pero todavía no firma nada (no hay sesiones). Mitigado parcialmente: `.env` en `.gitignore`, nunca se registra, permisos 600 recomendados en `.env.example`.
- **Review conditions:** Se revisa en el ticket de login (RF-18..21), cuando `SECRET_KEY` empiece a firmar la cookie de sesión, o antes si la app pasa a atender pedidos desde otras máquinas de la red.

## Supply chain
Dependencias nuevas, todas fijadas por versión exacta en `requirements.txt`: `fastapi`, `uvicorn`, `jinja2`, `python-multipart`, `sqlalchemy`, `alembic`, `python-dotenv`, `tzdata`, y para tests `pytest` y `httpx`. HTMX 2.0.4 se versiona como archivo estático con su SHA-256 anotado en la spec (R-10). No se agregan `passlib`/`bcrypt` en este ticket; cuando lleguen con el login, `bcrypt==4.0.1` queda fijado (AGENTS.md). El SAST de CODE revisa las dependencias.

## Availability
La app atiende solo a la propia máquina (R-03), así que no hay tráfico externo que pueda degradarla: un flood desde la red recibe 403 en el filtro sin tocar la base. El único vector local identificado es el desborde del monto (R-07), mitigado con validación. Un operador, unos 200 movimientos por día: no hay requisito de capacidad que justifique límites de tasa en este ticket.
