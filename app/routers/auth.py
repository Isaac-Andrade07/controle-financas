from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..config import get_settings
from ..deps import Db, UsuarioAtual
from ..models import Categoria, Usuario
from ..regras import CATEGORIAS_PADRAO
from ..schemas import RegistroIn, TokenOut, UsuarioOut
from ..security import (
    HASH_FALSO,
    conferir_senha,
    criar_token,
    erro_429,
    exigir_dentro_do_limite,
    gerar_hash,
    ip_cliente,
    limitador,
)

router = APIRouter(prefix="/api/auth", tags=["Conta"])


def resposta_token(usuario: Usuario) -> TokenOut:
    return TokenOut(
        access_token=criar_token(usuario.id, usuario.token_versao), usuario=UsuarioOut.model_validate(usuario)
    )


@router.post("/registrar", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def registrar(request: Request, dados: RegistroIn, db: Db) -> TokenOut:
    """Cria a conta com as categorias padrão e já devolve o token de acesso."""
    s = get_settings()
    exigir_dentro_do_limite(
        f"cadastro:{ip_cliente(request)}",
        s.cadastros_por_ip_hora,
        60,
        "Muitos cadastros a partir desta rede. Tente novamente mais tarde.",
    )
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
    s = get_settings()
    email = form.username.strip().lower()[:254]
    chaves = (f"login-email:{email}", f"login-ip:{ip_cliente(request)}")
    janela = s.login_janela_min * 60
    if any(limitador.excedeu(c, s.login_max_falhas, janela) for c in chaves):
        raise erro_429("Muitas tentativas erradas. Aguarde alguns minutos e tente de novo.")
    usuario = db.scalar(select(Usuario).where(Usuario.email == email))
    # Confere a senha mesmo quando o e-mail não existe, para o tempo de resposta não revelar quem tem conta.
    ok = conferir_senha(form.password, usuario.senha_hash if usuario else HASH_FALSO)
    if not usuario or not ok:
        for c in chaves:
            limitador.registrar(c)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    limitador.limpar(chaves[0])
    return resposta_token(usuario)


@router.get("/eu", response_model=UsuarioOut)
def eu(usuario: UsuarioAtual) -> Usuario:
    return usuario
