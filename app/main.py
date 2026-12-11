"""Punto de entrada de la app: `uvicorn app.main:app`."""

from fastapi import FastAPI

from app.config import Config, cargar_config
from app.registro import configurar_registro
from app.seguridad import (
    HOSTS_PERMITIDOS,
    CabecerasSeguridad,
    FiltroLoopback,
    HostPermitido,
    VerificarOrigen,
    error_interno,
)

# Rutas que no exigirán sesión. Reservada para el login (RF-21): hoy no hay sesión ni rutas
# públicas. Estar acá NUNCA exime del filtro de loopback ni de las demás capas de `app.seguridad`.
RUTAS_PUBLICAS: frozenset[str] = frozenset()


def crear_app(config: Config | None = None, iniciar_programador: bool = True) -> FastAPI:
    """Fábrica de la app.

    `config`: si no se pasa, se carga de `.env` / entorno (`ConfigError` si falta `SECRET_KEY`).
    `iniciar_programador`: reservado para el programador de mails (otro ticket); hoy no hace nada.
    Los tests pasan `False` para que nunca se programe ni se mande un mail.
    """
    config = config if config is not None else cargar_config()
    configurar_registro()

    app = FastAPI(debug=False, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config = config

    # Error no previsto -> 500 "Error interno", sin traza ni detalles y con anti-framing (R-11).
    app.add_exception_handler(Exception, error_interno)

    # add_middleware apila hacia afuera: el último agregado es el más externo.
    # Orden efectivo: FiltroLoopback -> HostPermitido (TrustedHost) -> VerificarOrigen
    # -> CabecerasSeguridad.
    app.add_middleware(CabecerasSeguridad)
    app.add_middleware(VerificarOrigen)
    app.add_middleware(HostPermitido, allowed_hosts=HOSTS_PERMITIDOS)
    app.add_middleware(FiltroLoopback)

    return app


app = crear_app()
