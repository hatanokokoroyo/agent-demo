from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.settings import Settings, get_settings
from app.db import create_engine, create_session_maker, initialize_database
from app.services.agent_orchestrator import AgentOrchestrator
from app.services.approval_service import ApprovalService
from app.services.command_executor import CommandExecutor
from app.services.deepseek_service import DeepSeekService
from app.services.tool_registry import build_default_tool_registry
from app.websocket.manager import WebSocketHub
from app.websocket.routes import router as websocket_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    engine = create_engine(app_settings.database_url)
    session_maker = create_session_maker(engine)
    websocket_hub = WebSocketHub()
    approval_service = ApprovalService(session_maker)
    command_executor = CommandExecutor(session_maker, app_settings)
    tool_registry = build_default_tool_registry(command_executor)
    deepseek_service = DeepSeekService(app_settings)
    agent_orchestrator = AgentOrchestrator(
        session_maker=session_maker,
        deepseek_service=deepseek_service,
        tool_registry=tool_registry,
        approval_service=approval_service,
        websocket_hub=websocket_hub,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = app_settings
        app.state.engine = engine
        app.state.session_maker = session_maker
        app.state.websocket_hub = websocket_hub
        app.state.approval_service = approval_service
        app.state.command_executor = command_executor
        app.state.tool_registry = tool_registry
        app.state.deepseek_service = deepseek_service
        app.state.agent_orchestrator = agent_orchestrator

        await initialize_database(engine, app_settings.database_url)

        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title=app_settings.app_name, lifespan=lifespan)
    if app_settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=app_settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.include_router(api_router, prefix=app_settings.api_prefix)
    app.include_router(websocket_router)
    return app


app = create_app()
