"""SQLAlchemy models for the staging schema.

Staging tables store raw JSONB from external sources. No type coercion
or normalization happens here - that is dbt's job in the market layer.
Dagster writes to these tables, dbt reads from them.
"""

import datetime
import uuid
from typing import Any

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.sqlalchemy.base import Base


class RawCMESettlement(Base):
    __tablename__ = "raw_cme_settlements"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="cme_datamine")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RawUSDADairy(Base):
    __tablename__ = "raw_usda_dairy"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="usda_nass")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RawFREDRates(Base):
    __tablename__ = "raw_fred_rates"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="fred")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RawUSDAColdStorage(Base):
    __tablename__ = "raw_usda_cold_storage"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="usda_nass")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RawUSDANdpsr(Base):
    __tablename__ = "raw_usda_ndpsr"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="usda_nass")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RawEIAEnergy(Base):
    __tablename__ = "raw_eia_energy"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="eia")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RawCFTCCot(Base):
    __tablename__ = "raw_cftc_cot"
    __table_args__ = {"schema": "staging"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False, server_default="cftc")
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
