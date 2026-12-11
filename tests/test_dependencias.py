"""El lock fija todo el árbol de dependencias (supply chain: lockfile siempre commiteado)."""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
REQUIREMENTS = RAIZ / "requirements.txt"
LOCK = RAIZ / "requirements.lock"

_NOMBRE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")


def _normalizar(nombre: str) -> str:
    """Nombre de paquete normalizado según PEP 503."""
    return re.sub(r"[-_.]+", "-", nombre).lower()


def _lineas_de_requisito(ruta: Path) -> list[str]:
    lineas = []
    for cruda in ruta.read_text(encoding="utf-8").splitlines():
        linea = cruda.split("#", 1)[0].strip()
        if not linea or linea.startswith("-"):
            continue
        lineas.append(linea)
    return lineas


def _fijadas(ruta: Path) -> dict[str, str]:
    """{nombre normalizado: versión} de cada línea `paquete[extras]==versión`."""
    resultado = {}
    for linea in _lineas_de_requisito(ruta):
        coincidencia = _NOMBRE.match(linea)
        assert coincidencia, f"{ruta.name}: la línea {linea!r} no empieza con un nombre de paquete"
        nombre = coincidencia.group(1)
        version = linea.split("==", 1)[1].split(";", 1)[0].strip() if "==" in linea else None
        resultado[_normalizar(nombre)] = version
    return resultado


def test_lock_fija_todas_las_dependencias_directas():
    directas = _fijadas(REQUIREMENTS)
    bloqueadas = _fijadas(LOCK)

    assert directas, "requirements.txt no tiene dependencias"
    for paquete, version in directas.items():
        assert paquete in bloqueadas, f"{paquete} no está en requirements.lock"
        assert bloqueadas[paquete] == version, (
            f"{paquete}: requirements.txt fija {version}, el lock {bloqueadas[paquete]}"
        )


def _lineas_de_opcion(texto: str) -> list[str]:
    """Líneas de opción de pip (`-i`, `--index-url`, `--extra-index-url`, `-f`, `-e`, ...).

    Cualquiera de ellas puede cambiar de dónde salen los paquetes, así que el lock no admite ninguna.
    """
    opciones = []
    for cruda in texto.splitlines():
        linea = cruda.split("#", 1)[0].strip()
        if linea.startswith("-"):
            opciones.append(linea)
    return opciones


def test_una_linea_sin_nombre_de_paquete_falla_con_mensaje(tmp_path):
    ruta = tmp_path / "requirements.lock"
    ruta.write_text("./vendor/paquete-1.0-py3-none-any.whl\n", encoding="utf-8")

    with pytest.raises(AssertionError, match="no empieza con un nombre de paquete"):
        _fijadas(ruta)


def test_lock_sin_opciones_de_origen():
    opciones = _lineas_de_opcion(LOCK.read_text(encoding="utf-8"))

    assert not opciones, f"requirements.lock tiene opciones que cambian el origen de los paquetes: {opciones!r}"


def test_el_chequeo_de_opciones_detecta_un_indice_ajeno():
    mutado = LOCK.read_text(encoding="utf-8") + "--index-url http://evil.example/simple\n-e .\n"

    assert _lineas_de_opcion(mutado) == ["--index-url http://evil.example/simple", "-e ."]


def test_lock_solo_tiene_versiones_exactas():
    lineas = _lineas_de_requisito(LOCK)

    assert lineas, "requirements.lock no tiene requisitos"
    for linea in lineas:
        especificacion = linea.split(";", 1)[0]
        assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[^\]]+\])?==[^=<>~!,\s]+", especificacion.strip()), (
            f"versión no exacta en requirements.lock: {linea!r}"
        )
