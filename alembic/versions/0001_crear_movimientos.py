"""Crear la tabla movimientos.

Revision ID: 0001
Revises:
Create Date: 2026-12-11

Restricciones de dominio en la base, como segunda defensa de FR-04 (la primera es el servicio de
alta): tipo cerrado, signo coherente con el tipo y clasificación válida para el tipo. Baja lógica
prevista desde el inicio con `eliminado` (RF-12): los movimientos no se borran.

Las expresiones están escritas acá a propósito, y no importadas de `app.modelos`: una migración
describe el esquema de su momento y no debe cambiar cuando cambie el modelo.

Rollback: `downgrade()` elimina el índice y la tabla, y con ella TODOS los movimientos cargados.
En producción, antes de `alembic downgrade`, copiar movimientos.db (es un único archivo).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Crea `movimientos` con sus restricciones y el índice por fecha."""
    op.create_table(
        "movimientos",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("tipo", sa.String(7), nullable=False),
        sa.Column("monto", sa.BigInteger(), nullable=False),
        sa.Column("clasificacion", sa.String(20), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("eliminado", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("creado_en", sa.DateTime(), nullable=False),
        sa.CheckConstraint("tipo IN ('Ingreso','Egreso')", name="ck_movimientos_tipo"),
        sa.CheckConstraint(
            "(tipo = 'Egreso' AND monto <= 0) OR (tipo = 'Ingreso' AND monto >= 0)",
            name="ck_movimientos_signo",
        ),
        sa.CheckConstraint(
            "(tipo = 'Ingreso' AND clasificacion IN "
            "('SERVICIOS-PRESTADOS','ALQUILERES','FINANCIEROS'))"
            " OR (tipo = 'Egreso' AND clasificacion IN "
            "('SUELDOS','IMPUESTOS-TASAS','VIATICOS','PAGO-PROVEEDORES','TURISMO'))",
            name="ck_movimientos_clasificacion",
        ),
    )
    op.create_index("ix_movimientos_fecha", "movimientos", ["fecha", "id"])


def downgrade() -> None:
    """Elimina el índice y la tabla: borra los movimientos (ver el docstring del módulo)."""
    op.drop_index("ix_movimientos_fecha", table_name="movimientos")
    op.drop_table("movimientos")
