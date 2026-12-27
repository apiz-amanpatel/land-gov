"""Phase 7: Scoped API Keys, Redis Rate Limiting, Role-Masked GeoJSON Export & OGC API - Features."""

import hashlib
import json
import secrets
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import jwt
import redis
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import decode_access_token
from app.models.user import User

router = APIRouter(tags=["platform-apis"])

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}
ALLOWED_SCOPES = ("read:parcels", "export:geojson", "read:ogc")


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    scopes: list[str] = Field(default=["read:parcels", "export:geojson", "read:ogc"])
    rate_limit_per_min: int = Field(default=60, ge=5, le=1000)

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, scopes: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(s.strip() for s in scopes if s.strip()))
        if not cleaned:
            raise ValueError("At least one scope is required.")
        invalid = [s for s in cleaned if s not in ALLOWED_SCOPES]
        if invalid:
            raise ValueError(
                f"Invalid scopes: {', '.join(invalid)}. Allowed: {', '.join(ALLOWED_SCOPES)}"
            )
        return cleaned


def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _get_redis_client() -> redis.Redis | None:
    try:
        return redis.Redis.from_url(settings.redis_url, decode_responses=True)
    except Exception:
        return None


def _check_and_increment_api_key_rate_limit(
    key_id: str, limit_per_min: int
) -> tuple[bool, int, int]:
    """Increment per-key fixed-minute counter in Redis.

    Returns (allowed, remaining, retry_after_seconds). Degrades open if Redis is unavailable.
    """
    r = _get_redis_client()
    if r is None:
        return True, limit_per_min, 0
    try:
        bucket = int(datetime.now(timezone.utc).timestamp() // 60)
        redis_key = f"rl:apikey:{key_id}:{bucket}"
        pipe = r.pipeline()
        pipe.incr(redis_key)
        pipe.expire(redis_key, 120)
        count, _ = pipe.execute()
        count_int = int(count)
        remaining = max(0, limit_per_min - count_int)
        if count_int > limit_per_min:
            retry_after = 60 - int(datetime.now(timezone.utc).timestamp() % 60)
            return False, 0, max(1, retry_after)
        return True, remaining, 0
    except Exception:
        return True, limit_per_min, 0


async def resolve_principal_with_scope(
    required_scope: str,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, dict[str, Any]]:
    """Authenticate via either scoped X-API-Key (with Redis rate limiting) or Bearer JWT."""
    if x_api_key:
        raw_key = x_api_key.strip()
        key_hash = _hash_api_key(raw_key)
        row = (
            await db.execute(
                text(
                    """
                    SELECT key_id::text AS key_id, user_id::text AS user_id,
                           scopes, rate_limit_per_min, is_active
                    FROM api_keys
                    WHERE key_hash = :kh
                    """
                ),
                {"kh": key_hash},
            )
        ).mappings().first()
        if not row or not row["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked API key.",
            )

        scopes = list(row["scopes"] or [])
        if required_scope not in scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"API key is missing required scope: {required_scope}",
            )

        limit_per_min = int(row["rate_limit_per_min"])
        allowed, remaining, retry_after = _check_and_increment_api_key_rate_limit(
            row["key_id"], limit_per_min
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="API key rate limit exceeded. Try again shortly.",
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit_per_min),
                    "X-RateLimit-Remaining": "0",
                },
            )

        user_res = await db.execute(
            select(User).where(User.user_id == UUID(row["user_id"]))
        )
        user = user_res.scalar_one_or_none()
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key owner account is inactive or missing.",
            )

        await db.execute(
            text(
                "UPDATE api_keys SET last_used_at = now() WHERE key_id = CAST(:kid AS uuid)"
            ),
            {"kid": row["key_id"]},
        )
        await db.commit()
        return user, {
            "X-RateLimit-Limit": str(limit_per_min),
            "X-RateLimit-Remaining": str(remaining),
            "X-Auth-Method": "api_key",
        }

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        try:
            payload = decode_access_token(token)
            sub = payload.get("sub")
            if not sub:
                raise ValueError("Missing subject")
            user_id = UUID(sub)
        except (jwt.PyJWTError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user_res = await db.execute(select(User).where(User.user_id == user_id))
        user = user_res.scalar_one_or_none()
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user, {"X-Auth-Method": "bearer"}

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Provide a Bearer token or valid X-API-Key header.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get("/api-keys")
async def list_api_keys(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT key_id::text AS key_id, name, key_prefix, scopes,
                       rate_limit_per_min, is_active, last_used_at, created_at
                FROM api_keys
                WHERE user_id = CAST(:uid AS uuid)
                ORDER BY created_at DESC
                """
            ),
            {"uid": str(current_user.user_id)},
        )
    ).mappings().all()

    return {
        "allowed_scopes": list(ALLOWED_SCOPES),
        "keys": [
            {
                **dict(r),
                "last_used_at": r["last_used_at"].isoformat() if r["last_used_at"] else None,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ],
    }


@router.post("/api-keys", status_code=201)
async def create_api_key(
    payload: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    raw_secret = f"lg_live_{secrets.token_urlsafe(24)}"
    prefix = raw_secret[:14]
    key_hash = _hash_api_key(raw_secret)

    row = (
        await db.execute(
            text(
                """
                INSERT INTO api_keys (user_id, name, key_prefix, key_hash, scopes, rate_limit_per_min)
                VALUES (CAST(:uid AS uuid), :name, :pfx, :h, :scopes, :rl)
                RETURNING key_id::text AS key_id, name, key_prefix, scopes, rate_limit_per_min, created_at
                """
            ),
            {
                "uid": str(current_user.user_id),
                "name": payload.name.strip(),
                "pfx": prefix,
                "h": key_hash,
                "scopes": payload.scopes,
                "rl": payload.rate_limit_per_min,
            },
        )
    ).mappings().first()

    await log_audit(
        db,
        action="API_KEY_CREATE",
        user_id=current_user.user_id,
        entity="api_keys",
        entity_id=row["key_id"],
        details={
            "name": payload.name.strip(),
            "scopes": payload.scopes,
            "rate_limit_per_min": payload.rate_limit_per_min,
        },
    )
    await db.commit()

    return {
        "key_id": row["key_id"],
        "name": row["name"],
        "key_prefix": row["key_prefix"],
        "secret_key": raw_secret,  # Shown once at creation
        "scopes": list(row["scopes"]),
        "rate_limit_per_min": row["rate_limit_per_min"],
        "warning": "Store this secret key securely; it will not be shown again.",
    }


@router.delete("/api-keys/{key_id}")
async def revoke_api_key(
    key_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = await db.execute(
        text(
            """
            UPDATE api_keys SET is_active = FALSE
            WHERE key_id::text = :kid AND user_id = CAST(:uid AS uuid)
            """
        ),
        {"kid": key_id, "uid": str(current_user.user_id)},
    )
    if not res.rowcount:
        raise HTTPException(status_code=404, detail="API key not found.")

    await log_audit(
        db,
        action="API_KEY_REVOKE",
        user_id=current_user.user_id,
        entity="api_keys",
        entity_id=key_id,
        details={"revoked_by": current_user.email},
    )
    await db.commit()
    return {"revoked": True, "key_id": key_id}


def _parse_bbox(bbox: str | None) -> tuple[float, float, float, float] | None:
    if not bbox:
        return None
    parts = [p.strip() for p in bbox.split(",")]
    if len(parts) != 4:
        raise HTTPException(
            status_code=400, detail="bbox must be minx,miny,maxx,maxy (EPSG:4326)"
        )
    try:
        minx, miny, maxx, maxy = (float(p) for p in parts)
    except ValueError:
        raise HTTPException(status_code=400, detail="bbox values must be numeric")
    if minx >= maxx or miny >= maxy:
        raise HTTPException(status_code=400, detail="Invalid bbox bounds")
    return minx, miny, maxx, maxy


def _serialize_parcel_feature(r: Any, masked: bool, include_verified: bool = True) -> dict[str, Any]:
    props: dict[str, Any] = {
        "ulpin": "" if str(r["ulpin"]).startswith("UNKN-") else r["ulpin"],
        "village": r["village"],
        "khasra_number": r["khasra_number"],
        "district": "Indore",
        "land_use": r["land_use"],
        "area_hectares": float(r["area_hectares"]),
        "badge": "DEMO" if r["is_demo"] else "REAL",
    }
    if include_verified:
        props["cadastral_verified"] = bool(r["cadastral_verified"])
    if masked:
        props["cases_masked"] = True
        props["mask_reason"] = "hidden for your role"
    else:
        props["cases_masked"] = False
        props["pending_cases"] = int(r["pending_cases"] or 0)
    return {
        "type": "Feature",
        "geometry": json.loads(r["geom_json"]),
        "properties": props,
    }


@router.get("/exports/parcels.geojson")
async def export_role_masked_geojson(
    village: str | None = Query(default=None),
    bbox: str | None = Query(default=None),
    limit: int = Query(default=250, ge=1, le=1000),
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
):
    current_user, rl_headers = await resolve_principal_with_scope(
        "export:geojson", authorization=authorization, x_api_key=x_api_key, db=db
    )
    where_clauses: list[str] = []
    params: dict[str, Any] = {"limit": limit}
    if village:
        where_clauses.append("LOWER(lp.village) LIKE LOWER(:v)")
        params["v"] = f"%{village.strip()}%"
    parsed_bbox = _parse_bbox(bbox)
    if parsed_bbox:
        minx, miny, maxx, maxy = parsed_bbox
        where_clauses.append(
            "lp.geometry && ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326)"
        )
        params.update({"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy})
    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    lp.ulpin, lp.village, COALESCE(lp.khasra_number, lp.survey_number) AS khasra_number,
                    lp.land_use, lp.area_hectares, lp.cadastral_verified,
                    COALESCE(lp.is_demo, TRUE) AS is_demo,
                    ST_AsGeoJSON(lp.geometry) AS geom_json,
                    (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                FROM land_parcels lp
                {where_sql}
                ORDER BY lp.ulpin
                LIMIT :limit
                """
            ),
            params,
        )
    ).mappings().all()

    masked = current_user.role in MASKED_ROLES
    features = [_serialize_parcel_feature(r, masked=masked, include_verified=True) for r in rows]

    headers = {
        "Content-Disposition": 'attachment; filename="indore_parcels_masked.geojson"',
        **rl_headers,
    }
    return JSONResponse(
        content={"type": "FeatureCollection", "features": features},
        headers=headers,
    )


