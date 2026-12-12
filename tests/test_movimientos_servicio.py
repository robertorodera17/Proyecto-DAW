"""Tests del Block 3: validación y alta de movimientos (`app.movimientos`).

Cada test usa la base temporal de `config_prueba` (conftest), migrada con `alembic upgrade head`:
el servicio guarda contra las mismas tablas y restricciones que producción.
"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app import fechas
from app.dominio import CLASIFICACIONES_POR_TIPO, EGRESO, INGRESO, TIPOS, monto_con_signo
from app.modelos import Movimiento
from app.movimientos import DatosAlta, ErroresValidacion, registrar_alta
from tests.ayudas import cantidad_filas

OBLIGATORIO = "Este campo es obligatorio"
TIPO_INVALIDO = "Tipo inválido"
MONTO_SOLO_DIGITOS = "El monto debe escribirse solo con dígitos, sin signo ni separadores"
MONTO_DEMASIADO_GRANDE = "El monto es demasiado grande"
CLASIFICACION_DE_OTRO_TIPO = "La clasificación no corresponde al tipo de movimiento"
FECHA_INVALIDA = "Fecha inválida: usar dd/mm/aaaa"

# Caso AC-01 (AC-68 de PRD-002): egreso de sueldo, tal como llega del formulario (todo texto).
ALTA_EGRESO = DatosAlta(
    descripcion="Sueldo marzo",
    tipo="Egreso",
    monto="1000",
    clasificacion="SUELDOS",
    fecha="20/10/2026",
)
# Caso AC-02.
ALTA_INGRESO = DatosAlta(
    descripcion="Alquiler local",
    tipo="Ingreso",
    monto="500",
    clasificacion="ALQUILERES",
    fecha="20/10/2026",
)

# Los 8 pares tipo/clasificación del glosario de AGENTS.md, escritos acá a mano a propósito: no se
# leen de `app.dominio`, para que un cambio en el dominio no pase sin que un test lo note.
PARES_VALIDOS = [
    ("Ingreso", "SERVICIOS-PRESTADOS"),
    ("Ingreso", "ALQUILERES"),
    ("Ingreso", "FINANCIEROS"),
    ("Egreso", "SUELDOS"),
    ("Egreso", "IMPUESTOS-TASAS"),
    ("Egreso", "VIATICOS"),
    ("Egreso", "PAGO-PROVEEDORES"),
    ("Egreso", "TURISMO"),
]
MAXIMO_BIGINT = 9_223_372_036_854_775_807


class RelojFijo(datetime):
    """`datetime` con el reloj detenido en 2026-10-21 01:30 UTC (22:30 del 20/10 en Argentina)."""

    INSTANTE = datetime(2026, 10, 21, 1, 30, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            raise AssertionError("no se debe pedir la hora sin zona")
        return cls.INSTANTE.astimezone(tz)


def _filas(fabrica) -> list[Movimiento]:
    """Los movimientos guardados, leídos con una sesión nueva (lo que quedó en la base)."""
    with fabrica() as sesion:
        return list(sesion.scalars(select(Movimiento).order_by(Movimiento.id)))


def _alta_rechazada(fabrica, datos: DatosAlta) -> dict[str, str]:
    """Intenta el alta; devuelve los errores por campo y verifica que no quedó ninguna fila."""
    with fabrica() as sesion:
        with pytest.raises(ErroresValidacion) as error:
            registrar_alta(sesion, datos)
    assert cantidad_filas(fabrica) == 0
    return error.value.errores


def test_alta_egreso_guarda_monto_negativo(fabrica, monkeypatch):
    """AC-01: el egreso se escribe sin signo y se guarda con monto negativo."""
    monkeypatch.setattr(fechas, "datetime", RelojFijo)

    with fabrica() as sesion:
        devuelto = registrar_alta(sesion, ALTA_EGRESO)
        id_devuelto = devuelto.id

    filas = _filas(fabrica)
    assert len(filas) == 1
    fila = filas[0]
    assert fila.id == id_devuelto
    assert fila.descripcion == "Sueldo marzo"
    assert fila.tipo == "Egreso"
    assert fila.monto == -1000
    assert fila.clasificacion == "SUELDOS"
    assert fila.fecha == date(2026, 10, 20)
    assert fila.eliminado is False
    # `creado_en`: hora de Argentina de `app.fechas.ahora()`, guardada sin zona.
    assert fila.creado_en == datetime(2026, 10, 20, 22, 30)


def test_alta_ingreso_guarda_monto_positivo(fabrica):
    """AC-02: el ingreso se guarda con monto positivo."""
    with fabrica() as sesion:
        registrar_alta(sesion, ALTA_INGRESO)

    filas = _filas(fabrica)
    assert len(filas) == 1
    fila = filas[0]
    assert fila.descripcion == "Alquiler local"
    assert fila.tipo == "Ingreso"
    assert fila.monto == 500
    assert fila.clasificacion == "ALQUILERES"
    assert fila.fecha == date(2026, 10, 20)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("descripcion", ""),
        ("descripcion", "   "),
        ("tipo", ""),
        ("monto", ""),
        ("clasificacion", ""),
        ("fecha", ""),
        ("tipo", "   "),
        ("monto", "   "),
        ("clasificacion", "   "),
        ("fecha", "   "),
    ],
)
def test_campo_faltante_rechazado(fabrica, campo, valor):
    """AC-07: un campo vacío o de solo espacios se rechaza en ese campo como obligatorio (no como
    tipo, monto, clasificación o fecha inválidos)."""
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, **{campo: valor}))

    assert errores == {campo: OBLIGATORIO}


def test_tipo_invalido_rechazado(fabrica):
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, tipo="Otro"))

    assert errores == {"tipo": TIPO_INVALIDO}


@pytest.mark.parametrize("tipo", ["Ingreso ", " Egreso", "ingreso", "EGRESO"])
def test_tipo_no_se_recorta_ni_ignora_mayusculas(fabrica, tipo):
    """Decisión 16 y spec ("exactamente uno de `TIPOS`"): un tipo no vacío no se recorta ni se
    compara sin distinguir mayúsculas; si no es exactamente Ingreso o Egreso, es "Tipo inválido"."""
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, tipo=tipo))

    assert errores == {"tipo": TIPO_INVALIDO}


@pytest.mark.parametrize(
    "monto",
    [
        "abc",
        "+5",
        "-5",
        "1.5",
        "1_000",
        "1.200",
        "１２",
        "²",
        "5\n",  # decisión 18: `fullmatch`, no `match` (con `$`, el salto final pasaría)
    ],
)
def test_monto_invalido_rechazado(fabrica, monto):
    """AC-07: el monto se escribe solo con dígitos ASCII, sin signo ni separadores."""
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, monto=monto))

    assert errores == {"monto": MONTO_SOLO_DIGITOS}


@pytest.mark.parametrize(
    "monto",
    [
        "9223372036854775808",  # MONTO_MAXIMO + 1: no entra en BIGINT (R-07)
        "9" * 5000,  # más dígitos de los que `int()` convierte por defecto en Python 3.12
    ],
    ids=["maximo-mas-uno", "5000-digitos"],
)
def test_monto_desborde_rechazado(fabrica, monto):
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, monto=monto))

    assert errores == {"monto": MONTO_DEMASIADO_GRANDE}


def test_clasificacion_de_otro_tipo_rechazada(fabrica):
    """AC-04: un egreso con clasificación de ingreso se rechaza en `clasificacion`."""
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, clasificacion="ALQUILERES"))

    assert errores == {"clasificacion": CLASIFICACION_DE_OTRO_TIPO}


@pytest.mark.parametrize(
    "fecha",
    [
        "30/02/2026",
        "2026-10-20",
        "1/2/2026",  # día y mes sin el cero: `strptime` sola lo aceptaría
        "01/02/26",  # año de dos cifras
        "０１/０２/２０２６",  # dígitos Unicode (ancho completo)
        "01/02/２０２６",  # solo el año en ancho completo: lo frena `[0-9]`, no `strptime`
    ],
)
def test_fecha_invalida_rechazada(fabrica, fecha):
    """AC-07: una fecha que no existe o que no está escrita exactamente dd/mm/aaaa se rechaza."""
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, fecha=fecha))

    assert errores == {"fecha": FECHA_INVALIDA}


def test_errores_se_juntan_por_campo(fabrica):
    """La validación no corta en el primer error: informa todos, cada uno en su campo."""
    errores = _alta_rechazada(fabrica, replace(ALTA_EGRESO, monto="abc", fecha="30/02/2026"))

    assert errores == {"monto": MONTO_SOLO_DIGITOS, "fecha": FECHA_INVALIDA}


def test_vocabulario_del_dominio_segun_glosario():
    """Tipos y clasificaciones exactamente como el glosario de AGENTS.md, en ese orden.

    Junto con `test_modelo_coincide_con_migracion` cierra la cadena glosario → dominio → CHECK del
    modelo → migración: los CHECK de tipo y clasificación del modelo salen de `app.dominio`.
    """
    assert (INGRESO, EGRESO) == ("Ingreso", "Egreso")
    assert TIPOS == ("Ingreso", "Egreso")
    assert dict(CLASIFICACIONES_POR_TIPO) == {
        "Ingreso": ("SERVICIOS-PRESTADOS", "ALQUILERES", "FINANCIEROS"),
        "Egreso": ("SUELDOS", "IMPUESTOS-TASAS", "VIATICOS", "PAGO-PROVEEDORES", "TURISMO"),
    }
    assert tuple(CLASIFICACIONES_POR_TIPO) == TIPOS


@pytest.mark.parametrize(("tipo", "clasificacion"), PARES_VALIDOS)
def test_alta_valida_para_cada_clasificacion(fabrica, tipo, clasificacion):
    """Cada par válido del glosario pasa el servicio y la base, con el signo de su tipo."""
    with fabrica() as sesion:
        registrar_alta(sesion, replace(ALTA_EGRESO, tipo=tipo, clasificacion=clasificacion))

    filas = _filas(fabrica)
    esperado = -1000 if tipo == "Egreso" else 1000
    assert [(f.tipo, f.clasificacion, f.monto) for f in filas] == [(tipo, clasificacion, esperado)]


@pytest.mark.parametrize(
    ("tipo", "monto", "esperado"),
    [("Egreso", 1000, -1000), ("Ingreso", 500, 500), ("Egreso", 0, 0), ("Ingreso", 0, 0)],
)
def test_monto_con_signo(tipo, monto, esperado):
    """La regla del signo es del dominio: egreso negativo, ingreso positivo."""
    assert monto_con_signo(tipo, monto) == esperado


def test_monto_con_signo_tipo_desconocido():
    with pytest.raises(ValueError):
        monto_con_signo("Otro", 5)


@pytest.mark.parametrize(
    ("tipo", "clasificacion", "monto", "esperado"),
    [
        ("Egreso", "SUELDOS", "0", 0),
        ("Ingreso", "ALQUILERES", "0", 0),
        ("Egreso", "SUELDOS", "9223372036854775807", -MAXIMO_BIGINT),
        ("Ingreso", "ALQUILERES", "9223372036854775807", MAXIMO_BIGINT),
        ("Ingreso", "ALQUILERES", "0000000000000000000001", 1),
    ],
    ids=["cero-egreso", "cero-ingreso", "maximo-egreso", "maximo-ingreso", "ceros-a-la-izquierda"],
)
def test_monto_en_el_limite_aceptado(fabrica, tipo, clasificacion, monto, esperado):
    """El 0, el mayor monto que entra en BIGINT y los ceros a la izquierda se aceptan (R-07)."""
    datos = replace(ALTA_EGRESO, tipo=tipo, clasificacion=clasificacion, monto=monto)

    with fabrica() as sesion:
        registrar_alta(sesion, datos)

    assert [fila.monto for fila in _filas(fabrica)] == [esperado]


def test_ingreso_con_clasificacion_de_egreso_rechazado(fabrica):
    """AC-04 en el otro sentido: un ingreso con clasificación de egreso se rechaza."""
    errores = _alta_rechazada(fabrica, replace(ALTA_INGRESO, clasificacion="SUELDOS"))

    assert errores == {"clasificacion": CLASIFICACION_DE_OTRO_TIPO}


def test_descripcion_se_guarda_sin_recortar(fabrica):
    """La descripción se guarda tal como se escribió (el recorte es RF-73/74, fuera de alcance)."""
    with fabrica() as sesion:
        registrar_alta(sesion, replace(ALTA_EGRESO, descripcion="  Sueldo  marzo  "))

    assert [fila.descripcion for fila in _filas(fabrica)] == ["  Sueldo  marzo  "]


@pytest.mark.parametrize(
    ("datos", "esperado"),
    [
        (
            DatosAlta(
                descripcion="   ",
                tipo="Otro",
                monto="-5",
                clasificacion="",
                fecha="31/04/2026",
            ),
            {
                "descripcion": OBLIGATORIO,
                "tipo": TIPO_INVALIDO,
                "monto": MONTO_SOLO_DIGITOS,
                "clasificacion": OBLIGATORIO,
                "fecha": FECHA_INVALIDA,
            },
        ),
        (
            DatosAlta(
                descripcion="",
                tipo="Ingreso",
                monto="9" * 20,
                clasificacion="SUELDOS",
                fecha="2026-10-20",
            ),
            {
                "descripcion": OBLIGATORIO,
                "monto": MONTO_DEMASIADO_GRANDE,
                "clasificacion": CLASIFICACION_DE_OTRO_TIPO,
                "fecha": FECHA_INVALIDA,
            },
        ),
    ],
    ids=["los-cinco-campos", "clasificacion-de-otro-tipo"],
)
def test_todos_los_campos_invalidos_a_la_vez(fabrica, datos, esperado):
    """Con todos los campos mal, informa un error por campo y no guarda nada.

    Con el tipo inválido la pertenencia de la clasificación no se evalúa (no hay contra qué), así
    que el segundo caso deja el tipo válido para que el error de pertenencia también se junte.
    """
    errores = _alta_rechazada(fabrica, datos)

    assert errores == esperado
