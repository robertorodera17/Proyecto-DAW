"""Rutas del formulario de alta de movimientos (FR-01, FR-02, FR-04, FR-06, FR-07).

El alta es un POST de formulario HTML común (sin `hx-post`): si se guarda, 303 a
`/movimientos/nuevo?guardado=1` (la URL cambia y recargar no repite el alta); si no, 422 con el
formulario re-renderizado, lo escrito y un error por campo, que se ve también sin JavaScript. HTMX
solo recarga el selector de clasificación cuando cambia el tipo.

Los campos llegan como `str = Form("")`: FastAPI nunca responde su propio 422 en JSON y toda la
validación es la de `app.movimientos.validar_alta`, sin duplicarla acá. La capa de seguridad
(solo loopback, Host, Origin) la ponen los middlewares de `app.seguridad` antes de llegar acá.

Las plantillas las arma `crear_app` (`app.state.plantillas`), con autoescape: ninguna usa `|safe`
sobre datos del usuario (R-06).
"""

import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.db import obtener_sesion
from app.dominio import TIPOS, clasificaciones_de
from app.movimientos import DatosAlta, ErroresValidacion, registrar_alta

logger = logging.getLogger(__name__)

router = APIRouter()

URL_FORMULARIO = "/movimientos/nuevo"
URL_GUARDADO = f"{URL_FORMULARIO}?guardado=1"
PLANTILLA_ALTA = "movimientos/alta.html"
PLANTILLA_CLASIFICACIONES = "movimientos/_clasificaciones.html"

_SIN_DATOS = DatosAlta(descripcion="", tipo="", monto="", clasificacion="", fecha="")


def _plantillas(request: Request) -> Jinja2Templates:
    return request.app.state.plantillas


def _formulario(
    request: Request,
    datos: DatosAlta,
    errores: dict[str, str] | None = None,
    guardado: bool = False,
    status_code: int = 200,
) -> HTMLResponse:
    """El formulario de alta con `datos` escritos, sus errores por campo y el aviso de guardado."""
    return _plantillas(request).TemplateResponse(
        request,
        PLANTILLA_ALTA,
        {
            "valores": datos,
            "errores": errores or {},
            "guardado": guardado,
            "tipos": TIPOS,
            "clasificaciones": clasificaciones_de(datos.tipo),
            "clasificacion_elegida": datos.clasificacion,
        },
        status_code=status_code,
    )


@router.get(URL_FORMULARIO, response_class=HTMLResponse)
def formulario_alta(request: Request, guardado: str = "") -> HTMLResponse:
    """Formulario vacío. Con `guardado=1` (y solo con ese valor) muestra "Movimiento guardado"."""
    return _formulario(request, _SIN_DATOS, guardado=guardado == "1")


@router.get("/movimientos/clasificaciones", response_class=HTMLResponse)
def selector_clasificaciones(request: Request, tipo: str = "") -> HTMLResponse:
    """Fragmento `<select id="clasificacion">` con las clasificaciones de `tipo` (para HTMX).

    Un tipo que no es de `TIPOS` no es un error para el operador: 200 con la opción deshabilitada.
    """
    return _plantillas(request).TemplateResponse(
        request,
        PLANTILLA_CLASIFICACIONES,
        {"clasificaciones": clasificaciones_de(tipo), "clasificacion_elegida": ""},
    )


@router.post("/movimientos", response_class=HTMLResponse, response_model=None)
def guardar_alta(
    request: Request,
    descripcion: str = Form(""),
    tipo: str = Form(""),
    monto: str = Form(""),
    clasificacion: str = Form(""),
    fecha: str = Form(""),
    sesion: Session = Depends(obtener_sesion),
) -> HTMLResponse | RedirectResponse:
    """Registra el alta (303 al formulario con el aviso) o la rechaza (422 con los errores)."""
    datos = DatosAlta(
        descripcion=descripcion, tipo=tipo, monto=monto, clasificacion=clasificacion, fecha=fecha
    )
    try:
        movimiento = registrar_alta(sesion, datos)
    except ErroresValidacion as error:
        return _formulario(request, datos, errores=error.errores, status_code=422)

    # Dentro de la sesión de la ruta: `registrar_alta` ya hizo commit y el id se lee de la base.
    ip = request.client.host if request.client else "desconocida"
    logger.info("Alta de movimiento id=%s desde %s", movimiento.id, ip)
    return RedirectResponse(URL_GUARDADO, status_code=303)
