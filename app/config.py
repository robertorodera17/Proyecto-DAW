"""Configuración de la app, leída de `.env` y del entorno.

Los secretos viven solo en `.env` (fuera del repositorio, NFR-01 / RNF-04). `SECRET_KEY` es
obligatoria: sin ella la app no arranca. El secreto nunca se imprime ni se registra.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ARCHIVO_ENV = BASE_DIR / ".env"

MENSAJE_FALTA_SECRET_KEY = (
    "Falta SECRET_KEY en .env; generarla con "
    'python -c "import secrets; print(secrets.token_urlsafe(32))"'
)


class ConfigError(Exception):
    """La configuración no permite arrancar la app."""


@dataclass(frozen=True)
class Config:
    # repr=False: que un print o un log del objeto no muestre el secreto.
    secret_key: str = field(repr=False)
    database_url: str


def _url_por_defecto() -> str:
    # Ruta absoluta anclada a la raíz del proyecto: no depende del directorio de trabajo.
    return f"sqlite:///{BASE_DIR / 'movimientos.db'}"


def cargar_config(archivo_env: Path | None = None) -> Config:
    """Carga la configuración desde `.env` (sin pisar variables ya definidas) y el entorno.

    `archivo_env` permite a los tests apuntar a otro archivo; por defecto, `.env` de la raíz.
    Lanza `ConfigError` si `SECRET_KEY` falta o está vacía.
    """
    load_dotenv(archivo_env if archivo_env is not None else ARCHIVO_ENV, override=False)

    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if not secret_key:
        raise ConfigError(MENSAJE_FALTA_SECRET_KEY)

    database_url = os.environ.get("DATABASE_URL", "").strip() or _url_por_defecto()
    return Config(secret_key=secret_key, database_url=database_url)
