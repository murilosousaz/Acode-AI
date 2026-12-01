from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError
from src.bootstrap import Container
from src.infrastructure.security.auth import create_access_token, hash_password, verify_password
from src.presentation.api.deps import enforce_rate_limit, get_container, get_current_user
from src.presentation.api.schemas import LoginRequest, RegisterRequest, TokenOut, UserOut
router=APIRouter(prefix="/auth",tags=["authentication"])
@router.get("/status")
async def auth_status(container:Container=Depends(get_container))->dict: return {"required":container.settings.AUTH_REQUIRED}
def issue_token(user:dict,c:Container)->TokenOut:
    mins=c.settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    return TokenOut(access_token=create_access_token(user["id"],c.settings.JWT_SECRET_KEY,mins),expires_in=mins*60,user=UserOut(id=user["id"],email=user["email"]))
@router.post("/register",response_model=TokenOut,status_code=status.HTTP_201_CREATED,dependencies=[Depends(enforce_rate_limit)])
async def register(body:RegisterRequest,c:Container=Depends(get_container))->TokenOut:
    if not c.settings.AUTH_REQUIRED or not c.user_repo: raise HTTPException(404,detail="Cadastro indisponível.")
    if len(body.password)<c.settings.PASSWORD_MIN_LENGTH: raise HTTPException(422,detail=f"A senha deve ter ao menos {c.settings.PASSWORD_MIN_LENGTH} caracteres.")
    try: user=await c.user_repo.create(body.email,hash_password(body.password))
    except DuplicateKeyError: raise HTTPException(409,detail="Já existe uma conta com este e-mail.")
    return issue_token(user,c)
@router.post("/login",response_model=TokenOut,dependencies=[Depends(enforce_rate_limit)])
async def login(body:LoginRequest,c:Container=Depends(get_container))->TokenOut:
    if not c.settings.AUTH_REQUIRED or not c.user_repo: raise HTTPException(404,detail="Login indisponível.")
    user=await c.user_repo.get_by_email(body.email)
    if not user or not verify_password(body.password,user["password_hash"]): raise HTTPException(401,detail="E-mail ou senha incorretos.")
    return issue_token(user,c)
@router.get("/me",response_model=UserOut)
async def me(user:dict=Depends(get_current_user))->UserOut: return UserOut(id=user["id"],email=user["email"])
