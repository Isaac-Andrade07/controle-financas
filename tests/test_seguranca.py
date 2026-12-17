"""Proteções de segurança: tokens, limites de tentativas, cabeçalhos, tamanho de requisição e IP real."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from starlette.requests import Request

from app.config import get_settings
from app.security import AUDIENCIA, ip_cliente


def login(cliente, email, senha, **kw):
    return cliente.post("/api/auth/login", data={"username": email, "password": senha}, **kw)


# ---------- Tokens ----------


def test_sair_de_todos_invalida_tokens(cliente, ana):
    outro_aparelho = login(cliente, "ana@exemplo.com", ana.senha).json()["access_token"]
    assert ana.post("/api/conta/sair-de-todos").status_code == 204
    assert ana.get("/api/auth/eu").status_code == 401
    assert cliente.get("/api/auth/eu", headers={"Authorization": f"Bearer {outro_aparelho}"}).status_code == 401
    assert login(cliente, "ana@exemplo.com", ana.senha).status_code == 200  # entrar de novo funciona


@pytest.mark.parametrize(
    "mudanca",
    [
        {"alg": "none"},
        {"aud": "outro-sistema"},
        {"chave": "chave-errada-mas-com-tamanho-suficiente-123"},
        {"exp": -1},
        {"sem_aud": True},
    ],
)
def test_tokens_forjados_ou_vencidos_sao_recusados(cliente, ana, mudanca):
    s = get_settings()
    agora = datetime.now(UTC)
    dados = {"sub": "1", "ver": 0, "aud": mudanca.get("aud", AUDIENCIA), "iat": agora}
    dados["exp"] = agora + timedelta(days=mudanca.get("exp", 1))
    if mudanca.get("sem_aud"):
        dados.pop("aud")
    if mudanca.get("alg") == "none":
        token = jwt.encode(dados, key=None, algorithm="none")
    else:
        token = jwt.encode(dados, mudanca.get("chave", s.jwt_secret), algorithm="HS256")
    assert cliente.get("/api/auth/eu", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_de_outro_usuario_nao_ve_dados_alheios(cliente, ana, bruno):
    t = ana.lancar()
    assert bruno.get("/api/transacoes").json() == []
    assert bruno.delete(f"/api/transacoes/{t['id']}").status_code == 404


# ---------- Senhas ----------


@pytest.mark.parametrize(
    "senha,motivo",
    [
        ("curta1", "mínimo"),
        ("somenteletras", "letras e números"),
        ("12345678901", "letras e números"),
        ("Senha123", "fácil de adivinhar"),
        ("aaaa1111", "fácil de adivinhar"),
        ("ç" * 37 + "1", "72 bytes"),
    ],
)
def test_senhas_fracas_sao_recusadas(cliente, senha, motivo):
    r = cliente.post("/api/auth/registrar", json={"nome": "Zé", "email": "ze@exemplo.com", "senha": senha})
    assert r.status_code == 422
    assert motivo in r.json()["detail"]


def test_senha_igual_ao_email_e_recusada(cliente):
    r = cliente.post(
        "/api/auth/registrar", json={"nome": "Zé", "email": "carlos2026@exemplo.com", "senha": "carlos2026"}
    )
    assert r.status_code == 422


def test_nome_com_html_e_recusado(cliente):
    r = cliente.post(
        "/api/auth/registrar", json={"nome": "<script>x</script>", "email": "x@exemplo.com", "senha": "Cofrinho2026"}
    )
    assert r.status_code == 422


# ---------- Limites de tentativas ----------


def test_bloqueio_por_ip_mesmo_trocando_de_email(cliente, ana):
    for i in range(5):
        assert login(cliente, f"naoexiste{i}@exemplo.com", "x").status_code == 401
    assert login(cliente, "ana@exemplo.com", ana.senha).status_code == 429


def test_falsificar_x_forwarded_for_nao_escapa_do_limite(cliente, ana, monkeypatch):
    monkeypatch.setattr(get_settings(), "confiar_cabecalhos_proxy", True)
    for i in range(5):
        r = login(cliente, f"alvo{i}@exemplo.com", "x", headers={"X-Forwarded-For": f"10.0.0.{i}, 200.1.1.1"})
        assert r.status_code == 401
    # o atacante troca o primeiro IP da lista, mas o último (posto pelo proxy) continua o mesmo
    r = login(cliente, "outro@exemplo.com", "x", headers={"X-Forwarded-For": "10.9.9.9, 200.1.1.1"})
    assert r.status_code == 429


def test_limite_de_cadastros_por_ip(cliente):
    for i in range(5):
        r = cliente.post(
            "/api/auth/registrar", json={"nome": "Robo", "email": f"robo{i}@exemplo.com", "senha": "Cofrinho2026"}
        )
        assert r.status_code == 201
    r = cliente.post(
        "/api/auth/registrar", json={"nome": "Robo", "email": "robo9@exemplo.com", "senha": "Cofrinho2026"}
    )
    assert r.status_code == 429


def test_senha_errada_repetida_em_acao_sensivel_bloqueia(cliente, ana):
    for _ in range(5):
        assert ana.post("/api/conta/excluir", json={"senha": "chute"}).status_code == 403
    assert ana.post("/api/conta/excluir", json={"senha": ana.senha}).status_code == 429
    assert ana.get("/api/auth/eu").status_code == 200  # conta continua lá


# ---------- Cabeçalhos e tamanho ----------


def test_cabecalhos_de_seguranca(cliente, ana):
    r = ana.get("/api/transacoes")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "max-age" in r.headers["Strict-Transport-Security"]
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"


def test_cors_so_libera_origens_configuradas(cliente):
    r = cliente.options(
        "/api/auth/login",
        headers={"Origin": "https://site-malicioso.com", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in r.headers


def test_requisicao_grande_demais_e_recusada(cliente, ana):
    enorme = "x" * (get_settings().max_corpo_bytes + 10)
    r = cliente.post("/api/conta/importar", content=enorme, headers={**ana.h, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_erro_interno_nao_vaza_detalhes(cliente):
    r = cliente.get("/api/resumo?mes=2026-13", headers={"Authorization": "Bearer x"})
    assert "Traceback" not in r.text


# ---------- IP real ----------


def _req(headers: dict, cliente_ip="172.16.0.1") -> Request:
    return Request(
        {
            "type": "http",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": (cliente_ip, 1234),
        }
    )


def test_ip_cliente(monkeypatch):
    monkeypatch.setattr(get_settings(), "confiar_cabecalhos_proxy", True)
    assert ip_cliente(_req({"CF-Connecting-IP": "200.10.10.10", "X-Forwarded-For": "1.1.1.1"})) == "200.10.10.10"
    assert ip_cliente(_req({"X-Forwarded-For": "6.6.6.6, 200.20.20.20"})) == "200.20.20.20"
    assert ip_cliente(_req({"X-Forwarded-For": "lixo"})) == "172.16.0.1"
    monkeypatch.setattr(get_settings(), "confiar_cabecalhos_proxy", False)
    assert ip_cliente(_req({"CF-Connecting-IP": "200.10.10.10"})) == "172.16.0.1"
