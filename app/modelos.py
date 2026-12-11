"""Modelos ORM.

El esquema real lo crea la migración `alembic/versions/0001_crear_movimientos.py`; las restricciones
se declaran también acá, con los mismos nombres, para que el modelo describa la tabla que existe.
Ningún cambio de esquema se hace con `create_all`: va en una migración nueva.
"""

from collections.abc import Iterable
from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.dominio import CLASIFICACIONES_POR_TIPO, TIPOS


def _literal_sql(valor: str) -> str:
    """`valor` como literal de texto SQL, con las comillas simples duplicadas."""
    return "'" + valor.replace("'", "''") + "'"


def _lista_sql(valores: Iterable[str]) -> str:
    return "(" + ",".join(_literal_sql(valor) for valor in valores) + ")"


# Las mismas expresiones que la migración 0001 (segunda defensa de FR-04, después del servicio).
# Tipo y clasificación se arman desde `app.dominio`, así que el SQL sale idéntico al de la
# migración mientras el dominio no cambie; si cambia, `test_modelo_coincide_con_migracion` falla
# hasta que una migración nueva lleve la base al mismo vocabulario.
CHECK_TIPO = f"tipo IN {_lista_sql(TIPOS)}"
CHECK_SIGNO = "(tipo = 'Egreso' AND monto <= 0) OR (tipo = 'Ingreso' AND monto >= 0)"
CHECK_CLASIFICACION = " OR ".join(
    f"(tipo = {_literal_sql(tipo)} AND clasificacion IN {_lista_sql(clasificaciones)})"
    for tipo, clasificaciones in CLASIFICACIONES_POR_TIPO.items()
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
