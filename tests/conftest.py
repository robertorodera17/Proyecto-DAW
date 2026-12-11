"""Fixtures comunes de los tests.

`app.main` crea la app a nivel de módulo (`app = crear_app()`), y eso lee `.env`. Antes de que
nada lo importe, este archivo:

- define `SECRET_KEY` y `DATABASE_URL` de prueba en `os.environ`, asignándolas directamente (no con
  `setdefault`) para que una variable del shell del desarrollador no se filtre en los tests;
- apunta el `.env` por defecto de `app.config` a un archivo que no existe, para que el `.env` real
  del desarrollador no cargue en el proceso de los tests ninguna otra variable (SMTP_*, TLS_*...).
  `cargar_config()` sin argumentos sigue leyendo el `.env` de la raíz en producción.

`app.main` se importa recién dentro del fixture `cliente`, cuando todo eso ya está hecho.

Acá van solo fixtures: las constantes y funciones que otros archivos de tests importan están en
`tests/ayudas.py` (pytest desaconseja importar de `conftest.py`).
"""

import atexit
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.config
from app.config import Config
from app.db import crear_engine, crear_fabrica_sesiones
from tests.ayudas import BASE_URL, CLIENTE_LOCAL, migrar

os.environ["SECRET_KEY"] = "clave-de-prueba-no-usar-en-produccion"
os.environ["DATABASE_URL"] = "sqlite://"

_DIR_SIN_ENV = tempfile.mkdtemp(prefix="tests-sin-env-")
atexit.register(shutil.rmtree, _DIR_SIN_ENV, ignore_errors=True)
app.config.ARCHIVO_ENV = Path(_DIR_SIN_ENV) / ".env"  # no existe: nada que cargar


@pytest.fixture
def url_base() -> str:
    """URL con la que entra el cliente de prueba (y origen válido para `Origin`)."""
    return BASE_URL


@pytest.fixture
def cliente_local() -> tuple[str, int]:
    """Dirección (IP, puerto) de la conexión del cliente de prueba: la propia máquina."""
    return CLIENTE_LOCAL


@pytest.fixture
def config_prueba(tmp_path) -> Config:
    """Configuración de prueba con una base SQLite propia de cada test, ya migrada a `head`."""
    config = Config(
        secret_key="clave-de-prueba-no-usar-en-produccion",
        database_url=f"sqlite:///{tmp_path / 'prueba.db'}",
    )
    migrar(config.database_url)
    return config


@pytest.fixture
def engine(config_prueba) -> Iterator[Engine]:
    """Engine sobre la base migrada de `config_prueba`; se desecha al terminar el test."""
    engine = crear_engine(config_prueba.database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def fabrica(engine) -> sessionmaker[Session]:
    """Fábrica de sesiones sobre `engine`, como la que `crear_app` guarda en `app.state`."""
    return crear_fabrica_sesiones(engine)


@pytest.fixture
def cliente(config_prueba) -> Iterator[TestClient]:
    """Cliente HTTP que entra como el navegador de la propia máquina (loopback).

    Entra con `with`: corre el arranque de la app (la comprobación de que la base está en `head`)
    y su apagado. Al terminar desecha el engine, para no dejar conexiones abiertas a la base
    temporal del test.
    """
    from app.main import crear_app  # recién acá: ver el docstring del módulo

    aplicacion = crear_app(config_prueba, iniciar_programador=False)
    try:
        with TestClient(aplicacion, base_url=BASE_URL, client=CLIENTE_LOCAL) as cliente_http:
            yield cliente_http
    finally:
        aplicacion.state.engine.dispose()
