from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.domain.exceptions import (
    AgentNotFoundError,
    AuthenticationError,
    AuthorizationError,
    InvalidAgentConfigError,
    InvalidUserConfigError,
    NoAvailableKeyError,
    RateLimitExceededError,
    SessionNotFoundError,
    UserAlreadyExistsError,
)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach domain-exception to HTTP-status mappers on a FastAPI app."""

    @app.exception_handler(AgentNotFoundError)
    @app.exception_handler(SessionNotFoundError)
    async def not_found_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(InvalidAgentConfigError)
    @app.exception_handler(InvalidUserConfigError)
    async def bad_request_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": str(exc)})

    @app.exception_handler(AuthenticationError)
    async def unauthorized_handler(_: Request, exc: AuthenticationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": str(exc)},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(AuthorizationError)
    async def forbidden_handler(_: Request, exc: AuthorizationError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"detail": str(exc)})

    @app.exception_handler(UserAlreadyExistsError)
    async def conflict_handler(_: Request, exc: UserAlreadyExistsError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.exception_handler(RateLimitExceededError)
    async def rate_limit_handler(_: Request, exc: RateLimitExceededError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": str(exc)},
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )

    @app.exception_handler(NoAvailableKeyError)
    async def unavailable_handler(_: Request, exc: NoAvailableKeyError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": str(exc)}
        )
