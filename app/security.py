"""Senhas (bcrypt), tokens (JWT), IP real do cliente e limites de tentativas."""

import ipaddress
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import HTTPException, Request, status

from .config import get_settings

ALGORITMO = "HS256"
AUDIENCIA = "minhas-financas"
BCRYPT_MAX_BYTES = 72  # o bcrypt ignora o que passa disso, então limitamos antes


def gerar_hash(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt(rounds=get_settings().bcrypt_custo)).decode()


def conferir_senha(senha: str, senha_hash: str) -> bool:
    dados = senha.encode()
    if len(dados) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(dados, senha_hash.encode())
    except ValueError:
        return False


# Hash "falso" usado quando o e-mail não existe, para o login levar o mesmo tempo
# nos dois casos (assim ninguém descobre quais e-mails estão cadastrados pelo tempo de resposta).
HASH_FALSO = gerar_hash("senha-que-nao-existe")


# ---------- Tokens ----------


def criar_token(usuario_id: int, versao: int = 0) -> str:
    """Token de acesso. O campo "ver" muda quando a pessoa troca a senha ou sai de todos os aparelhos,
    e aí todos os tokens antigos deixam de valer na hora."""
    s = get_settings()
    agora = datetime.now(UTC)
    dados = {
        "sub": str(usuario_id),
        "ver": versao,
        "aud": AUDIENCIA,
        "iat": agora,
        "exp": agora + timedelta(days=s.jwt_expira_dias),
    }
    return jwt.encode(dados, s.jwt_secret, algorithm=ALGORITMO)


def ler_token(token: str) -> dict | None:
    if not token or len(token) > 2048:
        return None
    try:
        return jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITMO],  # fixo: impede o truque de trocar o algoritmo ("none", RS256...)
            audience=AUDIENCIA,
            options={"require": ["exp", "sub", "aud", "iat"]},
        )
    except jwt.PyJWTError:
        return None


# ---------- IP real do cliente ----------


def _ip_valido(valor: str) -> str | None:
    try:
        return str(ipaddress.ip_address(valor.strip()))
    except ValueError:
        return None


def ip_cliente(request: Request) -> str:
    """Descobre o IP de quem fez a requisição sem confiar em valores que o próprio cliente pode inventar.

    No Render a requisição passa pela Cloudflare, que grava o IP verdadeiro em CF-Connecting-IP
    (e sobrescreve qualquer valor enviado pelo cliente). Sem esse cabeçalho, usamos o ÚLTIMO item do
    X-Forwarded-For, que é o adicionado pelo proxy do Render. O primeiro item nunca é usado,
    porque o cliente pode colocar o que quiser ali e escapar dos limites de tentativas.
    """
    if get_settings().confiar_cabecalhos_proxy:
        cf = _ip_valido(request.headers.get("cf-connecting-ip", ""))
        if cf:
            return cf
        xff = [p for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if xff:
            ultimo = _ip_valido(xff[-1])
            if ultimo:
                return ultimo
    return request.client.host if request.client else "desconhecido"


# ---------- Limites de tentativas ----------


class Limitador:
    """Conta eventos por chave numa janela de tempo e bloqueia quando passa do máximo.

    Fica em memória: simples e suficiente para uma instância só. Com várias instâncias,
    o próximo passo seria guardar isso no Redis.
    """

    MAX_CHAVES = 50_000  # proteção contra quem tenta encher a memória com chaves diferentes

    def __init__(self) -> None:
        self._eventos: dict[str, deque[float]] = defaultdict(deque)
        self._trava = threading.Lock()

    def _fila(self, chave: str, agora: float, janela: float) -> deque[float]:
        fila = self._eventos[chave]
        while fila and agora - fila[0] > janela:
            fila.popleft()
        return fila

    def excedeu(self, chave: str, maximo: int, janela_seg: float) -> bool:
        with self._trava:
            return len(self._fila(chave, time.monotonic(), janela_seg)) >= maximo

    def registrar(self, chave: str) -> None:
        with self._trava:
            if len(self._eventos) > self.MAX_CHAVES:
                self._eventos.clear()
            self._eventos[chave].append(time.monotonic())

    def limpar(self, chave: str) -> None:
        with self._trava:
            self._eventos.pop(chave, None)

    def resetar_tudo(self) -> None:
        with self._trava:
            self._eventos.clear()


limitador = Limitador()


def erro_429(mensagem: str = "Muitas tentativas. Aguarde alguns minutos e tente de novo.") -> HTTPException:
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, mensagem, headers={"Retry-After": "900"})


def exigir_dentro_do_limite(chave: str, maximo: int, janela_min: float, mensagem: str | None = None) -> None:
    """Bloqueia a ação se a chave já passou do limite; senão, conta mais uma ocorrência."""
    if limitador.excedeu(chave, maximo, janela_min * 60):
        raise erro_429(mensagem) if mensagem else erro_429()
    limitador.registrar(chave)
