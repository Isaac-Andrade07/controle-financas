from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import Db, UsuarioAtual
from ..models import Categoria, Usuario
from ..regras import CATEGORIAS_PADRAO
from ..schemas import RegistroIn, TokenOut, UsuarioOut
from ..security import HASH_FALSO, conferir_senha, criar_token, gerar_hash, limite_login

router = APIRouter(prefix="/api/auth", tags=["Conta"])


def resposta_token(usuario: Usuario) -> TokenOut:
    return TokenOut(access_token=criar_token(usuario.id), usuario=UsuarioOut.model_validate(usuario))


@router.post("/registrar", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def registrar(dados: RegistroIn, db: Db) -> TokenOut:
    """Cria a conta com as categorias padrão e já devolve o token de acesso."""
    usuario = Usuario(nome=dados.nome, email=dados.email, senha_hash=gerar_hash(dados.senha))
    usuario.categorias = [Categoria(nome=n, tipo=t, cor=c) for n, t, c in CATEGORIAS_PADRAO]
    db.add(usuario)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma conta com este e-mail.") from None
    db.refresh(usuario)
    return resposta_token(usuario)


@router.post("/login", response_model=TokenOut)
def login(request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()], db: Db) -> TokenOut:
    """Login com e-mail (campo `username`) e senha, no formato padrão OAuth2."""
    email = form.username.strip().lower()
    ip = request.client.host if request.client else "?"
    chaves = (f"email:{email}", f"ip:{ip}")
    if any(limite_login.bloqueado(c) for c in chaves):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas erradas. Aguarde alguns minutos e tente de novo."
        )
    usuario = db.scalar(select(Usuario).where(Usuario.email == email))
    # Confere a senha mesmo quando o e-mail não existe, para o tempo de resposta não revelar quem tem conta.
    ok = conferir_senha(form.password, usuario.senha_hash if usuario else HASH_FALSO)
    if not usuario or not ok:
        for c in chaves:
            limite_login.registrar_falha(c)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    limite_login.limpar(f"email:{email}")
    return resposta_token(usuario)


@router.get("/eu", response_model=UsuarioOut)
def eu(usuario: UsuarioAtual) -> Usuario:
    return usuario
