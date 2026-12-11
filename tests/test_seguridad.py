"""Tests del Block 1: filtro solo-loopback, Host, Origin, anti-framing y configuración.

Las rutas `/_prueba*` existen solo en este módulo: se agregan a la app del fixture `cliente` para
ejercitar la capa de seguridad sin depender de rutas reales (que llegan en el Block 4).
"""

import logging
import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.config import BASE_DIR, ConfigError, cargar_config
from app.registro import configurar_registro

MENSAJE_LOOPBACK = "Acceso permitido solo desde esta máquina"
MENSAJE_ORIGEN = "Origen no permitido"
DETALLE_DEL_ERROR = "detalle-interno-que-no-debe-salir"


@pytest.fixture
def ejecuciones() -> list[str]:
    """Registra qué rutas de prueba llegaron a ejecutarse."""
    return []


@pytest.fixture
def cliente_prueba(cliente, ejecuciones) -> TestClient:
    """El cliente loopback de conftest, con rutas de prueba agregadas solo para este módulo."""

    def leer():
        ejecuciones.append("GET")
        return {"ok": True}

    def escribir():
        ejecuciones.append("POST")
        return {"ok": True}

    def fallar():
        ejecuciones.append("ERROR")
        raise RuntimeError(DETALLE_DEL_ERROR)

    async def socket(websocket: WebSocket):
        ejecuciones.append("WS")
        await websocket.accept()
        await websocket.close()

    cliente.app.add_api_route("/_prueba", leer, methods=["GET"])
    cliente.app.add_api_route("/_prueba", escribir, methods=["POST"])
    cliente.app.add_api_route("/_prueba_error", fallar, methods=["GET"])
    cliente.app.add_api_websocket_route("/_prueba_ws", socket)
    return cliente


@pytest.fixture
def cliente_desde(cliente_prueba, url_base):
    """Fábrica: otro cliente sobre la misma app, con la IP de conexión `host`."""

    def crear(host: str, **opciones) -> TestClient:
        return TestClient(cliente_prueba.app, base_url=url_base, client=(host, 50000), **opciones)

    return crear


def sin_cliente(app):
    """Envoltorio ASGI solo de test: deja `scope["client"]` en None.

    El TestClient de Starlette siempre pone una tupla en `scope["client"]`; los servidores ASGI
    pueden mandar None (por ejemplo, sobre un socket Unix), y ese caso tiene que rechazarse.
    """

    async def envoltorio(scope, receive, send):
        await app(dict(scope, client=None), receive, send)

    return envoltorio


def assert_cabeceras_seguridad(respuesta, caso: str = "") -> None:
    assert respuesta.headers.get("X-Frame-Options") == "DENY", caso
    assert "frame-ancestors 'none'" in respuesta.headers.get("Content-Security-Policy", ""), caso
    assert respuesta.headers.get("X-Content-Type-Options") == "nosniff", caso


def test_pedido_loopback_aceptado(cliente_prueba, ejecuciones):
    respuesta = cliente_prueba.get("/_prueba")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"ok": True}
    assert ejecuciones == ["GET"]


@pytest.mark.parametrize("ip_remota", ["192.168.1.20", "172.21.160.1"])
def test_pedido_desde_ip_remota_rechazado_403(
    cliente_desde, url_base, ejecuciones, ip_remota, caplog
):
    remoto = cliente_desde(ip_remota)

    with caplog.at_level(logging.INFO, logger="app"):
        respuesta_get = remoto.get("/_prueba")
        respuesta_post = remoto.post("/_prueba", headers={"Origin": url_base})

    for respuesta in (respuesta_get, respuesta_post):
        assert respuesta.status_code == 403
        assert respuesta.text == MENSAJE_LOOPBACK
    assert ejecuciones == []
    registros = [r.getMessage() for r in caplog.records if r.name.startswith("app")]
    assert any(ip_remota in m and "GET" in m and "/_prueba" in m for m in registros)
    assert any(ip_remota in m and "POST" in m and "/_prueba" in m for m in registros)


