"""Dependências reutilizadas pelas rotas: sessão do banco e usuário logado."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Usuario
from .security import ler_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

Db = Annotated[Session, Depends(get_db)]


def usuario_atual(db: Db, token: Annotated[str, Depends(oauth2)]) -> Usuario:
    erro = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sessão inválida ou expirada. Entre novamente.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    dados = ler_token(token)
    if not dados:
        raise erro
    try:
        usuario = db.get(Usuario, int(dados["sub"]))
    except (TypeError, ValueError):
        raise erro from None
    if usuario is None:  # conta excluída: o token antigo deixa de valer
        raise erro
    if dados.get("ver", 0) != usuario.token_versao:  # senha trocada ou "sair de todos": token antigo não vale
        raise erro
    return usuario


UsuarioAtual = Annotated[Usuario, Depends(usuario_atual)]
