from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class GeoJSONPolygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[list[list[float]]] = Field(min_length=1)


class ParcelCreateProperties(BaseModel):
    ulpin: str = Field(pattern=r"^[0-9]{14}$")
    label: str | None = Field(default=None, max_length=20)
    state_code: str = Field(min_length=1, max_length=10)
    district: str = Field(min_length=1, max_length=100)
    village: str = Field(min_length=1, max_length=100)
    survey_number: str = Field(min_length=1, max_length=50)
    land_use: str = Field(min_length=1, max_length=30)
    area_hectares: float = Field(gt=0)
    owner_count: int = Field(ge=0)
    cadastral_verified: bool = False
    ndvi_degradation: float | None = None
    dist_infra_km: float | None = Field(default=None, ge=0)
    circle_rate_var_pct: float | None = None
    canal_irrigation: float | None = Field(default=None, ge=0, le=1)


class ParcelCreateFeature(BaseModel):
    type: Literal["Feature"]
    geometry: dict[str, Any]
    properties: ParcelCreateProperties

    @field_validator("geometry")
    @classmethod
    def check_geometry_dict(cls, v: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(v, dict) or "type" not in v or "coordinates" not in v:
            raise ValueError("Geometry must be a GeoJSON object with 'type' and 'coordinates'")
        return v


class CourtCaseBrief(BaseModel):
    case_number: str
    status: str


class ParcelFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any]


class ParcelFeatureCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[ParcelFeature]
