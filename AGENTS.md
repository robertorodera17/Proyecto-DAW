# AGENTS.md

## Propósito
App web para que un operador cargue, modifique y dé de baja movimientos de ingreso/egreso
de la empresa. A las 17 h envía por mail a los socios los movimientos del día.

## Stack
- Python 3.12 · FastAPI 0.168 (Starlette 1.10) · Uvicorn
- Jinja2 + HTMX (sin SPA)
- SQLite · SQLAlchemy 2.x · Alembic
- Clasificación: reglas por palabra clave sobre la descripción (AC-01..05 egresos, AC-06..08 ingresos);
  si no hay coincidencia, elige el operador; la clasificación debe ser válida para el signo del monto (AC-09/10)
- Mail: SMTP (`smtplib`) disparado por APScheduler a las 17:00 de Argentina
- Secretos en `.env`; contraseñas con hash bcrypt (`passlib` 1.7.4 con `bcrypt==4.0.1` fijado:
  passlib falla con bcrypt 4.1 o posterior)
- Tests: pytest

## Architecture conventions
  ** Cómo correr **
   ```bash
     uv venv .venv --python 3.12 && source .venv/bin/activate
     uv pip sync requirements.lock          # el .venv de uv no trae pip: `pip install` no funciona
     [ -f .env ] || cp .env.example .env    # y completar SECRET_KEY (ver abajo)
     alembic upgrade head
     python -m app.operadores alta RO "Nombre" mail@empresa.com
     python -m app.socios alta "Nombre" mail@empresa.com
     uvicorn app.main:app --reload --host 0.0.0.0   # http://localhost:8000
     pytest
     ```

   - `SECRET_KEY` firma la cookie de sesión y es obligatoria: sin ella la app no arranca. Generarla con
     `python -c "import secrets; print(secrets.token_urlsafe(32))"` y pegarla en `.env`.
   - Los operadores se dan de alta solo por consola (`python -m app.operadores alta SIGLA "Nombre" mail`),
      sin contraseña: la definen en su primer ingreso. La sigla es única y se guarda en mayúsculas.
    - Los socios también se dan de alta solo por consola (`python -m app.socios alta "Nombre" mail`). No tienen
      login: solo reciben el mail diario. No se admiten dos socios con el mismo mail.
    - `--host 0.0.0.0` hace falta en WSL: sin él, el navegador de Windows no llega a la app.
    - Instalar siempre con `uv pip sync requirements.lock` (dependencias directas y transitivas fijadas).
      `requirements.txt` no se instala: es la fuente desde la que se regenera el lock.
    - Desde Windows entrar por `http://localhost:8000`. Por `http://<IP de la VM de WSL>:8000` la app
      responde 403 (el pedido llega desde la IP del gateway de Windows, no como loopback): mientras no
      haya login solo atiende pedidos de la propia máquina (127.0.0.1 / ::1).
    - No poner un proxy inverso ni un túnel (nginx, ngrok, `ssh -R`, `netsh interface portproxy` de Windows…)
      delante de la app mientras no existan HTTPS y login (R-04): todo pedido llegaría como 127.0.0.1 y
      el filtro de loopback dejaría pasar a cualquiera.
    - La app no arranca con la base sin migrar ("La base no está migrada: correr alembic upgrade head").
      Con `--reload` eso no se nota: la consola de uvicorn sigue viva y parece andar, pero la app no
      atiende pedidos, y correr `alembic upgrade head` después no la reinicia (`--reload` solo mira
      archivos `.py`). Hay que cortar uvicorn (Ctrl+C) y volver a arrancarlo.
    - Desde otra PC de la red la app solo responde por HTTPS (FR-035); por HTTP devuelve 403. Para usarla
      en la red, poner `TLS_CERT` y `TLS_KEY` en `.env` y arrancar con
      `uvicorn app.main:app --host 0.0.0.0 --ssl-certfile "$TLS_CERT" --ssl-keyfile "$TLS_KEY"`.
      Desde la propia máquina (incluido el navegador de Windows con WSL) alcanza HTTP.
    - Los tests crean la app con `crear_app(iniciar_programador=False)`: así no se programa ni se manda
      ningún mail mientras corren.

    ** Mail diario a los socios **
    - Se manda solo a las 17:00 de Argentina, un mail por socio. Si la app arranca entre las 17:00 y las 18:00
      sin h aberlo mandado, lo manda al arrancar. Cada día enviado queda en la tabla `envios_diarios`, así que
      un reinicio no lo repite.
    - Configuración SMTP en `.env`. Para Gmail:
     ```
     SMTP_HOST=smtp.gmail.com
     SMTP_PORT=587
     SMTP_USER=cuenta@gmail.com
     SMTP_PASSWORD=contraseña-de-aplicación   # 16 caracteres, de https://myaccount.google.com/apppasswords
     SMTP_FROM=cuenta@gmail.com               # Gmail exige que sea igual a SMTP_USER
     SMTP_SEGURIDAD=starttls                  # starttls | ssl | ninguna
     ```
  Formato `CLAVE=valor`, sin espacios ni comillas. Después de cambiar `.env` hay que reiniciar uvicorn:
  `--reload` solo detecta cambios en archivos `.py`.
 envío manual (para probar o para reenviar un día que falló): `python -m app.mail enviar [--fecha AAAA-MM-DD]`.