# OGC API - Features compatible endpoints (Indore District)
@router.get("/ogc/collections")
async def ogc_collections(
    request: Request,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
):
    _current_user, rl_headers = await resolve_principal_with_scope(
        "read:ogc", authorization=authorization, x_api_key=x_api_key, db=db
    )
    base = str(request.base_url).rstrip("/")
    return JSONResponse(
        content={
            "collections": [
                {
                    "id": "indore_parcels",
                    "title": "Indore District Land Parcels (Role-Masked)",
                    "itemType": "feature",
                    "crs": ["http://www.opengis.net/def/crs/OGC/1.3/CRS84"],
                    "extent": {
                        "spatial": {"bbox": [[75.55, 22.45, 76.15, 22.95]]},
                    },
                    "links": [
                        {
                            "rel": "items",
                            "type": "application/geo+json",
                            "href": f"{base}/api/v1/ogc/collections/indore_parcels/items",
                        }
                    ],
                },
                {
                    "id": "indore_pilot_sites",
                    "title": "Indore Innovation Pilot Sites",
                    "itemType": "feature",
                    "crs": ["http://www.opengis.net/def/crs/OGC/1.3/CRS84"],
                    "links": [
                        {
                            "rel": "items",
                            "type": "application/geo+json",
                            "href": f"{base}/api/v1/innovation/pilots/geojson",
                        }
                    ],
                },
            ]
        },
        headers=rl_headers,
    )


