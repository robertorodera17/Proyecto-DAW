"""Conexión a la base: engine, fábrica de sesiones y la dependencia de FastAPI que las reparte.

`crear_app` (app/main.py) crea el engine y la fábrica una sola vez y los guarda en `app.state`; las
rutas piden la sesión con `Depends(obtener_sesion)`. El esquema lo crea Alembic
(`alembic upgrade head`), nunca `create_all`; el arranque de la app comprueba que la base esté en
`head` (`verificar_migracion`).
"""

from collections.abc import Iterator

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import BASE_DIR

# La misma carpeta que `script_location` en alembic.ini.
CARPETA_ALEMBIC = BASE_DIR / "alembic"
MENSAJE_BASE_SIN_MIGRAR = "La base no está migrada: correr alembic upgrade head"
MENSAJE_REVISION_DESCONOCIDA = (
    "La base está en una revisión desconocida para este código: usar la versión del código que "
    "corresponde a esa base o restaurar un respaldo"
)


class BaseSinMigrar(RuntimeError):
    """La base no está en la revisión `head` de Alembic: la app no debe arrancar."""


class BaseEnRevisionDesconocida(BaseSinMigrar):
    """La base está en una revisión que no existe en `alembic/versions` (p. ej. la migró una versión
    más nueva del código): `alembic upgrade head` no la arregla."""


def crear_engine(url: str) -> Engine:
    """Engine para `url`. No abre ninguna conexión todavía (ver `verificar_conexion`)."""
    opciones = {}
    if url.startswith("sqlite"):
        # Uvicorn atiende las rutas síncronas en un pool de hilos: la conexión de SQLite tiene que
        # poder usarse desde un hilo distinto del que la creó.
        opciones["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **opciones)


def crear_fabrica_sesiones(engine: Engine) -> sessionmaker[Session]:
    """Fábrica de sesiones ligada a `engine`."""
    return sessionmaker(bind=engine)


def _url_segura(engine: Engine) -> str:
    """La URL de la base para mensajes: con la contraseña oculta, nunca credenciales (NFR-01)."""
    return engine.url.render_as_string(hide_password=True)


def verificar_conexion(engine: Engine) -> None:
    """Abre y cierra una conexión, para que una base inaccesible se note al arrancar.

    Si falla, propaga el `OperationalError` original con un detalle que nombra la base (la URL con
    la contraseña oculta: nunca credenciales en el mensaje).
    """
    try:
        with engine.connect():
            pass
    except OperationalError as error:
        error.add_detail(f"No se pudo abrir la base de datos {_url_segura(engine)}")
        raise


def verificar_migracion(engine: Engine) -> None:
    """Comprueba que la base esté en la revisión `head` de las migraciones del proyecto.

    Si no lo está, lanza una excepción con qué hacer y qué base es, en vez de dejar que el primer
    pedido dé un 500:

    - `BaseSinMigrar` si la base no tiene revisión o tiene una anterior (nadie corrió
      `alembic upgrade head`, o se bajó con `downgrade`);
    - `BaseEnRevisionDesconocida` si tiene una revisión que no está en `alembic/versions`.

    Lee las revisiones de `alembic/versions` sin ejecutar `alembic/env.py` y sin pasar por
    `alembic.ini` (cuyo `prepend_sys_path` agregaría la raíz a `sys.path` en cada arranque).
    """
    scripts = ScriptDirectory(str(CARPETA_ALEMBIC))
    esperadas = set(scripts.get_heads())
    with engine.connect() as conexion:
        actuales = set(MigrationContext.configure(conexion).get_current_heads())

    if actuales != esperadas:
        desconocidas = actuales - {revision.revision for revision in scripts.walk_revisions()}
        if desconocidas:
            raise BaseEnRevisionDesconocida(
                f"{MENSAJE_REVISION_DESCONOCIDA} (base {_url_segura(engine)}: revisión "
                f"{', '.join(sorted(desconocidas))})"
            )
        raise BaseSinMigrar(
            f"{MENSAJE_BASE_SIN_MIGRAR} (base {_url_segura(engine)}: revisión actual "
            f"{', '.join(sorted(actuales)) or 'ninguna'}, se espera {', '.join(sorted(esperadas))})"
        )


def obtener_sesion(request: Request) -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión de la fábrica de `app.state`, cerrada al terminar."""
    fabrica: sessionmaker[Session] = request.app.state.fabrica_sesiones
    with fabrica() as sesion:
        yield sesion
