"""Cadastro, login, isolamento entre contas e exclusão de conta."""

import pytest

from app.config import get_settings


def login(cliente, email, senha):
    return cliente.post("/api/auth/login", data={"username": email, "password": senha})


def test_cadastro_cria_categorias_padrao_e_login_funciona(cliente, ana):
    assert len(ana.get("/api/categorias").json()) == 8
    r = login(cliente, "ANA@exemplo.com ", "Cofrinho2026")
    assert r.status_code == 200
    assert r.json()["usuario"]["nome"] == "Ana Souza"


def test_email_repetido_e_senha_fraca_sao_recusados(cliente, ana):
    r = cliente.post("/api/auth/registrar", json={"nome": "Outra", "email": "ana@exemplo.com", "senha": "Cofrinho2026"})
    assert r.status_code == 409
    r = cliente.post("/api/auth/registrar", json={"nome": "Outra", "email": "o@exemplo.com", "senha": "somenteletras"})
    assert r.status_code == 422 and "letras e números" in r.json()["detail"]


def test_rotas_exigem_login(cliente):
    for metodo, url in [("get", "/api/transacoes"), ("get", "/api/resumo?mes=2026-12"), ("get", "/api/conta/backup")]:
        assert getattr(cliente, metodo)(url).status_code == 401
    assert cliente.get("/api/transacoes", headers={"Authorization": "Bearer invalido"}).status_code == 401


def test_bloqueia_apos_muitas_senhas_erradas(cliente, ana):
    for _ in range(get_settings().login_max_falhas):
        assert login(cliente, "ana@exemplo.com", "errada123").status_code == 401
    assert login(cliente, "ana@exemplo.com", "Cofrinho2026").status_code == 429


def test_cada_pessoa_ve_so_os_proprios_dados(ana, bruno):
    ana.lancar(descricao="Aluguel da Ana", categoria="Moradia", valor="1500")
    ana.post("/api/metas", json={"nome": "Viagem", "alvo": "5000"}).json()

    assert bruno.get("/api/transacoes").json() == []
    assert bruno.get("/api/metas").json() == []
    assert bruno.get("/api/resumo?mes=2026-12").json()["despesas_centavos"] == 0
    assert bruno.get("/api/conta/backup").json()["transacoes"] == []


@pytest.mark.parametrize(
    "acao",
    [
        lambda p, t, m, c: p.put(
            f"/api/transacoes/{t}",
            json={
                "descricao": "x",
                "valor": "1",
                "tipo": "despesa",
                "categoria_id": p.categoria("Moradia"),
                "data": "2026-12-01",
            },
        ),
        lambda p, t, m, c: p.delete(f"/api/transacoes/{t}"),
        lambda p, t, m, c: p.post(f"/api/metas/{m}/aporte", json={"valor": "10"}),
        lambda p, t, m, c: p.delete(f"/api/metas/{m}"),
        lambda p, t, m, c: p.delete(f"/api/categorias/{c}"),
    ],
)
def test_ninguem_altera_dados_de_outra_pessoa(ana, bruno, acao):
    t = ana.lancar()["id"]
    m = ana.post("/api/metas", json={"nome": "Viagem", "alvo": "5000"}).json()["id"]
    c = ana.post("/api/categorias", json={"nome": "Pets", "tipo": "despesa"}).json()["id"]
    assert acao(bruno, t, m, c).status_code == 404
    assert len(ana.get("/api/transacoes").json()) == 1
    assert ana.get("/api/metas").json()[0]["guardado_centavos"] == 0
    assert any(x["nome"] == "Pets" for x in ana.get("/api/categorias").json())


def test_nao_usa_categoria_de_outra_pessoa(ana, bruno):
    categoria_da_ana = ana.categoria("Moradia")
    r = bruno.post(
        "/api/transacoes",
        json={
            "descricao": "x",
            "valor": "10",
            "tipo": "despesa",
            "categoria_id": categoria_da_ana,
            "data": "2026-12-01",
        },
    )
    assert r.status_code == 404


def test_trocar_senha(cliente, ana):
    nova = "Poupanca2027"
    assert ana.put("/api/conta/senha", json={"senha_atual": "errada", "nova_senha": nova}).status_code == 403
    r = ana.put("/api/conta/senha", json={"senha_atual": "Cofrinho2026", "nova_senha": nova})
    assert r.status_code == 200
    novo_token = r.json()["access_token"]
    assert login(cliente, "ana@exemplo.com", "Cofrinho2026").status_code == 401
    assert login(cliente, "ana@exemplo.com", nova).status_code == 200
    # o token antigo deixa de valer; o novo, devolvido na troca, continua funcionando
    assert ana.get("/api/auth/eu").status_code == 401
    assert cliente.get("/api/auth/eu", headers={"Authorization": f"Bearer {novo_token}"}).status_code == 200


def test_excluir_conta_apaga_tudo_e_invalida_o_token(cliente, ana, bruno):
    ana.lancar()
    ana.post("/api/metas", json={"nome": "Viagem", "alvo": "5000"})
    bruno.lancar()
    assert ana.post("/api/conta/excluir", json={"senha": "errada"}).status_code == 403
    assert ana.post("/api/conta/excluir", json={"senha": "Cofrinho2026"}).status_code == 204

    assert ana.get("/api/transacoes").status_code == 401
    assert login(cliente, "ana@exemplo.com", "Cofrinho2026").status_code == 401
    assert len(bruno.get("/api/transacoes").json()) == 1  # a conta do Bruno não é afetada
    # O e-mail fica livre para um novo cadastro
    r = cliente.post("/api/auth/registrar", json={"nome": "Ana", "email": "ana@exemplo.com", "senha": "Cofrinho2026"})
    assert r.status_code == 201
