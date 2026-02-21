"""SQLAlchemy models for reference tables.

Reference tables store configuration data like commodity specifications.
Managed by Alembic migrations, read by dbt, Dagster and the API.
"""

from sqlalchemy import Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models.sqlalchemy.base import Base


class CommoditySpecRow(Base):
    """Commodity specification reference table.

    Each row defines a futures contract's properties. Adding a new
    commodity to the engine means inserting a row here.
    """

    __tablename__ = "commodity_specs"

    symbol: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    asset_class: Mapped[str] = mapped_column(String(50), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False)
    contract_size: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    price_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    tick_size: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False)
    contract_months: Mapped[int] = mapped_column(Integer, nullable=False)
    settlement_type: Mapped[str] = mapped_column(String(20), nullable=False)
