"""Servicio de alta de movimientos (FR-01, FR-02, FR-03, FR-04, FR-07).

El formulario manda todo como texto (`DatosAlta`). `validar_alta` lo convierte en un movimiento
válido o junta TODOS los errores por campo en `ErroresValidacion`; `registrar_alta` aplica el signo
según el tipo y lo guarda. La base vuelve a controlar tipo, signo y clasificación con sus `CHECK`
(segunda defensa), pero en uso normal nunca llega un dato que los viole.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.orm import Session

from app import fechas
from app.dominio import MONTO_MAXIMO, TIPOS, clasificaciones_de, monto_con_signo
from app.modelos import Movimiento

ERROR_OBLIGATORIO = "Este campo es obligatorio"
ERROR_TIPO = "Tipo inválido"
ERROR_MONTO_FORMATO = "El monto debe escribirse solo con dígitos, sin signo ni separadores"
ERROR_MONTO_GRANDE = "El monto es demasiado grande"
ERROR_CLASIFICACION = "La clasificación no corresponde al tipo de movimiento"
ERROR_FECHA = "Fecha inválida: usar dd/mm/aaaa"

# `[0-9]` y no `\d`: `\d` acepta dígitos Unicode (`１２`), y `int()` también los convertiría.
_PATRON_MONTO = re.compile(r"[0-9]+")
_PATRON_FECHA = re.compile(r"[0-9]{2}/[0-9]{2}/[0-9]{4}")
_FORMATO_FECHA = "%d/%m/%Y"
# Cantidad de dígitos de MONTO_MAXIMO: con más dígitos significativos el monto no entra, y se
# rechaza sin convertirlo (`int()` rechaza por defecto textos de más de 4300 dígitos).
_DIGITOS_MONTO_MAXIMO = len(str(MONTO_MAXIMO))


@dataclass(frozen=True)
class DatosAlta:
    """Lo que llega del formulario de alta, tal cual: todo texto."""

    descripcion: str
    tipo: str
    monto: str
    clasificacion: str
    fecha: str


@dataclass(frozen=True)
class MovimientoValido:
    """Un alta ya validada y convertida. `monto` es el que escribió el operador, sin signo."""

    descripcion: str
    tipo: str
    monto: int
    clasificacion: str
    fecha: date


class ErroresValidacion(Exception):
    """El alta tiene errores: `errores` mapea cada campo con problema a su mensaje."""

    def __init__(self, errores: dict[str, str]) -> None:
        super().__init__(errores)
        self.errores = errores


def _falta(valor: str) -> bool:
    return not valor.strip()


def _convertir_monto(valor: str) -> int | str:
    """El monto como entero, o el mensaje de error."""
    if not _PATRON_MONTO.fullmatch(valor):
        return ERROR_MONTO_FORMATO
    if len(valor.lstrip("0")) > _DIGITOS_MONTO_MAXIMO:
        return ERROR_MONTO_GRANDE
    monto = int(valor)
    if monto > MONTO_MAXIMO:
        return ERROR_MONTO_GRANDE
    return monto


def _convertir_fecha(valor: str) -> date | str:
    """La fecha dd/mm/aaaa como `date`, o el mensaje de error."""
    if not _PATRON_FECHA.fullmatch(valor):
        return ERROR_FECHA
    try:
        return datetime.strptime(valor, _FORMATO_FECHA).date()
    except ValueError:  # p. ej. 30/02/2026: formato correcto, día inexistente
        return ERROR_FECHA


def validar_alta(datos: DatosAlta) -> MovimientoValido:
    """Valida y convierte un alta. Revisa todos los campos antes de decidir: si alguno tiene error,
    lanza `ErroresValidacion` con uno por campo; si no, devuelve el movimiento convertido."""
    errores: dict[str, str] = {}

    if _falta(datos.descripcion):
        errores["descripcion"] = ERROR_OBLIGATORIO

    tipo_valido = False
    if _falta(datos.tipo):
        errores["tipo"] = ERROR_OBLIGATORIO
    elif datos.tipo not in TIPOS:
        errores["tipo"] = ERROR_TIPO
    else:
        tipo_valido = True

    monto: int | None = None
    if _falta(datos.monto):
        errores["monto"] = ERROR_OBLIGATORIO
    else:
        convertido = _convertir_monto(datos.monto)
        if isinstance(convertido, str):
            errores["monto"] = convertido
        else:
            monto = convertido

    if _falta(datos.clasificacion):
        errores["clasificacion"] = ERROR_OBLIGATORIO
    elif tipo_valido and datos.clasificacion not in clasificaciones_de(datos.tipo):
        errores["clasificacion"] = ERROR_CLASIFICACION

    fecha: date | None = None
    if _falta(datos.fecha):
        errores["fecha"] = ERROR_OBLIGATORIO
    else:
        convertida = _convertir_fecha(datos.fecha)
        if isinstance(convertida, str):
            errores["fecha"] = convertida
        else:
            fecha = convertida

    # Sin errores, monto y fecha siempre quedaron convertidos; la comprobación de `None` es solo
    # para que el tipo lo diga.
    if errores or monto is None or fecha is None:
        raise ErroresValidacion(errores)

    return MovimientoValido(
        descripcion=datos.descripcion,  # tal como se escribió (el recorte es RF-73/74)
        tipo=datos.tipo,
        monto=monto,
        clasificacion=datos.clasificacion,
        fecha=fecha,
    )


def registrar_alta(sesion: Session, datos: DatosAlta) -> Movimiento:
    """Valida el alta y la guarda con el signo de su tipo (`app.dominio.monto_con_signo`).

    Lanza `ErroresValidacion` sin tocar la base si el alta no es válida. `creado_en` es la hora de
    Argentina sin zona, como la columna (SQLite no guarda la zona).
    """
    valido = validar_alta(datos)
    movimiento = Movimiento(
        descripcion=valido.descripcion,
        tipo=valido.tipo,
        monto=monto_con_signo(valido.tipo, valido.monto),
        clasificacion=valido.clasificacion,
        fecha=valido.fecha,
        creado_en=fechas.ahora().replace(tzinfo=None),
    )
    sesion.add(movimiento)
    sesion.commit()
    return movimiento
