from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.bootstrap import Container
from src.infrastructure.security.auth import InvalidTokenError, decode_access_token


def get_container(request: Request) -> Container:
    return request.app.state.container


def client_key(request: Request) -> str:
    # Atrás de um proxy reverso, rode o uvicorn com --proxy-headers para que
    # este IP seja o do cliente real e não o do proxy.
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(request: Request, container: Container = Depends(get_container)) -> None:
    result = container.rate_limiter.check(client_key(request))
    if not result.allowed:
        wait = int(result.retry_after) + 1
        raise HTTPException(
            status_code=429,
            detail=f"Limite de perguntas por minuto atingido. Tente novamente em {wait}s.",
            headers={"Retry-After": str(wait)},
        )


_bearer = HTTPBearer(auto_error=False)

async def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer), container: Container = Depends(get_container)) -> dict:
    if not container.settings.AUTH_REQUIRED: return {"id":"development-user","email":"dev@localhost"}
    if not credentials or credentials.scheme.lower()!="bearer":
        raise HTTPException(status_code=401,detail="Autenticação obrigatória.",headers={"WWW-Authenticate":"Bearer"})
    try: uid=decode_access_token(credentials.credentials,container.settings.JWT_SECRET_KEY)
    except InvalidTokenError:
        raise HTTPException(status_code=401,detail="Token inválido ou expirado.",headers={"WWW-Authenticate":"Bearer"})
    user=await container.user_repo.get_by_id(uid) if container.user_repo else None
    if not user: raise HTTPException(status_code=401,detail="Conta não encontrada.")
    return user