- Probar sin mandar nada a internet: `uvx --from aiosmtpd==1.4.6 aiosmtpd -n -l 127.0.0.1:1025` en una
  terminal, y en otra `SMTP_HOST=127.0.0.1 SMTP_PORT=1025 SMTP_SEGURIDAD=ninguna SMTP_FROM=app@empresa.com SMTP_USER= SMTP_PASSWORD= python -m app.mail enviar`.
  Las variables que no se pisan en el comando salen de `.env`: sin `SMTP_USER=` vacío, intenta loguearse en el
  servidor de prueba con la cuenta de Gmail y falla.
- Los resultados y errores del envío salen en la consola de uvicorn, con hora de Argentina.

** Qué NO hacer **
- No borrar movimientos físicamente: la baja es lógica, con el campo "eliminado" (RF-12).
- No poner contraseñas, API keys ni credenciales SMTP en el código ni en el repo; van en `.env` (RNF-04).
- No integrar bancos ni billeteras virtuales (FA-02/03).
- No usar `date.today()` ni `datetime.now()` sin zona: "hoy" es `app.fechas.hoy()`, en hora de Argentina.
- No agregar rutas públicas por fuera de `RUTAS_PUBLICAS` (`app/main.py`): todo lo demás exige sesión (RF-21).
- No levantar dos copias de la app contra la misma base en producción: cada una tiene su programador de mails.

## Domain glossary
   Movimientos : Ingreso y egreso de dinero.
   Ingreso  : Monto en positivo y clasificado.
   Egreso    : Monto en negativo y clasificado.
   Monto : valor negativo en egreso y valor positivo en ingreso.
   Clasificación : Ingreso -> SERVICIOS-PRESTADOS, ALQUILERES y FINANCIEROS
                   Egreso -> SUELDOS, IMPUESTOS-TASAS, VIATICOS, PAGO-PROVEEDORES y TURISMO.

   

<!-- BEGIN DAW (managed by DAW — do not edit by hand) -->
# DAW — Dilux Agentic Workflow

This repo uses **DAW**: an agent-driven development pipeline with the phases
`CLASSIFY → DEFINE → PLAN → CODE → VERIFY → CLOSEOUT`.

Before answering, read `.daw/orchestrator.md` and run its Boot Sequence. It is a strict state
machine: it decides what you are allowed to do based on the phase recorded in `daw/tickets/<ID>/state.json`.

The project's own context — stack, architecture, domain — is elsewhere in this file. It lives here,
in `AGENTS.md`, and not in any one tool's file, on purpose: it is tool-agnostic and comes along
unchanged when the pipeline is ported to another agent.
<!-- END DAW -->
