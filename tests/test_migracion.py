"""Tests del Block 2: tabla `movimientos`, su migración y la conexión a la base.

La base de cada test la crea `config_prueba` (conftest) con `alembic upgrade head`: las restricciones
que se prueban acá son las de la migración, no las de `create_all`.
"""

import ast
import re
import sys
from datetime import date, datetime
from typing import Annotated

import pytest
from alembic import command as alembic_command
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import event, func, inspect, select, text
from sqlalchemy.dialects import sqlite
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateIndex, CreateTable

from app.config import BASE_DIR, Config
from app.db import (
    BaseSinMigrar,
    _url_segura,
    crear_engine,
    crear_fabrica_sesiones,
    obtener_sesion,
    verificar_conexion,
    verificar_migracion,
)
from app.modelos import Movimiento
from tests.ayudas import BASE_URL, CLIENTE_LOCAL, config_alembic

COLUMNAS = {
    "id",
    "descripcion",
    "tipo",
    "monto",
    "clasificacion",
    "fecha",
    "eliminado",
    "creado_en",
}
RESTRICCIONES = {"ck_movimientos_tipo", "ck_movimientos_signo", "ck_movimientos_clasificacion"}


@pytest.fixture
def engine(config_prueba):
    engine = crear_engine(config_prueba.database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def fabrica(engine):
    return crear_fabrica_sesiones(engine)


def _movimiento(**campos) -> Movimiento:
    """Un movimiento válido (el caso AC-68: egreso de sueldo), con los campos que se pisen."""
    datos = {
        "descripcion": "Sueldo marzo",
        "tipo": "Egreso",
        "monto": -1000,
        "clasificacion": "SUELDOS",
        "fecha": date(2026, 10, 20),
        "creado_en": datetime(2026, 10, 20, 10, 30),
    }
    datos.update(campos)
    return Movimiento(**datos)


def _cantidad_filas(fabrica) -> int:
    with fabrica() as sesion:
        return sesion.scalar(select(func.count()).select_from(Movimiento))


def _insertar_rechazado(fabrica, movimiento: Movimiento) -> IntegrityError:
    """Intenta guardar `movimiento`; devuelve el `IntegrityError` y verifica que no quedó nada."""
    with fabrica() as sesion:
        sesion.add(movimiento)
        with pytest.raises(IntegrityError) as error:
            sesion.commit()
        sesion.rollback()
    assert _cantidad_filas(fabrica) == 0
    return error.value


def test_migracion_crea_tabla_movimientos(engine):
    inspector = inspect(engine)

    assert "movimientos" in inspector.get_table_names()
    columnas = {c["name"]: c for c in inspector.get_columns("movimientos")}
    assert set(columnas) == COLUMNAS
    assert all(not c["nullable"] for c in columnas.values())
    assert inspector.get_pk_constraint("movimientos")["constrained_columns"] == ["id"]

    nombres_check = {c["name"] for c in inspector.get_check_constraints("movimientos")}
    assert RESTRICCIONES <= nombres_check

    indices = {i["name"]: i["column_names"] for i in inspector.get_indexes("movimientos")}
    assert indices.get("ix_movimientos_fecha") == ["fecha", "id"]


@pytest.mark.parametrize("tipo", ["Otro", "ingreso", ""])
def test_check_tipo_invalido_rechazado(fabrica, tipo):
    error = _insertar_rechazado(fabrica, _movimiento(tipo=tipo))
    assert "ck_movimientos_tipo" in str(error)


@pytest.mark.parametrize(
    ("tipo", "monto", "clasificacion"),
    [("Egreso", 500, "SUELDOS"), ("Ingreso", -500, "ALQUILERES")],
)
def test_check_signo_invalido_rechazado(fabrica, tipo, monto, clasificacion):
    error = _insertar_rechazado(
        fabrica, _movimiento(tipo=tipo, monto=monto, clasificacion=clasificacion)
    )
    assert "ck_movimientos_signo" in str(error)


@pytest.mark.parametrize(
    ("tipo", "monto", "clasificacion"),
    [("Egreso", -500, "ALQUILERES"), ("Ingreso", 500, "SUELDOS"), ("Egreso", -500, "OTRA")],
)
def test_check_clasificacion_invalida_rechazada(fabrica, tipo, monto, clasificacion):
    """AC-04: la base rechaza una clasificación que no corresponde al tipo."""
    error = _insertar_rechazado(
        fabrica, _movimiento(tipo=tipo, monto=monto, clasificacion=clasificacion)
    )
    assert "ck_movimientos_clasificacion" in str(error)


@pytest.mark.parametrize(
    ("tipo", "clasificacion"), [("Egreso", "SUELDOS"), ("Ingreso", "ALQUILERES")]
)
def test_monto_cero_aceptado(fabrica, tipo, clasificacion):
    """`<= 0` / `>= 0` en `ck_movimientos_signo`: un monto 0 se guarda (RF-07 fuera de alcance)."""
    with fabrica() as sesion:
        sesion.add(_movimiento(tipo=tipo, monto=0, clasificacion=clasificacion))
        sesion.commit()

    assert _cantidad_filas(fabrica) == 1


def _normalizar_ddl(sql: str) -> str:
    """El DDL sin diferencias de espacios (tabulados, saltos de línea, junto a paréntesis)."""
    sql = re.sub(r"\s+", " ", sql).strip()
    return re.sub(r"\s*([(),])\s*", r"\1", sql)


def test_modelo_coincide_con_migracion(engine):
    """El modelo describe la tabla que crea la migración: mismos tipos, CHECK e índice."""
    dialecto = sqlite.dialect()
    tabla = Movimiento.__table__
    esperado = {
        tabla.name: str(CreateTable(tabla).compile(dialect=dialecto)),
        **{
            indice.name: str(CreateIndex(indice).compile(dialect=dialecto))
            for indice in tabla.indexes
        },
    }

    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "SELECT name, sql FROM sqlite_master"
                " WHERE tbl_name = 'movimientos' AND sql IS NOT NULL"
            )
        ).all()
    real = {nombre: sql for nombre, sql in filas}

    assert set(real) == set(esperado)
    for nombre, sql in esperado.items():
        assert _normalizar_ddl(real[nombre]) == _normalizar_ddl(sql), nombre


