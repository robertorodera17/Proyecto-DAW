"""Capa de seguridad de acceso (FR-05; threat model R-01, R-02, R-03, R-04, R-11, R-12).

Middlewares ASGI puros. Orden en `app.main.crear_app`, de afuera hacia adentro:

    FiltroLoopback -> HostPermitido(HOSTS_PERMITIDOS) -> VerificarOrigen
    -> CabecerasSeguridad -> rutas

`HostPermitido` es un `TrustedHostMiddleware` que entiende `[::1]` con puerto. Los errores no
manejados los responde `error_interno` (500 sin detalles, R-11), y los de validación propios de
FastAPI, `datos_invalidos` (422 sin detalles, R-11).

Mientras la app no tenga login, solo atiende a la propia máquina. PROHIBIDO:
- agregar a una lista blanca la IP del gateway de Windows (ej. 172.21.160.1) o rangos privados
  (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16): le daría a toda la red el acceso del operador (R-03);
- confiar en cabeceras `X-Forwarded-*` o poner un proxy inverso / túnel delante (R-04): todo
  pedido parecería venir de 127.0.0.1 y el filtro quedaría anulado.
"""

import ipaddress
import logging
from collections.abc import Sequence

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.seguridad")

# Hosts válidos en la cabecera `Host` (anti DNS rebinding, R-02), para `HostPermitido`.
HOSTS_PERMITIDOS = ["localhost", "127.0.0.1", "[::1]"]

# Anti-framing (clickjacking, R-12) y anti-sniffing, en toda respuesta.
CABECERAS_SEGURIDAD = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
}

MENSAJE_SOLO_LOOPBACK = "Acceso permitido solo desde esta máquina"
MENSAJE_ORIGEN_NO_PERMITIDO = "Origen no permitido"
MENSAJE_HOST_INVALIDO = "Invalid host header"
MENSAJE_ERROR_INTERNO = "Error interno"
MENSAJE_DATOS_INVALIDOS = "Datos inválidos"

METODOS_QUE_ESCRIBEN = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _rechazo(mensaje: str) -> PlainTextResponse:
    """403 con cuerpo fijo y las cabeceras anti-framing.

    Los rechazos se generan en middlewares más externos que `CabecerasSeguridad`, así que llevan
    las cabeceras por su cuenta.
    """
    return PlainTextResponse(mensaje, status_code=403, headers=CABECERAS_SEGURIDAD)


def es_loopback(cliente: object) -> bool:
    """True solo si `cliente` es una tupla (host, puerto) con una IP loopback.

    Acepta 127.0.0.0/8, ::1 e IPv4 mapeada a loopback (::ffff:127.0.0.1). Cualquier otra cosa
    —None, un host no parseable, una IP privada o pública— es False.
    """
    if not isinstance(cliente, (tuple, list)) or not cliente:
        return False
    host = cliente[0]
    if not isinstance(host, str):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    mapeada = getattr(ip, "ipv4_mapped", None)
    if mapeada is not None:
        ip = mapeada
    return ip.is_loopback


def _ip_para_registro(cliente: object) -> str:
    if isinstance(cliente, (tuple, list)) and cliente:
        return str(cliente[0])
    return "desconocida"


