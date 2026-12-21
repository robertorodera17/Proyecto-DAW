# Changelog

Todos los cambios relevantes de este proyecto se registran en este archivo.
El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Unreleased]

### Added
- [FEAT-001] Alta de movimientos (RF-01): formulario web para cargar un ingreso o un egreso con
  descripción, tipo, monto, clasificación del tipo y fecha; el egreso se guarda en negativo y el
  ingreso en positivo, con validación campo por campo que conserva lo escrito.
- [FEAT-001] Tabla `movimientos` con su migración Alembic `0001` y restricciones de tipo, signo y
  clasificación en la base; la app no arranca con la base sin migrar.
- [FEAT-001] Acceso solo desde la propia máquina (403 desde la red) hasta que exista el login,
  con validación de la cabecera `Host`, `Origin` obligatorio en los envíos y cabeceras anti-framing.

### Changed
- [FIX-001] El botón de envío del alta de movimientos dice "Aceptar" en lugar de "Guardar".

### Security
- [FEAT-001] FastAPI 0.168.0 + Starlette 1.10.0 (desde 0.115.14 + 0.46.2) por 7 CVE de Starlette,
  tres de severidad alta (CVE-2025-62727, CVE-2026-54283, CVE-2026-48818); dependencias
  transitivas fijadas en `requirements.lock`.
