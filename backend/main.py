
import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Mount

from backend.core.config import APP_NAME, APP_VERSION
from backend.database.seed import initialize_database
from backend.api.routes import router as food_router
from backend.api.auth_routes import router as auth_router
from backend.api.order_routes import router as order_router
from backend.api.agent_routes import router as agent_router
from backend.mcp_server.server import mcp, mcp_http_app


# Frontend directory
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()

    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=(
        "AI-powered food discovery and ordering through "
        "authenticated REST APIs and Model Context Protocol."
    ),
    lifespan=lifespan
)


# CORS configuration
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        (
            "http://127.0.0.1:5500,"
            "http://localhost:5500,"
            "http://127.0.0.1:5501,"
            "http://localhost:5501"
        )
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"]
)


# API routers
app.include_router(food_router)
app.include_router(auth_router)
app.include_router(order_router)
app.include_router(agent_router)


# MCP endpoint
app.router.routes.append(
    Mount("/mcp", app=mcp_http_app)
)


# Website homepage
@app.get("/", include_in_schema=False)
def home():
    index_file = FRONTEND_DIR / "index.html"

    if not index_file.is_file():
        return {
            "name": APP_NAME,
            "version": APP_VERSION,
            "status": "online",
            "error": "Frontend index.html not found."
        }

    return FileResponse(index_file)


# Health check
@app.get("/health")
def health():
    return {
        "status": "healthy",
        "mcp": "enabled",
        "agent": "enabled",
        "frontend": FRONTEND_DIR.is_dir()
    }


# Serve frontend assets and other static files.
# Keep this mount LAST so it cannot intercept API routes.
app.mount(
    "/",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend"
)
