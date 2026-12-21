"""Tests del Block 4: formulario de alta de movimientos, de punta a punta con `TestClient`.

La base de cada test es la de `config_prueba` (conftest), migrada a `head`; `cliente` y `fabrica`
apuntan a la misma base, así que `cantidad_filas(fabrica)` ve lo que guardó la app.
"""

import hashlib
import logging
from datetime import date
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import BASE_DIR
from app.modelos import Movimiento
from tests.ayudas import (
    ALTA_AC68,
    BASE_URL,
    CLIENTE_LOCAL,
    RUTA_HTMX,
    assert_cabeceras_seguridad,
    cantidad_filas,
    post_alta,
)

# SHA-256 de `app/static/htmx-2.0.4.min.js` (R-10). El archivo se descargó de
# https://unpkg.com/htmx.org@2.0.4/dist/htmx.min.js y su SHA-384 coincide con el SRI que publica la
# documentación de htmx para 2.0.4
# (sha384-HGfztofotfshcF7+8n44JQL2oJmowVChPTg48S+jvZoztPfvwD79OC/LTtG6dMp+). Si este test falla,
# alguien cambió el archivo: volver a descargarlo y verificarlo, nunca actualizar la constante a
# ciegas.
HTMX_SHA256 = "e209dda5c8235479f3166defc7750e1dbcd5a5c1808b7792fc2e6733768fb447"

IP_REMOTA = "192.168.1.20"
MENSAJE_GUARDADO = "Movimiento guardado"
OPCION_SIN_TIPO = "Elegí primero el tipo"
OPCION_ELEGI_TIPO = "Elegí el tipo"
OPCION_ELEGI_CLASIFICACION = "Elegí la clasificación"
ERROR_OBLIGATORIO = "Este campo es obligatorio"

CLASIFICACIONES_EGRESO = ["SUELDOS", "IMPUESTOS-TASAS", "VIATICOS", "PAGO-PROVEEDORES", "TURISMO"]
CLASIFICACIONES_INGRESO = ["SERVICIOS-PRESTADOS", "ALQUILERES", "FINANCIEROS"]

# AC-01 (AC-68 de PRD-002) es `ALTA_AC68`, en `tests/ayudas.py`.
# AC-02.
ALTA_INGRESO = {
    "descripcion": "Alquiler local",
    "tipo": "Ingreso",
    "monto": "500",
    "clasificacion": "ALQUILERES",
    "fecha": "20/10/2026",
}
CAMPOS = ("descripcion", "tipo", "monto", "clasificacion", "fecha")


