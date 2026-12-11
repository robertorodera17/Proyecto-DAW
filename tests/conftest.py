"""Fixtures comunes de los tests.

`app.main` crea la app a nivel de módulo (`app = crear_app()`), y eso lee `.env`. Antes de que
nada lo importe, este archivo:

- define `SECRET_KEY` y `DATABASE_URL` de prueba en `os.environ`, asignándolas directamente (no con
  `setdefault`) para que una variable del shell del desarrollador no se filtre en los tests;
- apunta el `.env` por defecto de `app.config` a un archivo que no existe, para que el `.env` real
  del desarrollador no cargue en el proceso de los tests ninguna otra variable (SMTP_*, TLS_*...).
  `cargar_config()` sin argumentos sigue leyendo el `.env` de la raíz en producción.

`app.main` se importa recién dentro del fixture `cliente`, cuando todo eso ya está hecho.
"""

import atexit
import os
import shutil
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.config
from app.config import Config

os.environ["SECRET_KEY"] = "clave-de-prueba-no-usar-en-produccion"
os.environ["DATABASE_URL"] = "sqlite://"

_DIR_SIN_ENV = tempfile.mkdtemp(prefix="tests-sin-env-")
atexit.register(shutil.rmtree, _DIR_SIN_ENV, ignore_errors=True)
app.config.ARCHIVO_ENV = Path(_DIR_SIN_ENV) / ".env"  # no existe: nada que cargar

BASE_URL = "http://localhost:8000"
CLIENTE_LOCAL = ("127.0.0.1", 50000)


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
    """Configuración de prueba con una base SQLite propia de cada test."""
    return Config(
        secret_key="clave-de-prueba-no-usar-en-produccion",
        database_url=f"sqlite:///{tmp_path / 'prueba.db'}",
    )


@pytest.fixture
def cliente(config_prueba) -> TestClient:
    """Cliente HTTP que entra como el navegador de la propia máquina (loopback)."""
    from app.main import crear_app  # recién acá: ver el docstring del módulo

    return TestClient(
        crear_app(config_prueba, iniciar_programador=False),
        base_url=BASE_URL,
        client=CLIENTE_LOCAL,
    )
