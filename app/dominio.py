"""Vocabulario cerrado del dominio: tipos de movimiento, clasificaciones por tipo, tope del monto y
la regla del signo.

Es la fuente de los `CHECK` de tipo y clasificación de `app.modelos`, que tienen que coincidir con
los de la migración 0001 (`tests/test_migracion.py::test_modelo_coincide_con_migracion`): el
servicio de alta valida contra estos valores y la base es la segunda defensa (FR-02, FR-04).

Módulo puro: no importa SQLAlchemy ni nada de la app.
"""

from collections.abc import Mapping
from types import MappingProxyType

INGRESO = "Ingreso"
EGRESO = "Egreso"

CLASIFICACIONES_POR_TIPO: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        INGRESO: ("SERVICIOS-PRESTADOS", "ALQUILERES", "FINANCIEROS"),
        EGRESO: ("SUELDOS", "IMPUESTOS-TASAS", "VIATICOS", "PAGO-PROVEEDORES", "TURISMO"),
    }
)

# Los tipos son las claves de CLASIFICACIONES_POR_TIPO, en el mismo orden: ("Ingreso", "Egreso").
TIPOS: tuple[str, ...] = tuple(CLASIFICACIONES_POR_TIPO)

# El mayor entero que entra en la columna `monto` (BIGINT con signo, 64 bits): un monto mayor
# desbordaría al guardarlo (R-07). Con signo negativo (egreso) también entra.
MONTO_MAXIMO = 9_223_372_036_854_775_807


def clasificaciones_de(tipo: str) -> tuple[str, ...]:
    """Las clasificaciones válidas para `tipo`, en orden; vacía si el tipo no existe."""
    return CLASIFICACIONES_POR_TIPO.get(tipo, ())


def monto_con_signo(tipo: str, monto: int) -> int:
    """El monto como se guarda: negativo en un egreso, positivo en un ingreso.

    `monto` es el que escribió el operador, sin signo. Un tipo que no es de `TIPOS` es un error de
    programación (el servicio valida el tipo antes): lanza `ValueError` en vez de adivinar el signo.
    """
    if tipo == EGRESO:
        return -monto
    if tipo == INGRESO:
        return monto
    raise ValueError(f"Tipo de movimiento desconocido: {tipo!r}")