@router.get("/ogc/collections/indore_parcels/items")
async def ogc_parcel_items(
    village: str | None = Query(default=None),
    bbox: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
):
    current_user, rl_headers = await resolve_principal_with_scope(
        "read:ogc", authorization=authorization, x_api_key=x_api_key, db=db
    )
    where_clauses: list[str] = []
    params: dict[str, Any] = {"limit": limit}
    if village:
        where_clauses.append("LOWER(lp.village) LIKE LOWER(:v)")
        params["v"] = f"%{village.strip()}%"
    parsed_bbox = _parse_bbox(bbox)
    if parsed_bbox:
        minx, miny, maxx, maxy = parsed_bbox
        where_clauses.append(
            "lp.geometry && ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326)"
        )
        params.update({"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy})
    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    lp.ulpin, lp.village, COALESCE(lp.khasra_number, lp.survey_number) AS khasra_number,
                    lp.land_use, lp.area_hectares, lp.cadastral_verified,
                    COALESCE(lp.is_demo, TRUE) AS is_demo,
                    ST_AsGeoJSON(lp.geometry) AS geom_json,
                    (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                FROM land_parcels lp
                {where_sql}
                ORDER BY lp.ulpin
                LIMIT :limit
                """
            ),
            params,
        )
    ).mappings().all()

    masked = current_user.role in MASKED_ROLES
    features = [_serialize_parcel_feature(r, masked=masked, include_verified=False) for r in rows]

    return JSONResponse(
        content={
            "type": "FeatureCollection",
            "numberReturned": len(features),
            "timeStamp": datetime.now(timezone.utc).isoformat(),
            "features": features,
        },
        headers=rl_headers,
    )
