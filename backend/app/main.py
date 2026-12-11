from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.knowledge_base import router as knowledge_base_router
from app.api.tenant import router as tenant_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Nexus AI service API.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(tenant_router)
app.include_router(knowledge_base_router)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"name": "Nexus AI API", "docs": "/docs"}
