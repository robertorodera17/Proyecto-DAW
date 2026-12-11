"""Modelos ORM.

El esquema real lo crea la migración `alembic/versions/0001_crear_movimientos.py`; las restricciones
se declaran también acá, con los mismos nombres, para que el modelo describa la tabla que existe.
Ningún cambio de esquema se hace con `create_all`: va en una migración nueva.
"""

from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Las mismas expresiones que la migración 0001 (segunda defensa de FR-04, después del servicio).
CHECK_TIPO = "tipo IN ('Ingreso','Egreso')"
CHECK_SIGNO = "(tipo = 'Egreso' AND monto <= 0) OR (tipo = 'Ingreso' AND monto >= 0)"
CHECK_CLASIFICACION = (
    "(tipo = 'Ingreso' AND clasificacion IN ('SERVICIOS-PRESTADOS','ALQUILERES','FINANCIEROS'))"
    " OR (tipo = 'Egreso' AND clasificacion IN "
    "('SUELDOS','IMPUESTOS-TASAS','VIATICOS','PAGO-PROVEEDORES','TURISMO'))"
)


class Base(DeclarativeBase):
    pass


class Movimiento(Base):
    """Ingreso o egreso de dinero. Monto con signo: negativo en egreso, positivo en ingreso.

    La baja es lógica (`eliminado`, RF-12): nunca se borra la fila. `creado_en` es hora de Argentina
    sin zona (`app.fechas.ahora().replace(tzinfo=None)`): SQLite no guarda la zona.
    """

    __tablename__ = "movimientos"
    __table_args__ = (
        sa.CheckConstraint(CHECK_TIPO, name="ck_movimientos_tipo"),
        sa.CheckConstraint(CHECK_SIGNO, name="ck_movimientos_signo"),
        sa.CheckConstraint(CHECK_CLASIFICACION, name="ck_movimientos_clasificacion"),
        sa.Index("ix_movimientos_fecha", "fecha", "id"),
    )

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True, autoincrement=True)
    descripcion: Mapped[str] = mapped_column(sa.Text, nullable=False)
    tipo: Mapped[str] = mapped_column(sa.String(7), nullable=False)
    monto: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    clasificacion: Mapped[str] = mapped_column(sa.String(20), nullable=False)
    fecha: Mapped[date] = mapped_column(sa.Date, nullable=False)
    eliminado: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    creado_en: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
