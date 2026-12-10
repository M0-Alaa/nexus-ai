from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.database import check_database_connection

router = APIRouter(prefix="/api/v1/health", tags=["health"])


class HealthStatus(BaseModel):
    status: str


@router.get("/live", response_model=HealthStatus)
def liveness() -> HealthStatus:
    return HealthStatus(status="alive")


@router.get("/ready", response_model=HealthStatus)
def readiness() -> HealthStatus:
    if not check_database_connection():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "not_ready", "dependency": "database"},
        )
    return HealthStatus(status="ready")