class FiltroLoopback:
    """Rechaza con 403 todo pedido cuya conexión TCP no venga de la propia máquina.

    Mira solo `scope["client"]` (la IP de la conexión), nunca cabeceras. `lifespan` pasa: no es un
    pedido de nadie.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or es_loopback(scope.get("client")):
            await self.app(scope, receive, send)
            return

        metodo = scope.get("method", scope["type"].upper())
        logger.warning(
            "Pedido rechazado (no loopback): %s %r desde %r",
            metodo,
            scope.get("path", ""),
            _ip_para_registro(scope.get("client")),
        )
        if scope["type"] == "http":
            await _rechazo(MENSAJE_SOLO_LOOPBACK)(scope, receive, send)
        else:
            # websocket: cerrar antes de aceptar hace que el servidor responda 403.
            await send({"type": "websocket.close", "code": 1008})


def host_sin_puerto(valor: str) -> str:
    """El host de una cabecera `Host`, sin el puerto, respetando los corchetes de IPv6.

    `[::1]:8000` y `[::1]` -> `[::1]`; `localhost:8000` -> `localhost`. Un literal IPv6 mal
    formado (sin `]`, o con algo que no sea `:puerto` después) devuelve `""`, que no es un host
    permitido.
    """
    if valor.startswith("["):
        fin = valor.find("]")
        if fin == -1:
            return ""
        resto = valor[fin + 1 :]
        if resto and not resto.startswith(":"):
            return ""
        return valor[: fin + 1]
    return valor.split(":")[0]


class HostPermitido(TrustedHostMiddleware):
    """`TrustedHostMiddleware` que acepta literales IPv6 con puerto (`[::1]:8000`).

    El de Starlette 0.46 corta el `Host` en el primer `:` y convierte `[::1]:8000` en `[`, así que
    nunca aceptaría `[::1]`. Este compara con `host_sin_puerto`; el resto del comportamiento es el
    del original (400 "Invalid host header" para cualquier otro host), salvo que no redirige a
    `www.` y que el 400 lleva las cabeceras anti-framing (se genera fuera de `CabecerasSeguridad`).
    """

    def __init__(self, app: ASGIApp, allowed_hosts: Sequence[str] | None = None) -> None:
        super().__init__(app, allowed_hosts=allowed_hosts, www_redirect=False)

    def _es_permitido(self, host: str) -> bool:
        return any(
            host == patron or (patron.startswith("*") and host.endswith(patron[1:]))
            for patron in self.allowed_hosts
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.allow_any or scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        host = host_sin_puerto(Headers(scope=scope).get("host", ""))
        if host and self._es_permitido(host):
            await self.app(scope, receive, send)
            return

        respuesta = PlainTextResponse(
            MENSAJE_HOST_INVALIDO, status_code=400, headers=CABECERAS_SEGURIDAD
        )
        await respuesta(scope, receive, send)


class VerificarOrigen:
    """Anti-CSRF (R-01): los métodos que escriben exigen `Origin` igual al origen del pedido.

    El origen esperado es `scheme://host[:puerto]`, con el `Host` del propio pedido (ya validado
    por `HostPermitido`). Sin `Origin`, o con otro, responde 403 sin llegar a la ruta.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method", "").upper() not in METODOS_QUE_ESCRIBEN:
            await self.app(scope, receive, send)
            return

        cabeceras = Headers(scope=scope)
        host = cabeceras.get("host", "")
        origen = cabeceras.get("origin")
        esperado = f"{scope.get('scheme', 'http')}://{host}"

        if host and origen == esperado:
            await self.app(scope, receive, send)
            return

        logger.warning(
            "Pedido rechazado (origen no permitido): %s %r desde %r, Origin=%r",
            scope.get("method"),
            scope.get("path", ""),
            _ip_para_registro(scope.get("client")),
            origen,
        )
        await _rechazo(MENSAJE_ORIGEN_NO_PERMITIDO)(scope, receive, send)


class CabecerasSeguridad:
    """Agrega `CABECERAS_SEGURIDAD` a toda respuesta HTTP que pasa por las rutas (R-12).

    La `Content-Security-Policy` de la app se define SOLO en `CABECERAS_SEGURIDAD`: este middleware
    pisa cualquier CSP que ponga una ruta. Un bloque que necesite más directivas (por ejemplo,
    `default-src` o `script-src` para las plantillas) tiene que extender esa constante, no poner
    la cabecera en la ruta, porque se perdería sin aviso.

    Las respuestas que se generan fuera de este middleware (rechazos de `FiltroLoopback`,
    `HostPermitido` y `VerificarOrigen`, y el 500 de `error_interno`) llevan las mismas
    cabeceras por su cuenta.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def enviar_con_cabeceras(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start":
                cabeceras = MutableHeaders(scope=mensaje)
                for nombre, valor in CABECERAS_SEGURIDAD.items():
                    cabeceras[nombre] = valor
            await send(mensaje)

        await self.app(scope, receive, enviar_con_cabeceras)


async def error_interno(request: Request, exc: Exception) -> PlainTextResponse:
    """Manejador de errores no previstos: 500 con cuerpo fijo, sin traza ni detalles (R-11).

    Lo invoca `ServerErrorMiddleware`, que está por fuera de todos los middlewares de la app, así
    que lleva las cabeceras anti-framing por su cuenta. La traza sigue saliendo en la consola de
    uvicorn (Starlette vuelve a lanzar la excepción después de responder), nunca al navegador.
    """
    return PlainTextResponse(MENSAJE_ERROR_INTERNO, status_code=500, headers=CABECERAS_SEGURIDAD)


async def datos_invalidos(request: Request, exc: Exception) -> PlainTextResponse:
    """Manejador de `RequestValidationError`: 422 con cuerpo fijo, sin detalles (R-11).

    Reemplaza el 422 en JSON de FastAPI, que devuelve el detalle de cada campo (incluido el
    contenido de un archivo subido donde se esperaba texto). Las rutas reciben todo como
    `str = Form("")` y validan por su cuenta, así que esto solo lo alcanza un pedido que no armó el
    formulario. Corre dentro de `CabecerasSeguridad` (lo invoca el `ExceptionMiddleware` de las
    rutas), pero lleva igual las cabeceras anti-framing por su cuenta, como `error_interno`, para
    no depender del orden de los middlewares.

    Queda registrado como los 403: método, ruta e IP. Nunca `exc.errors()`, `exc.body` ni nada de
    lo enviado (pueden traer el contenido de un archivo subido).
    """
    logger.warning(
        "Pedido rechazado (datos inválidos): %s %r desde %r",
        request.scope.get("method"),
        request.scope.get("path", ""),
        _ip_para_registro(request.scope.get("client")),
    )
    return PlainTextResponse(
        MENSAJE_DATOS_INVALIDOS, status_code=422, headers=CABECERAS_SEGURIDAD
    )
