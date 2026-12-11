# Decisiones FEAT-001: Alta de movimientos (RF-01)

Decisiones aprobadas fuera de la spec durante CODE. La spec queda sellada mientras el gate `spec`
está en pie; lo que el código necesitó decidir y la spec no decía queda acá.

Formato: decisión — quién la aprobó — fecha — bloque.

## Block 1 — Base del proyecto y seguridad de acceso

1. **Validación de Host con `HostPermitido`, subclase de `TrustedHostMiddleware`.** El
   `TrustedHostMiddleware` de Starlette 0.46.2 separa el puerto con `split(":")` y rechazaba siempre
   `[::1]`, que la spec pide aceptar; además su 400 salía sin cabeceras anti-framing (R-12). Detalle
   y opciones en `docs/adr/adr-001-host-permitido-ipv6.md`. — RODERA Roberto (usuario) — 2026-12-11
   — Block 1
2. **`starlette==0.46.2` fijada aparte en `requirements.txt`.** `HostPermitido` reemplaza el
   `__call__` y usa atributos internos de esa versión; actualizar FastAPI o Starlette implica revisar
   la subclase y correr `tests/test_seguridad.py`. — RODERA Roberto (usuario) — 2026-12-11 — Block 1
3. **El puerto de la cabecera Host no se valida como numérico** (misma semántica que Starlette). R-02
   no se debilita porque `VerificarOrigen` compara `Origin` exacto contra el Host. — RODERA Roberto
   (usuario) — 2026-12-11 — Block 1
4. **La app arranca con el valor de ejemplo de `SECRET_KEY` de `.env.example`.** Rechazarlo queda
   para el ticket de login (R-09): en este ticket la clave todavía no firma nada. — RODERA Roberto
   (usuario) — 2026-12-11 — Block 1
5. **Lock de dependencias transitivas.** Se agregan `requirements.lock` (generado con
   `uv pip compile requirements.txt -o requirements.lock --python-version 3.12 --python-platform
   x86_64-unknown-linux-gnu`, solo para Linux/WSL, sin hashes) y `tests/test_dependencias.py`
   (coherencia con `requirements.txt`, solo `==`, sin opciones que cambien el origen de los
   paquetes). Ninguno de los dos figura en la lista de archivos del Block 1 de la spec; se agregan
   por la regla "Lockfile always committed" de `.daw/rules/security.instructions.md`, a pedido de la
   revisión de arquitectura. La instalación reproducible pasa a ser `uv pip sync requirements.lock`.
   — RODERA Roberto (usuario) — 2026-12-11 — Block 1
6. **La instrucción de instalación de `AGENTS.md` ("Cómo correr") pasa a `uv pip sync
   requirements.lock` en el Block 4**, junto con el cambio a esa sección que la spec ya le asigna
   (entrar por `http://localhost:8000`, sin proxy ni túnel). La spec no prevé este agregado. —
   RODERA Roberto (usuario) — 2026-12-11 — Block 1 (se ejecuta en Block 4)
