"""Entorno de Alembic: de dónde sale la URL de la base y qué metadata se compara.

URL: `sqlalchemy.url` si alguien la definió en la configuración (los tests, sobre su base temporal);
si no, `cargar_config().database_url` (DATABASE_URL de `.env`, o movimientos.db en la raíz). Así la
URL nunca queda escrita en alembic.ini ni en el repositorio.
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.config import cargar_config
from app.modelos import Base

config = context.config

# Logging de la línea de comandos. Quien llama desde código (los tests) lo desactiva con
# `attributes["configurar_logging"] = False`: `fileConfig` reemplaza los handlers del logger raíz.
if config.config_file_name is not None and config.attributes.get("configurar_logging", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or cargar_config().database_url


def run_migrations_offline() -> None:
    """Modo offline (`--sql`): genera el SQL sin conectarse."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Modo online: se conecta a la base y aplica las migraciones."""
    conectable = engine_from_config(
        {"sqlalchemy.url": _url()},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with conectable.connect() as conexion:
        context.configure(
            connection=conexion,
            target_metadata=target_metadata,
            # SQLite no tiene ALTER TABLE completo: las migraciones futuras recrean la tabla.
            render_as_batch=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
