"""Regresión de las CVE altas de Starlette 0.46.2 que alcanzan a esta app (decisión 32).

El SAST del cierre de FEAT-001 las encontró con `pip-audit` sobre `requirements.lock`; se corrigen
con Starlette 1.10.0. Estos tests fallan si alguien vuelve a una versión vulnerable (o si una
actualización futura quita la defensa). Afirman sobre el código de estado, nunca sobre el tiempo:
un assert de duración depende de la máquina y falla o pasa por motivos ajenos a la CVE.

CVE-2026-48818 (rutas UNC de Windows en `StaticFiles`) no tiene test acá: la app corre en
Linux/WSL, donde esa ruta no existe.
"""

from app.config import BASE_DIR
from tests.ayudas import (
    ALTA_AC68,
    RUTA_HTMX,
    assert_cabeceras_seguridad,
    cantidad_filas,
    post_alta,
)

LIMITE_CAMPOS = 1000  # el `max_fields` por defecto de Starlette

# Lo que delataría una traza o la estructura interna de la app en el cuerpo de una respuesta.
RASTROS_INTERNOS = ("Traceback", 'File "', ".py", "site-packages", "starlette", str(BASE_DIR))


def _alta_con_campos(total: int) -> dict[str, str]:
    """El alta válida con campos de relleno hasta sumar `total` campos en el formulario."""
    relleno = {f"relleno{i}": "x" for i in range(total - len(ALTA_AC68))}
    return {**ALTA_AC68, **relleno}


def test_formulario_con_mas_de_1000_campos_400_sin_guardar(cliente, fabrica):
    # CVE-2026-54283: Starlette 0.46.2 parseaba un formulario urlencoded sin límite de campos (el
    # límite de 1000 solo valía para multipart); un cuerpo con millones de campos ocupaba la app.
    # Control: con exactamente 1000 campos el alta se guarda (el límite no es más chico).
    dentro_del_limite = post_alta(cliente, **_alta_con_campos(LIMITE_CAMPOS))
    assert dentro_del_limite.status_code == 303
    assert cantidad_filas(fabrica) == 1

    respuesta = post_alta(cliente, **_alta_con_campos(LIMITE_CAMPOS + 1))

    assert respuesta.status_code == 400
    assert cantidad_filas(fabrica) == 1
    # El 400 es el JSON estándar de Starlette (decisión 34): solo `detail`, con un texto, sin
    # trazas ni rutas internas. Y lleva las cabeceras de seguridad.
    assert respuesta.headers["content-type"] == "application/json"
    cuerpo = respuesta.json()
    assert list(cuerpo) == ["detail"], cuerpo
    assert isinstance(cuerpo["detail"], str) and cuerpo["detail"], cuerpo
    for rastro in RASTROS_INTERNOS:
        assert rastro not in respuesta.text, rastro
    assert_cabeceras_seguridad(respuesta, "400 por más de 1000 campos")


def test_range_con_muchos_rangos_solapados_no_responde_206(cliente):
    # CVE-2025-62727: Starlette 0.46.2 fusionaba los rangos de la cabecera `Range` de
    # `StaticFiles`/`FileResponse` en tiempo cuadrático y sin tope de cantidad: un solo pedido
    # congeló la app 17,6 s. En Starlette 1.10 una cabecera con más de 100 rangos
    # (`FileResponse.max_ranges`) se ignora y se responde el archivo entero: 200, no 400 ni 416.
    # Con 1000 rangos solapados la 0.46.2 los fusiona en uno y responde 206 enseguida, así que el
    # test falla rápido contra la versión vulnerable.
    rangos = ",".join(f"{inicio}-{inicio + 1000}" for inicio in range(1000))

    respuesta = cliente.get(RUTA_HTMX, headers={"Range": f"bytes={rangos}"})

    assert respuesta.status_code == 200, respuesta.headers.get("content-range")
    assert "content-range" not in respuesta.headers
    assert respuesta.content == (BASE_DIR / "app" / RUTA_HTMX.lstrip("/")).read_bytes()
