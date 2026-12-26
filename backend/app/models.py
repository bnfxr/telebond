from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .timeutils import utcnow


class Country(Base):
    __tablename__ = "countries"

    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")

    bonds: Mapped[list["Bond"]] = relationship(back_populates="country")


class Bond(Base):
    __tablename__ = "bonds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    isin: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    country_code: Mapped[str] = mapped_column(
        ForeignKey("countries.code"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    coupon: Mapped[float] = mapped_column(Float, nullable=False)
    maturity_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    is_benchmark: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow
    )

    country: Mapped[Country] = relationship(back_populates="bonds")
    quotes: Mapped[list["BondQuote"]] = relationship(
        back_populates="bond", cascade="all, delete-orphan"
    )


class BondQuote(Base):
    __tablename__ = "bond_quotes"
    __table_args__ = (
        UniqueConstraint("bond_id", "quote_date", name="uq_bond_quote_date"),
        Index("ix_bond_quotes_bond_date", "bond_id", "quote_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bond_id: Mapped[int] = mapped_column(ForeignKey("bonds.id"), nullable=False)
    quote_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    clean_price: Mapped[float] = mapped_column(Float, nullable=False)
    dirty_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    ytm: Mapped[float] = mapped_column(Float, nullable=False)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="fixtures")

    bond: Mapped[Bond] = relationship(back_populates="quotes")


class CurvePoint(Base):
    __tablename__ = "curve_points"
    __table_args__ = (
        UniqueConstraint(
            "country_code", "curve_date", "tenor_months", "source", name="uq_curve_point"
        ),
        Index("ix_curve_points_country_date", "country_code", "curve_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    country_code: Mapped[str] = mapped_column(
        ForeignKey("countries.code"), index=True, nullable=False
    )
    curve_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    tenor_months: Mapped[int] = mapped_column(Integer, nullable=False)
    ytm: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="fixtures")


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")
    rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