def test_cliente_none_rechazado_403(cliente_prueba, url_base, ejecuciones):
    anonimo = TestClient(sin_cliente(cliente_prueba.app), base_url=url_base)

    respuesta = anonimo.get("/_prueba")

    assert respuesta.status_code == 403
    assert respuesta.text == MENSAJE_LOOPBACK
    assert ejecuciones == []


def test_cliente_no_parseable_rechazado_403(cliente_desde, ejecuciones):
    # El TestClient de Starlette usa por defecto el host "testclient", que no es una IP.
    respuesta = cliente_desde("testclient").get("/_prueba")

    assert respuesta.status_code == 403
    assert respuesta.text == MENSAJE_LOOPBACK
    assert ejecuciones == []


def test_ipv4_mapeada_loopback_aceptada(cliente_desde, ejecuciones):
    respuesta = cliente_desde("::ffff:127.0.0.1").get("/_prueba")

    assert respuesta.status_code == 200
    assert ejecuciones == ["GET"]


def test_websocket_desde_ip_remota_cerrado_1008(cliente_desde, ejecuciones):
    remoto = cliente_desde("192.168.1.20")

    with pytest.raises(WebSocketDisconnect) as cierre:
        with remoto.websocket_connect("/_prueba_ws"):
            pass

    assert cierre.value.code == 1008
    assert ejecuciones == []


@pytest.mark.parametrize(
    "host",
    ["localhost", "localhost:8000", "127.0.0.1", "127.0.0.1:8000", "[::1]", "[::1]:8000"],
)
def test_host_permitido_aceptado(cliente_prueba, ejecuciones, host):
    respuesta = cliente_prueba.get("/_prueba", headers={"Host": host})

    assert respuesta.status_code == 200
    assert ejecuciones == ["GET"]


@pytest.mark.parametrize(
    "host",
    ["evil.example", "evil.example:8000", "[::1]evil.example", "[::1", "[::2]:8000", ""],
)
def test_host_ajeno_rechazado_400(cliente_prueba, ejecuciones, host):
    respuesta = cliente_prueba.get("/_prueba", headers={"Host": host})

    assert respuesta.status_code == 400
    assert respuesta.text == "Invalid host header"
    assert ejecuciones == []


