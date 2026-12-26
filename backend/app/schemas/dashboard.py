from pydantic import BaseModel


class DashboardSummary(BaseModel):
    parcels: int
    pending_cases: int | None
    documents: int
    runs_by_me: int
