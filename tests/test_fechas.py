"""Tests de `app.fechas`: "hoy" y "ahora" siempre en hora de Argentina."""

from datetime import UTC, date, datetime

from app import fechas


class RelojFijo(datetime):
    """`datetime` con el reloj detenido en 2026-10-21 01:30 UTC (22:30 del 20/10 en Argentina)."""

    INSTANTE = datetime(2026, 10, 21, 1, 30, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            raise AssertionError("app.fechas no debe pedir la hora sin zona")
        return cls.INSTANTE.astimezone(tz)


def test_hoy_usa_hora_argentina(monkeypatch):
    monkeypatch.setattr(fechas, "datetime", RelojFijo)

    assert fechas.hoy() == date(2026, 10, 20)


def test_ahora_tiene_zona_argentina():
    instante = fechas.ahora()

    assert instante.tzinfo is not None
    assert getattr(instante.tzinfo, "key", None) == "America/Argentina/Buenos_Aires"
    assert instante.utcoffset() is not None
