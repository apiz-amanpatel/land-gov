from pydantic import BaseModel


class LandUseStat(BaseModel):
    land_use: str
    count: int
    area_hectares: float


class CategoryCount(BaseModel):
    name: str
    count: int


class DashboardSummary(BaseModel):
    parcels: int
    pending_cases: int | None
    documents: int
    runs_by_me: int
    total_area_hectares: float = 0.0
    land_use_breakdown: list[LandUseStat] = []
    dispute_breakdown: list[CategoryCount] = []
    verification_breakdown: list[CategoryCount] = []
