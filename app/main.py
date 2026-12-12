"""Punto de entrada de la app: `uvicorn app.main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import Config, cargar_config
from app.db import crear_engine, crear_fabrica_sesiones, verificar_conexion, verificar_migracion
from app.registro import configurar_registro
from app.rutas_movimientos import URL_FORMULARIO
from app.rutas_movimientos import router as rutas_movimientos
from app.seguridad import (
    HOSTS_PERMITIDOS,
    CabecerasSeguridad,
    FiltroLoopback,
    HostPermitido,
    VerificarOrigen,
    datos_invalidos,
    error_interno,
)

# Rutas que no exigirán sesión. Reservada para el login (RF-21): hoy no hay sesión ni rutas
# públicas. Estar acá NUNCA exime del filtro de loopback ni de las demás capas de `app.seguridad`.
RUTAS_PUBLICAS: frozenset[str] = frozenset()

CARPETA_APP = Path(__file__).resolve().parent
CARPETA_PLANTILLAS = CARPETA_APP / "templates"
CARPETA_ESTATICOS = CARPETA_APP / "static"


@asynccontextmanager
async def _ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
    """Arranque y apagado de la app (no de su creación: importar `app.main` no toca el esquema).

    Arranque: si la base no está en `head`, `BaseSinMigrar` corta el arranque de uvicorn con
    "La base no está migrada: correr alembic upgrade head", en vez de un 500 en el primer pedido
    (o, si la base está en una revisión que este código no conoce, con `BaseEnRevisionDesconocida`).
    Apagado (y también un arranque fallido): cierra las conexiones del engine.
    """
    engine = app.state.engine
    try:
        verificar_migracion(engine)
        yield
    finally:
        engine.dispose()


def crear_app(config: Config | None = None, iniciar_programador: bool = True) -> FastAPI:
    """Fábrica de la app.

    `config`: si no se pasa, se carga de `.env` / entorno (`ConfigError` si falta `SECRET_KEY`).
    `iniciar_programador`: reservado para el programador de mails (otro ticket); hoy no hace nada.
    Los tests pasan `False` para que nunca se programe ni se mande un mail.
    Si la base no se puede abrir, lanza el `OperationalError` de SQLAlchemy con la base nombrada.
    Que la base esté migrada se comprueba al ARRANCAR (`_ciclo_de_vida`), no acá: `app.main` crea
    la app al importarse, y los tests lo importan con una base de prueba que no está migrada.
    """
    config = config if config is not None else cargar_config()
    configurar_registro()

    # Una base inaccesible (carpeta inexistente, sin permisos) corta el arranque acá, con la base
    # nombrada en el mensaje, en vez de aparecer como un 500 en el primer pedido.
    engine = crear_engine(config.database_url)
    verificar_conexion(engine)

    app = FastAPI(
        debug=False, docs_url=None, redoc_url=None, openapi_url=None, lifespan=_ciclo_de_vida
    )
    app.state.config = config
    # Las rutas piden la sesión con `Depends(app.db.obtener_sesion)`, que lee de acá.
    app.state.engine = engine
    app.state.fabrica_sesiones = crear_fabrica_sesiones(engine)

    # Plantillas con autoescape (el valor por defecto de Starlette): nunca `|safe` sobre datos del
    # usuario (R-06). Las rutas las toman de acá.
    app.state.plantillas = Jinja2Templates(directory=CARPETA_PLANTILLAS)
    app.include_router(rutas_movimientos)
    # `/static` también pasa por todos los middlewares: desde otra máquina, 403 (FR-05).
    app.mount("/static", StaticFiles(directory=CARPETA_ESTATICOS), name="static")

    @app.get("/", include_in_schema=False)
    def raiz() -> RedirectResponse:
        """La raíz lleva al formulario de alta (la única pantalla por ahora)."""
        return RedirectResponse(URL_FORMULARIO, status_code=303)

    # Error no previsto -> 500 "Error interno", sin traza ni detalles y con anti-framing (R-11).
    app.add_exception_handler(Exception, error_interno)
    # Validación propia de FastAPI (p. ej. un campo que llega como archivo) -> 422 "Datos
    # inválidos", en vez de su JSON con los detalles del pedido (R-11).
    app.add_exception_handler(RequestValidationError, datos_invalidos)

    # add_middleware apila hacia afuera: el último agregado es el más externo.
    # Orden efectivo: FiltroLoopback -> HostPermitido (TrustedHost) -> VerificarOrigen
    # -> CabecerasSeguridad.
    app.add_middleware(CabecerasSeguridad)
    app.add_middleware(VerificarOrigen)
    app.add_middleware(HostPermitido, allowed_hosts=HOSTS_PERMITIDOS)
    app.add_middleware(FiltroLoopback)

    return app


app = crear_app()
