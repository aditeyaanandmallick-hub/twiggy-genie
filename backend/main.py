from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Mount

from backend.core.config import APP_NAME, APP_VERSION
from backend.database.seed import initialize_database
from backend.api.routes import router as food_router
from backend.api.auth_routes import router as auth_router
from backend.api.order_routes import router as order_router
from backend.api.agent_routes import router as agent_router
from backend.mcp_server.server import mcp, mcp_http_app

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"]
)

app.include_router(food_router)
app.include_router(auth_router)
app.include_router(order_router)
app.include_router(agent_router)

app.router.routes.append(
    Mount("/mcp", app=mcp_http_app)
)

@app.get("/")
def home():
    return {
        "name": APP_NAME,
        "version": APP_VERSION,
        "status": "online",
        "mcp_endpoint": "/mcp/",
        "agent_endpoint": "/api/agent/chat"
    }

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "mcp": "enabled",
        "agent": "enabled"
    }