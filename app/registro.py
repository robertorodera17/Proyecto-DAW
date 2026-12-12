"""Registro de la app en la consola de uvicorn, con hora de Argentina."""

import logging
import time
from datetime import datetime

from app.fechas import ZONA, ahora

FORMATO = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
FORMATO_FECHA = "%Y-%m-%d %H:%M:%S"
NOMBRE_HANDLER = "app.consola"


def _hora_argentina(segundos: float | None) -> time.struct_time:
    """`Formatter.converter`: la hora del registro expresada en Argentina, con zona."""
    if segundos is None:
        return ahora().timetuple()
    return datetime.fromtimestamp(segundos, ZONA).timetuple()


class _FormatoArgentina(logging.Formatter):
    converter = staticmethod(_hora_argentina)


def configurar_registro() -> logging.Logger:
    """Configura el logger `app` hacia la consola. Idempotente: no duplica el handler."""
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    if not any(h.get_name() == NOMBRE_HANDLER for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(_FormatoArgentina(FORMATO, FORMATO_FECHA))
        handler.set_name(NOMBRE_HANDLER)  # por el nombre se sabe que ya está y no se duplica
        logger.addHandler(handler)
    return logger