def test_downgrade_base_y_vuelta_a_head(tmp_path):
    """`downgrade base` deja solo `alembic_version` (vacía); después se puede volver a `head`."""
    url = f"sqlite:///{tmp_path / 'ida-y-vuelta.db'}"
    configuracion = config_alembic(url)
    alembic_command.upgrade(configuracion, "head")

    alembic_command.downgrade(configuracion, "base")

    engine = crear_engine(url)
    try:
        assert inspect(engine).get_table_names() == ["alembic_version"]
        with engine.connect() as conexion:
            assert conexion.scalar(text("SELECT count(*) FROM alembic_version")) == 0

        alembic_command.upgrade(configuracion, "head")

        assert "movimientos" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_url_base_invalida_error(tmp_path):
    from app.main import crear_app

    ruta = tmp_path / "carpeta-que-no-existe" / "movimientos.db"
    config = Config(secret_key="clave-de-prueba", database_url=f"sqlite:///{ruta}")

    with pytest.raises(OperationalError) as error:
        crear_app(config, iniciar_programador=False)

    assert str(ruta) in str(error.value)  # se sabe qué base no abrió


def test_error_de_conexion_oculta_la_contrasena(tmp_path):
    """El mensaje de una base que no abre nombra la base, pero nunca su contraseña (NFR-01).

    SQLite no admite usuario ni contraseña, y no hay driver de un servidor instalado: el engine es
    uno de SQLite que no puede abrir su archivo, con la URL de un servidor puesta en `engine.url`,
    que es lo único que lee `_url_segura`. La URL se arma por partes, sin credenciales en el código.
    """
    contrasena = "clave-de-prueba"
    engine = crear_engine(f"sqlite:///{tmp_path / 'carpeta-que-no-existe' / 'movimientos.db'}")
    engine.url = URL.create(
        "mysql+pymysql",
        username="usuario",
        password=contrasena,
        host="db.example",
        database="movimientos",
    )

    try:
        assert contrasena not in _url_segura(engine)
        assert "usuario:***@db.example/movimientos" in _url_segura(engine)

        with pytest.raises(OperationalError) as error:
            verificar_conexion(engine)
    finally:
        engine.dispose()

    mensaje = str(error.value)
    assert contrasena not in mensaje
    assert "usuario:***@db.example/movimientos" in mensaje


def _base_vacia(tmp_path) -> str:
    return f"sqlite:///{tmp_path / 'sin-migrar.db'}"


def _base_bajada_a_base(tmp_path) -> str:
    url = f"sqlite:///{tmp_path / 'bajada.db'}"
    configuracion = config_alembic(url)
    alembic_command.upgrade(configuracion, "head")
    alembic_command.downgrade(configuracion, "base")
    return url


@pytest.mark.parametrize("preparar_base", [_base_vacia, _base_bajada_a_base])
def test_app_no_arranca_con_base_sin_migrar(tmp_path, preparar_base):
    """Base sin `alembic upgrade head`: crear la app no falla (importar `app.main` tampoco), pero el
    arranque sí, con un mensaje que dice qué hacer, en vez de un 500 en el primer pedido."""
    from app.main import crear_app

    url = preparar_base(tmp_path)
    aplicacion = crear_app(
        Config(secret_key="clave-de-prueba", database_url=url), iniciar_programador=False
    )

    with pytest.raises(BaseSinMigrar) as error:
        with TestClient(aplicacion, base_url=BASE_URL, client=CLIENTE_LOCAL):
            pass

    mensaje = str(error.value)
    assert "La base no está migrada: correr alembic upgrade head" in mensaje
    assert url.removeprefix("sqlite:///") in mensaje


