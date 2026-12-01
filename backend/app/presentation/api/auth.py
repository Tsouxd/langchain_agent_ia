from fastapi import APIRouter, Depends, status

from app.application.dtos.auth_dto import AuthResultDTO, LoginUserDTO, RegisterUserDTO
from app.application.use_cases.auth_use_cases import AuthUseCase
from app.domain.entities.user import User
from app.presentation.dependencies import get_auth_use_case, get_current_user, rate_limit_auth
from app.presentation.schemas.auth_schema import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _to_auth_response(result: AuthResultDTO) -> AuthResponse:
    return AuthResponse(
        access_token=result.access_token,
        token_type=result.token_type,
        user=_to_user_response(result.user),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth)],
)
async def register(
    payload: RegisterRequest,
    use_case: AuthUseCase = Depends(get_auth_use_case),
) -> AuthResponse:
    result = await use_case.register(
        RegisterUserDTO(
            email=payload.email,
            username=payload.username,
            password=payload.password,
        )
    )
    return _to_auth_response(result)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit_auth)],
)
async def login(
    payload: LoginRequest,
    use_case: AuthUseCase = Depends(get_auth_use_case),
) -> AuthResponse:
    result = await use_case.login(
        LoginUserDTO(
            identifier=payload.identifier,
            password=payload.password,
        )
    )
    return _to_auth_response(result)


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return _to_user_response(current_user)


@router.post("/logout")
async def logout(_: User = Depends(get_current_user)) -> dict[str, str]:
    return {"detail": "Logged out"}
