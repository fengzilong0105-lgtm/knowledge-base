import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import advice, audit, auth, health, media, projects, search, sources, tasks, workspaces
from app.api.routes import settings as settings_routes
from app.core.config import get_settings
from app.middleware.https_auth import HttpsAuthMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

settings = get_settings()

app = FastAPI(
    title="Local Knowledge Base API",
    version="0.1.0",
    description="本地多模态知识库 API 服务",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(HttpsAuthMiddleware)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(projects.router)
app.include_router(audit.router)
app.include_router(sources.router)
app.include_router(tasks.router)
app.include_router(search.router)
app.include_router(advice.router)
app.include_router(media.router)
app.include_router(settings_routes.router)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Local Knowledge Base API", "health": "/health"}
