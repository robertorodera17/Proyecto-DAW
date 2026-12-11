"""Fecha y hora de la app, siempre en hora de Argentina.

"Hoy" en este proyecto es el día en Buenos Aires, no el del reloj del sistema ni el de UTC: no usar
`date.today()` ni `datetime.now()` sin zona en ningún otro lado (AGENTS.md, "Qué NO hacer").
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")


def ahora() -> datetime:
    """Fecha y hora actuales en Argentina, con zona."""
    return datetime.now(ZONA)


def hoy() -> date:
    """Fecha actual en Argentina."""
    return ahora().date()
