from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.infrastructure.db.base import Base, engine
from app.presentation.api import agents, auth, chat, health, pool
from app.presentation.main_errors import register_exception_handlers
from app.presentation.security_middleware import SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                "ALTER TABLE agents ADD COLUMN IF NOT EXISTS owner_id UUID "
                "REFERENCES users(id) ON DELETE CASCADE"
            )
        )
        await conn.execute(
            text(
                "ALTER TABLE agents ADD COLUMN IF NOT EXISTS execution_mode "
                "VARCHAR(20) NOT NULL DEFAULT 'react'"
            )
        )
        await conn.execute(
            text(
                "ALTER TABLE agents ADD COLUMN IF NOT EXISTS max_steps "
                "INTEGER NOT NULL DEFAULT 4"
            )
        )
        await conn.execute(
            text(
                "ALTER TABLE agents ADD COLUMN IF NOT EXISTS require_approval "
                "BOOLEAN NOT NULL DEFAULT FALSE"
            )
        )
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(agents.router)
    app.include_router(chat.router)
    app.include_router(pool.router)
    return app


app = create_app()
