"""Constantes y funciones auxiliares de los tests.

Viven acá y no en `conftest.py` porque otros archivos de tests las importan: pytest desaconseja
importar de `conftest.py`, que queda solo para fixtures (y para preparar el entorno de los tests).

Importar este módulo no importa `app.main` (ver el docstring de `tests/conftest.py`).
"""

from alembic.command import upgrade as alembic_upgrade
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import BASE_DIR
from app.modelos import Movimiento

BASE_URL = "http://localhost:8000"
CLIENTE_LOCAL = ("127.0.0.1", 50000)


def config_alembic(database_url: str) -> AlembicConfig:
    """Configuración de Alembic (el `alembic.ini` del proyecto) apuntada a `database_url`."""
    configuracion = AlembicConfig(str(BASE_DIR / "alembic.ini"))
    # configparser interpola `%`: se escapa para que una ruta con `%` no rompa la URL.
    configuracion.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    # Sin `fileConfig`: reconfigurar el logging en medio de los tests pisaría los handlers de
    # pytest (caplog) y el logger `app`.
    configuracion.attributes["configurar_logging"] = False
    return configuracion


def migrar(database_url: str) -> None:
    """`alembic upgrade head` sobre `database_url`, con el `alembic.ini` del proyecto.

    El esquema de los tests sale siempre de la migración, nunca de `create_all`: así los tests
    ejercitan las mismas tablas y restricciones que producción.
    """
    alembic_upgrade(config_alembic(database_url), "head")


def post_alta(cliente: TestClient, **campos: str) -> Response:
    """POST del formulario de alta (`/movimientos`) desde el propio origen, como el navegador.

    Envía exactamente los campos recibidos (los que falten no viajan) con `Origin:
    http://localhost:8000`, y NO sigue el 303: el test ve la redirección tal cual.
    """
    return cliente.post(
        "/movimientos", data=campos, headers={"Origin": BASE_URL}, follow_redirects=False
    )


def cantidad_filas(fabrica: sessionmaker[Session]) -> int:
    """Cuántos movimientos hay en la base (también los dados de baja), con una sesión nueva."""
    with fabrica() as sesion:
        return sesion.scalar(select(func.count()).select_from(Movimiento))