def test_app_no_arranca_con_base_en_revision_desconocida(config_prueba):
    """Base marcada en una revisión que este código no tiene (p. ej. migrada por una versión más
    nueva): `upgrade head` no la arregla, así que el mensaje no lo recomienda; nombra la revisión y
    dice qué hacer."""
    from app.main import crear_app

    engine = crear_engine(config_prueba.database_url)
    try:
        with engine.begin() as conexion:
            conexion.execute(text("UPDATE alembic_version SET version_num = '9999_futura'"))
    finally:
        engine.dispose()
    aplicacion = crear_app(config_prueba, iniciar_programador=False)

    with pytest.raises(BaseSinMigrar) as error:
        with TestClient(aplicacion, base_url=BASE_URL, client=CLIENTE_LOCAL):
            pass

    mensaje = str(error.value)
    assert "revisión desconocida para este código" in mensaje
    assert "9999_futura" in mensaje
    assert "respaldo" in mensaje
    assert "upgrade head" not in mensaje
    assert config_prueba.database_url.removeprefix("sqlite:///") in mensaje


def test_verificar_migracion_no_cambia_sys_path(engine):
    """Leer las revisiones no agrega carpetas a `sys.path` (ni una vez por arranque)."""
    antes = list(sys.path)

    verificar_migracion(engine)
    verificar_migracion(engine)

    assert sys.path == antes


def test_arranque_fallido_desecha_el_engine(tmp_path):
    """Si el arranque se corta (base sin migrar), la app igual cierra las conexiones del engine."""
    from app.main import crear_app

    aplicacion = crear_app(
        Config(secret_key="clave-de-prueba", database_url=_base_vacia(tmp_path)),
        iniciar_programador=False,
    )
    desechados = []
    event.listen(aplicacion.state.engine, "engine_disposed", desechados.append)

    with pytest.raises(BaseSinMigrar):
        with TestClient(aplicacion, base_url=BASE_URL, client=CLIENTE_LOCAL):
            pass

    assert desechados == [aplicacion.state.engine]


def _modulos_importados(archivo) -> set[str]:
    """Los módulos que importa `archivo` (con `from x import y` también cuenta `x.y`)."""
    modulos = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            modulos.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            base = "." * nodo.level + (nodo.module or "")
            modulos.add(base)
            modulos.update(f"{base}.{alias.name}" for alias in nodo.names)
    return modulos


def test_ningun_test_importa_de_conftest():
    """Lo que se comparte entre archivos de tests está en `tests/ayudas.py`, no en `conftest.py`."""
    importan_conftest = sorted(
        archivo.name
        for archivo in (BASE_DIR / "tests").rglob("*.py")
        if any(modulo.split(".")[-1] == "conftest" for modulo in _modulos_importados(archivo))
    )

    assert importan_conftest == []


def test_apagar_la_app_desecha_el_engine(config_prueba):
    """Al apagarse, la app cierra las conexiones de su engine."""
    from app.main import crear_app

    aplicacion = crear_app(config_prueba, iniciar_programador=False)
    desechados = []
    event.listen(aplicacion.state.engine, "engine_disposed", desechados.append)

    with TestClient(aplicacion, base_url=BASE_URL, client=CLIENTE_LOCAL):
        assert desechados == []

    assert desechados == [aplicacion.state.engine]


def test_movimiento_persiste_tras_reabrir(config_prueba):
    """NFR-02: lo guardado sigue ahí después de cerrar el engine y abrir otro."""
    engine = crear_engine(config_prueba.database_url)
    with crear_fabrica_sesiones(engine)() as sesion:
        movimiento = _movimiento()
        sesion.add(movimiento)
        sesion.commit()
        id_guardado = movimiento.id
    engine.dispose()

    nuevo = crear_engine(config_prueba.database_url)
    try:
        with crear_fabrica_sesiones(nuevo)() as sesion:
            leido = sesion.get(Movimiento, id_guardado)
            assert leido is not None
            assert leido.descripcion == "Sueldo marzo"
            assert leido.tipo == "Egreso"
            assert leido.monto == -1000
            assert leido.clasificacion == "SUELDOS"
            assert leido.fecha == date(2026, 10, 20)
            assert leido.creado_en == datetime(2026, 10, 20, 10, 30)
            assert leido.eliminado is False  # DEFAULT 0 de la base (baja lógica, RF-12)
    finally:
        nuevo.dispose()


def test_crear_app_guarda_engine_y_fabrica_en_state(cliente, config_prueba):
    """`crear_app` deja engine y fábrica en `app.state`; `obtener_sesion` los usa en las rutas."""
    estado = cliente.app.state
    assert estado.engine.url.render_as_string(hide_password=False) == config_prueba.database_url
    assert estado.fabrica_sesiones.kw["bind"] is estado.engine

    def contar(sesion: Annotated[Session, Depends(obtener_sesion)]):
        return {"filas": sesion.scalar(select(func.count()).select_from(Movimiento))}

    cliente.app.add_api_route("/_prueba_sesion", contar, methods=["GET"])
    respuesta = cliente.get("/_prueba_sesion")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"filas": 0}