def test_post_sin_origin_rechazado_403(cliente_prueba, ejecuciones, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        respuesta = cliente_prueba.post("/_prueba")

    assert respuesta.status_code == 403
    assert respuesta.text == MENSAJE_ORIGEN
    assert ejecuciones == []
    assert any(
        "POST" in r.getMessage() and "/_prueba" in r.getMessage()
        for r in caplog.records
        if r.name.startswith("app")
    )


def test_post_origin_ajeno_rechazado_403(cliente_prueba, ejecuciones):
    respuesta = cliente_prueba.post("/_prueba", headers={"Origin": "http://evil.example"})

    assert respuesta.status_code == 403
    assert respuesta.text == MENSAJE_ORIGEN
    assert ejecuciones == []


def test_post_mismo_origen_aceptado(cliente_prueba, ejecuciones):
    respuesta = cliente_prueba.post("/_prueba", headers={"Origin": "http://localhost:8000"})

    assert respuesta.status_code == 200
    assert ejecuciones == ["POST"]


def test_post_mismo_origen_ipv6_aceptado(cliente_prueba, ejecuciones):
    respuesta = cliente_prueba.post(
        "/_prueba", headers={"Host": "[::1]:8000", "Origin": "http://[::1]:8000"}
    )

    assert respuesta.status_code == 200
    assert ejecuciones == ["POST"]


def test_cabeceras_antiframing_presentes(cliente_prueba, cliente_desde):
    respuestas = {
        "200": cliente_prueba.get("/_prueba"),
        "403 loopback": cliente_desde("192.168.1.20").get("/_prueba"),
        "403 origen": cliente_prueba.post("/_prueba", headers={"Origin": "http://evil.example"}),
        "400 host": cliente_prueba.get("/_prueba", headers={"Host": "evil.example"}),
    }

    assert respuestas["200"].status_code == 200
    assert respuestas["403 loopback"].status_code == 403
    assert respuestas["403 origen"].status_code == 403
    assert respuestas["400 host"].status_code == 400
    for caso, respuesta in respuestas.items():
        assert_cabeceras_seguridad(respuesta, caso)


def test_error_no_manejado_500_sin_detalle(cliente_desde, cliente_local, ejecuciones):
    local = cliente_desde(cliente_local[0], raise_server_exceptions=False)

    respuesta = local.get("/_prueba_error")

    assert ejecuciones == ["ERROR"]
    assert respuesta.status_code == 500
    assert respuesta.text == "Error interno"
    assert DETALLE_DEL_ERROR not in respuesta.text
    assert "Traceback" not in respuesta.text
    assert_cabeceras_seguridad(respuesta, "500")


@pytest.mark.parametrize("valor", [None, "", "   "], ids=["ausente", "vacia", "solo-espacios"])
def test_config_sin_secret_key_error(monkeypatch, tmp_path, valor):
    if valor is None:
        monkeypatch.delenv("SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("SECRET_KEY", valor)
    # Un .env inexistente: el resultado no depende del .env real del desarrollador.
    sin_env = tmp_path / "no-existe.env"

    with pytest.raises(ConfigError) as error:
        cargar_config(archivo_env=sin_env)

    mensaje = str(error.value)
    assert "Falta SECRET_KEY en .env" in mensaje
    assert 'python -c "import secrets; print(secrets.token_urlsafe(32))"' in mensaje


def test_config_database_url_por_defecto_absoluta(monkeypatch, tmp_path):
    monkeypatch.setenv("SECRET_KEY", "clave-de-prueba")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # Desde otro directorio de trabajo: la ruta no puede depender de él.
    monkeypatch.chdir(tmp_path)

    config = cargar_config(archivo_env=tmp_path / "no-existe.env")

    assert BASE_DIR.is_absolute()
    assert config.database_url == f"sqlite:///{BASE_DIR / 'movimientos.db'}"


def test_conftest_no_filtra_el_env_real(tmp_path):
    """Una variable que solo está en el `.env` real no llega al proceso de los tests.

    Corre en un subproceso: simula el `.env` real (`ARCHIVO_ENV`) con un archivo falso, ejecuta
    `tests/conftest.py` e importa `app.main` como lo hace el fixture. Control: sin el conftest, la
    misma importación sí carga la variable (prueba que la simulación es real).
    """
    env_real_falso = tmp_path / ".env"
    env_real_falso.write_text(
        "VARIABLE_SOLO_EN_ENV_REAL=se-filtro\nSMTP_HOST=smtp.env-real.example\n",
        encoding="utf-8",
    )
    programa = (
        "import os, runpy, sys\n"
        "from pathlib import Path\n"
        "import app.config\n"
        "app.config.ARCHIVO_ENV = Path(sys.argv[1])\n"
        "if sys.argv[2]:\n"
        "    runpy.run_path(sys.argv[2])\n"
        "import app.main\n"
        "print(os.environ.get('VARIABLE_SOLO_EN_ENV_REAL'), os.environ.get('SMTP_HOST'))\n"
    )
    entorno = {
        clave: valor
        for clave, valor in os.environ.items()
        if clave not in ("VARIABLE_SOLO_EN_ENV_REAL", "SMTP_HOST")
    }

    def correr(conftest: str) -> list[str]:
        resultado = subprocess.run(
            [sys.executable, "-c", programa, str(env_real_falso), conftest],
            cwd=BASE_DIR,
            env=entorno,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert resultado.returncode == 0, resultado.stderr
        return resultado.stdout.split()

    assert correr("") == ["se-filtro", "smtp.env-real.example"]
    assert correr(str(BASE_DIR / "tests" / "conftest.py")) == ["None", "None"]


def test_configurar_registro_idempotente():
    logger = configurar_registro()
    configurar_registro()

    propios = [h for h in logger.handlers if h.get_name() == "app.consola"]
    assert len(propios) == 1
