from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.fields import router as fields_router
from app.api.admin import router as admin_router
from app.api.analysis_tools import router as analysis_tools_router
from app.api.analytics import router as analytics_router
from app.api.assistant import router as assistant_router
from app.api.auth import router as auth_router
from app.api.cadastral_import import router as cadastral_import_router
from app.api.dashboard import router as dashboard_router
from app.api.data_hub import router as data_hub_router
from app.api.datasets import router as datasets_router
from app.api.documents import router as documents_router
from app.api.dossier_policy import router as dossier_policy_router
from app.api.health import router as health_router
from app.api.innovation import router as innovation_router
from app.api.land_records import router as land_records_router
from app.api.layers import router as layers_router
from app.api.model_cards_and_aliases import router as model_cards_and_aliases_router
from app.api.models_ml import router as models_ml_router
from app.api.models_audited import router as models_audited_router
from app.api.notifications import router as notifications_router
from app.api.parcels import router as parcels_router
from app.api.parcels_history import router as parcels_history_router
from app.api.platform_apis import router as platform_apis_router
from app.api.projects import router as projects_router
from app.api.proximity import router as proximity_router
from app.api.public_portal import router as public_portal_router
from app.api.reports import router as reports_router
from app.api.scenarios import router as scenarios_router
from app.api.search import router as search_router
from app.api.simulations import router as simulations_router
from app.api.spatial import router as spatial_router
from app.api.spatial_io import router as spatial_io_router
from app.api.stats import router as stats_router
from app.api.workspace_comments import router as workspace_comments_router
from app.api.workspaces import router as workspaces_router
from app.core.config import settings

app = FastAPI(
    title="National Digital Platform for Land Governance API (Indore District)",
    version="1.9.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    return response


app.include_router(health_router)
app.include_router(fields_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(analysis_tools_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(cadastral_import_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(data_hub_router, prefix="/api/v1")
app.include_router(datasets_router, prefix="/api/v1")
app.include_router(documents_router, prefix="/api/v1")
app.include_router(dossier_policy_router, prefix="/api/v1")
app.include_router(innovation_router, prefix="/api/v1")
app.include_router(land_records_router, prefix="/api/v1")
app.include_router(layers_router, prefix="/api/v1")
app.include_router(model_cards_and_aliases_router, prefix="/api/v1")
app.include_router(models_ml_router, prefix="/api/v1")
app.include_router(models_audited_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(parcels_router, prefix="/api/v1")
app.include_router(parcels_history_router, prefix="/api/v1")
app.include_router(platform_apis_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(proximity_router, prefix="/api/v1")
app.include_router(public_portal_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")
app.include_router(scenarios_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")
app.include_router(simulations_router, prefix="/api/v1")
app.include_router(spatial_router, prefix="/api/v1")
app.include_router(spatial_io_router, prefix="/api/v1")
app.include_router(stats_router, prefix="/api/v1")
app.include_router(workspace_comments_router, prefix="/api/v1")
app.include_router(workspaces_router, prefix="/api/v1")