class _Pagina(HTMLParser):
    """Lo que un test necesita leer de una página: selects, inputs, y el texto y los atributos de
    cada `id`."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.selects: dict[str, list[dict]] = {}
        self.inputs: dict[str, str] = {}
        self.textos: dict[str, str] = {}
        self.atributos: dict[str, dict[str, str | None]] = {}
        self._select_actual: str | None = None
        self._opcion_actual: dict | None = None
        self._ids_abiertos: list[tuple[str, str]] = []  # (etiqueta, id)
        self.feed(html)
        self.close()

    def handle_starttag(self, etiqueta, atributos):
        attrs = dict(atributos)
        if etiqueta == "select":
            self._select_actual = attrs.get("name") or attrs.get("id")
            self.selects[self._select_actual] = []
        elif etiqueta == "option" and self._select_actual is not None:
            self._opcion_actual = {
                "value": attrs.get("value"),
                "texto": "",
                "disabled": "disabled" in attrs,
                "selected": "selected" in attrs,
            }
            self.selects[self._select_actual].append(self._opcion_actual)
        elif etiqueta == "input" and "name" in attrs:
            self.inputs[attrs["name"]] = attrs.get("value") or ""
        if "id" in attrs:
            self.atributos[attrs["id"]] = attrs
        if "id" in attrs and etiqueta not in ("input", "option"):
            self._ids_abiertos.append((etiqueta, attrs["id"]))
            self.textos.setdefault(attrs["id"], "")

    def handle_endtag(self, etiqueta):
        if etiqueta == "select":
            self._select_actual = None
        if etiqueta == "option":
            self._opcion_actual = None
        if self._ids_abiertos and self._ids_abiertos[-1][0] == etiqueta:
            self._ids_abiertos.pop()

    def handle_data(self, datos):
        if self._opcion_actual is not None:
            self._opcion_actual["texto"] += datos
        for _, identificador in self._ids_abiertos:
            self.textos[identificador] += datos

    def opciones(self, select: str) -> list[str]:
        """Los valores que el operador puede elegir (sin las opciones deshabilitadas)."""
        return [o["value"] for o in self.selects[select] if not o["disabled"]]

    def elegida(self, select: str) -> str | None:
        marcadas = [o["value"] for o in self.selects[select] if o["selected"]]
        return marcadas[0] if marcadas else None


def _remoto(cliente: TestClient) -> TestClient:
    """Otro cliente sobre la misma app, conectado desde una máquina de la red."""
    return TestClient(cliente.app, base_url=BASE_URL, client=(IP_REMOTA, 50000))


def _movimientos(fabrica) -> list[Movimiento]:
    with fabrica() as sesion:
        return list(sesion.scalars(select(Movimiento).order_by(Movimiento.id)))


def test_alta_ac68_registra_egreso(cliente, fabrica):
    respuesta = post_alta(cliente, **ALTA_AC68)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/movimientos/nuevo?guardado=1"
    [movimiento] = _movimientos(fabrica)
    assert movimiento.descripcion == "Sueldo marzo"
    assert movimiento.tipo == "Egreso"
    assert movimiento.monto == -1000
    assert movimiento.clasificacion == "SUELDOS"
    assert movimiento.fecha == date(2026, 10, 20)


def test_alta_ingreso_registra_monto_positivo(cliente, fabrica):
    respuesta = post_alta(cliente, **ALTA_INGRESO)

    assert respuesta.status_code == 303
    [movimiento] = _movimientos(fabrica)
    assert movimiento.tipo == "Ingreso"
    assert movimiento.monto == 500
    assert movimiento.clasificacion == "ALQUILERES"


def test_formulario_ofrece_tipos_exactos(cliente):
    respuesta = cliente.get("/movimientos/nuevo")

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    pagina = _Pagina(respuesta.text)
    assert pagina.opciones("tipo") == ["Ingreso", "Egreso"]
    # Lo único además de los dos tipos es el texto de ayuda, que no se puede elegir ni enviar.
    for opcion in pagina.selects["tipo"]:
        assert opcion["value"] in ("Ingreso", "Egreso") or (
            opcion["disabled"] and opcion["value"] == ""
        )


@pytest.mark.parametrize(
    ("tipo", "esperadas"),
    [("Egreso", CLASIFICACIONES_EGRESO), ("Ingreso", CLASIFICACIONES_INGRESO)],
)
def test_selector_clasificaciones_por_tipo(cliente, tipo, esperadas):
    respuesta = cliente.get("/movimientos/clasificaciones", params={"tipo": tipo})

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    pagina = _Pagina(respuesta.text)
    assert list(pagina.selects) == ["clasificacion"]
    assert pagina.opciones("clasificacion") == esperadas
    # Lo único además de las clasificaciones del tipo es el texto de ayuda, que no se puede elegir
    # ni enviar.
    for opcion in pagina.selects["clasificacion"]:
        assert opcion["value"] in esperadas or (opcion["disabled"] and opcion["value"] == "")


@pytest.mark.parametrize("params", [{"tipo": "Otro"}, {"tipo": ""}, {}], ids=["otro", "vacio", "sin"])
def test_selector_tipo_invalido_deshabilitado(cliente, params):
    respuesta = cliente.get("/movimientos/clasificaciones", params=params)

    assert respuesta.status_code == 200
    pagina = _Pagina(respuesta.text)
    [opcion] = pagina.selects["clasificacion"]
    assert opcion["disabled"]
    assert opcion["texto"].strip() == OPCION_SIN_TIPO
    assert pagina.opciones("clasificacion") == []


def test_clasificacion_de_otro_tipo_rechazada_422(cliente, fabrica):
    respuesta = post_alta(cliente, **dict(ALTA_AC68, clasificacion="ALQUILERES"))

    assert respuesta.status_code == 422
    pagina = _Pagina(respuesta.text)
    assert "La clasificación no corresponde al tipo de movimiento" in pagina.textos[
        "error-clasificacion"
    ]
    assert cantidad_filas(fabrica) == 0


def test_pedido_remoto_rechazado_403(cliente, fabrica):
    # Control: desde la propia máquina las tres rutas existen y responden.
    assert cliente.get("/movimientos/nuevo").status_code == 200
    assert cliente.get(RUTA_HTMX).status_code == 200

    remoto = _remoto(cliente)
    respuestas = {
        "GET formulario": remoto.get("/movimientos/nuevo"),
        "GET estático": remoto.get(RUTA_HTMX),
        "POST alta": remoto.post(
            "/movimientos", data=ALTA_AC68, headers={"Origin": BASE_URL}, follow_redirects=False
        ),
    }

    for caso, respuesta in respuestas.items():
        assert respuesta.status_code == 403, caso
        assert 'name="descripcion"' not in respuesta.text, caso
    assert cantidad_filas(fabrica) == 0
    # Control: el mismo POST desde la propia máquina sí guarda (el 403 era por la IP).
    assert post_alta(cliente, **ALTA_AC68).status_code == 303
    assert cantidad_filas(fabrica) == 1


def test_post_sin_origin_rechazado_403(cliente, fabrica):
    respuesta = cliente.post("/movimientos", data=ALTA_AC68, follow_redirects=False)

    assert respuesta.status_code == 403
    assert cantidad_filas(fabrica) == 0
    # Control: el mismo POST con `Origin` del propio origen sí guarda (el 403 era por el Origin).
    assert post_alta(cliente, **ALTA_AC68).status_code == 303
    assert cantidad_filas(fabrica) == 1


def test_guardado_muestra_mensaje_y_formulario_vacio(cliente, fabrica):
    redireccion = post_alta(cliente, **ALTA_AC68)
    assert redireccion.status_code == 303

    respuesta = cliente.get(redireccion.headers["location"])

    assert respuesta.status_code == 200
    assert MENSAJE_GUARDADO in respuesta.text
    pagina = _Pagina(respuesta.text)
    for campo in ("descripcion", "monto", "fecha"):
        assert pagina.inputs[campo] == "", campo
    assert pagina.elegida("tipo") in (None, "")
    assert pagina.opciones("clasificacion") == []
    assert "Sueldo marzo" not in respuesta.text
    assert cantidad_filas(fabrica) == 1
    # Solo `guardado=1` muestra el mensaje.
    for consulta in ("", "?guardado=0", "?guardado=si"):
        otra = cliente.get(f"/movimientos/nuevo{consulta}")
        assert otra.status_code == 200
        assert MENSAJE_GUARDADO not in otra.text, consulta


def test_datos_invalidos_rechazados_conservan_valores(cliente, fabrica):
    escrito = dict(ALTA_AC68, descripcion="", monto="abc", fecha="30/02/2026")

    respuesta = post_alta(cliente, **escrito)

    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("text/html")
    assert MENSAJE_GUARDADO not in respuesta.text
    pagina = _Pagina(respuesta.text)
    assert "Este campo es obligatorio" in pagina.textos["error-descripcion"]
    assert "El monto debe escribirse solo con dígitos" in pagina.textos["error-monto"]
    assert "Fecha inválida: usar dd/mm/aaaa" in pagina.textos["error-fecha"]
    assert "error-tipo" not in pagina.textos
    assert "error-clasificacion" not in pagina.textos
    # Lo escrito sigue en el formulario, incluido el selector de clasificación del tipo elegido.
    assert pagina.inputs["descripcion"] == ""
    assert pagina.inputs["monto"] == "abc"
    assert pagina.inputs["fecha"] == "30/02/2026"
    assert pagina.elegida("tipo") == "Egreso"
    assert pagina.opciones("clasificacion") == CLASIFICACIONES_EGRESO
    assert pagina.elegida("clasificacion") == "SUELDOS"
    assert cantidad_filas(fabrica) == 0


@pytest.mark.parametrize("campo", ["descripcion", "monto", "fecha"])
def test_descripcion_con_script_escapada(cliente, fabrica, campo):
    # R-06 sobre todo lo que el 422 devuelve escrito: la descripción (con monto inválido para que
    # haya 422) y también el monto y la fecha, que con el ataque ya son inválidos.
    ataque = '<script>alert(1)</script>'
    escrito = dict(ALTA_AC68, monto="abc")
    escrito[campo] = ataque

    respuesta = post_alta(cliente, **escrito)

    assert respuesta.status_code == 422
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in respuesta.text
    assert "<script>alert(1)" not in respuesta.text
    assert _Pagina(respuesta.text).inputs[campo] == ataque
    assert cantidad_filas(fabrica) == 0


def test_htmx_hash_verificado():
    contenido = (BASE_DIR / "app" / "static" / "htmx-2.0.4.min.js").read_bytes()

    assert hashlib.sha256(contenido).hexdigest() == HTMX_SHA256


# --- Tests adicionales (no listados en la spec; ver el informe del Block 4) ---


def test_raiz_redirige_al_formulario(cliente):
    respuesta = cliente.get("/", follow_redirects=False)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/movimientos/nuevo"


def test_alta_exitosa_queda_registrada(cliente, fabrica, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        respuesta = post_alta(cliente, **ALTA_AC68)

    assert respuesta.status_code == 303
    [movimiento] = _movimientos(fabrica)
    registros = [r.getMessage() for r in caplog.records if r.name.startswith("app.")]
    assert any(
        f"id={movimiento.id}" in mensaje and "127.0.0.1" in mensaje for mensaje in registros
    ), registros


def test_formulario_carga_htmx_y_pide_clasificaciones_al_cambiar_tipo(cliente):
    respuesta = cliente.get("/movimientos/nuevo")

    assert f'src="{RUTA_HTMX}"' in respuesta.text
    assert 'hx-get="/movimientos/clasificaciones"' in respuesta.text
    assert 'hx-target="#clasificacion"' in respuesta.text
    assert 'method="post"' in respuesta.text
    assert 'action="/movimientos"' in respuesta.text
    assert "hx-post" not in respuesta.text


# --- Ronda de corrección del Block 4 (decisión 29) ---


def _placeholder_clasificacion(pagina: _Pagina) -> dict:
    """La primera opción del selector de clasificación, que tiene que ser el texto de ayuda."""
    primera = pagina.selects["clasificacion"][0]
    assert primera["value"] == ""
    assert primera["disabled"]
    assert primera["texto"].strip() == OPCION_ELEGI_CLASIFICACION
    return primera


def test_campo_enviado_como_archivo_422_sin_detalles(cliente, fabrica):
    # Un campo que llega como archivo no es un `str`: es el único 422 que arma FastAPI y no
    # `validar_alta`. Tiene que ser un cuerpo fijo, nunca el JSON con los detalles del upload (R-11).
    otros = {campo: valor for campo, valor in ALTA_AC68.items() if campo != "descripcion"}

    respuesta = cliente.post(
        "/movimientos",
        data=otros,
        files={"descripcion": ("a.txt", b"hola", "text/plain")},
        headers={"Origin": BASE_URL},
        follow_redirects=False,
    )

    assert respuesta.status_code == 422
    assert "application/json" not in respuesta.headers["content-type"]
    assert respuesta.text == "Datos inválidos"
    for detalle in ("filename", "_file", "detail", "a.txt", "UploadFile", "hola"):
        assert detalle not in respuesta.text, detalle
    assert_cabeceras_seguridad(respuesta, "422 por archivo")
    assert cantidad_filas(fabrica) == 0


@pytest.mark.parametrize("tipo", ["Egreso", "Ingreso"])
def test_selector_clasificaciones_arranca_sin_eleccion(cliente, tipo):
    # Fragmento de HTMX al cambiar el tipo: el texto de ayuda primero y seleccionado.
    fragmento = _Pagina(cliente.get("/movimientos/clasificaciones", params={"tipo": tipo}).text)
    assert _placeholder_clasificacion(fragmento)["selected"]
    assert [o["value"] for o in fragmento.selects["clasificacion"] if o["selected"]] == [""]

    # Formulario re-renderizado con el tipo elegido y sin clasificación: lo mismo.
    respuesta = post_alta(cliente, **dict(ALTA_AC68, tipo=tipo, clasificacion=""))
    assert respuesta.status_code == 422
    pagina = _Pagina(respuesta.text)
    assert _placeholder_clasificacion(pagina)["selected"]
    assert [o["value"] for o in pagina.selects["clasificacion"] if o["selected"]] == [""]


def test_clasificacion_de_otro_tipo_422_no_preselecciona(cliente, fabrica):
    respuesta = post_alta(cliente, **dict(ALTA_AC68, clasificacion="ALQUILERES"))

    assert respuesta.status_code == 422
    pagina = _Pagina(respuesta.text)
    assert pagina.opciones("clasificacion") == CLASIFICACIONES_EGRESO
    elegidas = [o["value"] for o in pagina.selects["clasificacion"] if o["selected"]]
    assert not set(elegidas) & set(CLASIFICACIONES_EGRESO), elegidas
    assert _placeholder_clasificacion(pagina)["selected"]
    assert cantidad_filas(fabrica) == 0


def test_alta_sin_tipo_ni_clasificacion_422(cliente, fabrica):
    # Así lo manda el navegador con las opciones de ayuda elegidas: deshabilitadas, no viajan.
    sin_elegir = {c: v for c, v in ALTA_AC68.items() if c not in ("tipo", "clasificacion")}

    respuesta = post_alta(cliente, **sin_elegir)

    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("text/html")
    pagina = _Pagina(respuesta.text)
    assert ERROR_OBLIGATORIO in pagina.textos["error-tipo"]
    assert ERROR_OBLIGATORIO in pagina.textos["error-clasificacion"]
    assert cantidad_filas(fabrica) == 0


def test_selector_tipo_reemplaza_el_selector_de_clasificacion_entero(cliente):
    # outerHTML: el fragmento trae su propio `<select id="clasificacion">`; con innerHTML quedaría
    # un select dentro de otro.
    pagina = _Pagina(cliente.get("/movimientos/nuevo").text)

    assert pagina.atributos["tipo"].get("hx-swap") == "outerHTML"


def test_formulario_vacio_arranca_en_elegi_el_tipo(cliente):
    pagina = _Pagina(cliente.get("/movimientos/nuevo").text)

    primera = pagina.selects["tipo"][0]
    assert primera["value"] == ""
    assert primera["disabled"]
    assert primera["selected"]
    assert primera["texto"].strip() == OPCION_ELEGI_TIPO
    assert pagina.elegida("tipo") == ""


def test_log_del_alta_sin_descripcion_ni_monto(cliente, fabrica, caplog):
    alta = dict(ALTA_AC68, descripcion="Pago secreto Zeta", monto="987654")

    with caplog.at_level(logging.DEBUG):
        respuesta = post_alta(cliente, **alta)

    assert respuesta.status_code == 303
    [movimiento] = _movimientos(fabrica)
    # Control: el alta sí quedó en el registro.
    assert any(
        f"id={movimiento.id}" in r.getMessage() for r in caplog.records if r.name.startswith("app")
    )
    assert "Pago secreto Zeta" not in caplog.text
    assert "987654" not in caplog.text


def test_monto_y_fecha_ayudan_a_escribir(cliente):
    pagina = _Pagina(cliente.get("/movimientos/nuevo").text)

    assert pagina.atributos["monto"].get("inputmode") == "numeric"
    assert pagina.atributos["fecha"].get("placeholder") == "dd/mm/aaaa"


def test_tipo_invalido_muestra_error_junto_al_tipo(cliente, fabrica):
    respuesta = post_alta(cliente, **dict(ALTA_AC68, tipo="Otro"))

    assert respuesta.status_code == 422
    pagina = _Pagina(respuesta.text)
    assert "Tipo inválido" in pagina.textos["error-tipo"]
    # Junto al campo: después del selector de tipo y antes del campo siguiente (monto).
    html = respuesta.text
    assert html.index('id="tipo"') < html.index('id="error-tipo"') < html.index('id="monto"')
    assert cantidad_filas(fabrica) == 0


def test_campo_enviado_como_archivo_422_queda_registrado_sin_datos(cliente, fabrica, caplog):
    # Como los 403 de `app.seguridad`: warning con método, ruta e IP, y nada de lo enviado (ni el
    # nombre ni el contenido del archivo, ni los otros campos).
    otros = dict(ALTA_AC68, monto="987654", fecha="17/03/2026")
    del otros["descripcion"]

    with caplog.at_level(logging.DEBUG, logger="app"):
        respuesta = cliente.post(
            "/movimientos",
            data=otros,
            files={"descripcion": ("secreto-zeta.txt", b"contenido-ultrasecreto", "text/plain")},
            headers={"Origin": BASE_URL},
            follow_redirects=False,
        )

    assert respuesta.status_code == 422
    assert respuesta.text == "Datos inválidos"
    registros = [r for r in caplog.records if r.name.startswith("app")]
    avisos = [
        r.getMessage()
        for r in registros
        if r.levelno == logging.WARNING and r.name == "app.seguridad"
    ]
    assert any(
        "POST" in m and "/movimientos" in m and CLIENTE_LOCAL[0] in m for m in avisos
    ), avisos
    texto = "\n".join(r.getMessage() for r in registros) + caplog.text
    for enviado in ("secreto-zeta", "contenido-ultrasecreto", *otros.values()):
        assert enviado not in texto, enviado
    assert cantidad_filas(fabrica) == 0


def test_alta_sin_descripcion_monto_ni_fecha_en_el_pedido_422(cliente, fabrica):
    # Los tres campos no viajan: el formulario re-renderizado (no el 422 de FastAPI) con
    # "Este campo es obligatorio" en cada uno.
    solo_tipo = {c: v for c, v in ALTA_AC68.items() if c in ("tipo", "clasificacion")}

    respuesta = post_alta(cliente, **solo_tipo)

    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("text/html")
    pagina = _Pagina(respuesta.text)
    for campo in ("descripcion", "monto", "fecha"):
        assert ERROR_OBLIGATORIO in pagina.textos[f"error-{campo}"], campo
        assert pagina.inputs[campo] == "", campo
    assert cantidad_filas(fabrica) == 0


def test_boton_de_envio_dice_aceptar(cliente):
    html = cliente.get("/movimientos/nuevo").text
    assert '<button type="submit">Aceptar</button>' in html
    assert "Guardar" not in html
