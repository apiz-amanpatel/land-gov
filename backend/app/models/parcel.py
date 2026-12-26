from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class LandParcel(Base):
    __tablename__ = "land_parcels"
    __table_args__ = (
        CheckConstraint("ulpin ~ '^[0-9]{14}$'", name="land_parcels_ulpin_check"),
        CheckConstraint("area_hectares > 0", name="land_parcels_area_check"),
        CheckConstraint("owner_count >= 0", name="land_parcels_owner_count_check"),
        CheckConstraint("dist_infra_km >= 0", name="land_parcels_dist_infra_check"),
        CheckConstraint(
            "canal_irrigation BETWEEN 0 AND 1", name="land_parcels_canal_check"
        ),
        CheckConstraint("ST_IsValid(geometry)", name="land_parcels_geom_valid_check"),
    )

    parcel_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("uuid_generate_v4()"),
    )
    ulpin: Mapped[str] = mapped_column(String(14), nullable=False, unique=True)
    label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    state_code: Mapped[str] = mapped_column(String(10), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    village: Mapped[str] = mapped_column(String(100), nullable=False)
    survey_number: Mapped[str] = mapped_column(String(50), nullable=False)
    land_use: Mapped[str] = mapped_column(String(30), nullable=False)
    area_hectares: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    owner_count: Mapped[int] = mapped_column(Integer, nullable=False)
    cadastral_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    ndvi_degradation: Mapped[float | None] = mapped_column(Double, nullable=True)
    dist_infra_km: Mapped[float | None] = mapped_column(Double, nullable=True)
    circle_rate_var_pct: Mapped[float | None] = mapped_column(Double, nullable=True)
    canal_irrigation: Mapped[float | None] = mapped_column(Double, nullable=True)
    geometry: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326), nullable=False
    )
    centroid: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326),
        Computed("ST_Centroid(geometry)", persisted=True),
        nullable=True,
    )
    dispute_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    court_cases: Mapped[list["CourtCase"]] = relationship(
        "CourtCase", back_populates="parcel", cascade="all, delete-orphan"
    )


class CourtCase(Base):
    __tablename__ = "court_cases"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'DISPOSED')", name="court_cases_status_check"
        ),
    )

    case_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("uuid_generate_v4()"),
    )
    parcel_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("land_parcels.parcel_id", ondelete="CASCADE"),
        nullable=False,
    )
    case_number: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    court_name: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    filing_date: Mapped[date] = mapped_column(Date, nullable=False)

    parcel: Mapped[LandParcel] = relationship("LandParcel", back_populates="court_cases")
