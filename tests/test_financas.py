"""Transações, categorias, metas, resumo, backup e importação."""

import pytest

from app.schemas import para_centavos


@pytest.mark.parametrize(
    "texto, centavos",
    [
        ("49,90", 4990),
        ("1.234,56", 123456),
        ("20.000", 2000000),
        (49.9, 4990),
        ("R$ 10", 1000),
        (15, 1500),
    ],
)
def test_conversao_de_valores(texto, centavos):
    assert para_centavos(texto) == centavos


@pytest.mark.parametrize("texto", ["abc", "0", "-5", "", None, True, "inf", "200000000"])
def test_valores_invalidos(texto):
    with pytest.raises(ValueError):
        para_centavos(texto)


def test_crud_de_transacao(ana):
    t = ana.lancar(descricao="Mercado", valor="250,40")
    assert t["valor_centavos"] == 25040 and t["categoria"] == "Alimentação"

    dados = {
        "descricao": "Mercado do mês",
        "valor": "300",
        "tipo": "despesa",
        "categoria_id": ana.categoria("Alimentação"),
        "data": "2026-12-11",
    }
    r = ana.put(f"/api/transacoes/{t['id']}", json=dados)
    assert r.status_code == 200 and r.json()["valor_centavos"] == 30000

    assert ana.delete(f"/api/transacoes/{t['id']}").status_code == 204
    assert ana.get("/api/transacoes").json() == []


def test_categoria_precisa_combinar_com_o_tipo(ana):
    r = ana.post(
        "/api/transacoes",
        json={
            "descricao": "x",
            "valor": "10",
            "tipo": "receita",
            "categoria_id": ana.categoria("Moradia"),
            "data": "2026-12-01",
        },
    )
    assert r.status_code == 422 and "não combina" in r.json()["detail"]


def test_filtros_de_transacoes(ana):
    ana.lancar(descricao="Mercado", data="2026-12-05")
    ana.lancar(descricao="Uber 100%", categoria="Transporte", data="2026-12-06")
    ana.lancar(descricao="Salário", valor="3000", tipo="receita", categoria="Salário", data="2026-12-05")
    ana.lancar(descricao="Mercado", data="2026-11-20")

    def descricoes(**filtros):
        return [t["descricao"] for t in ana.get("/api/transacoes", params=filtros).json()]

    assert len(descricoes(mes="2026-12")) == 3
    assert descricoes(mes="2026-12", tipo="receita") == ["Salário"]
    assert descricoes(busca="100%") == ["Uber 100%"]  # o % é tratado como texto, não como coringa
    assert descricoes(categoria_id=ana.categoria("Transporte")) == ["Uber 100%"]
    assert ana.get("/api/transacoes", params={"mes": "2026-13"}).status_code == 422


def test_categorias(ana):
    assert ana.post("/api/categorias", json={"nome": "Pets", "tipo": "despesa", "cor": "#123456"}).status_code == 201
    assert ana.post("/api/categorias", json={"nome": "Pets", "tipo": "despesa"}).status_code == 409
    assert ana.post("/api/categorias", json={"nome": "X", "tipo": "despesa", "cor": "azul"}).status_code == 422
    ana.lancar(categoria="Pets")
    r = ana.delete(f"/api/categorias/{ana.categoria('Pets')}")
    assert r.status_code == 409 and "em uso" in r.json()["detail"]


def test_metas_e_aportes(ana):
    meta = ana.post("/api/metas", json={"nome": "Reserva", "alvo": "10.000", "prazo": "2027-12-31"}).json()
    assert meta["alvo_centavos"] == 1000000
    assert ana.post(f"/api/metas/{meta['id']}/aporte", json={"valor": "1500,50"}).json()["guardado_centavos"] == 150050
    assert ana.post(f"/api/metas/{meta['id']}/aporte", json={"valor": "-500"}).json()["guardado_centavos"] == 100050
    r = ana.post(f"/api/metas/{meta['id']}/aporte", json={"valor": "-5000"})
    assert r.status_code == 422
    sem_prazo = ana.post("/api/metas", json={"nome": "Livre", "alvo": "100", "prazo": ""}).json()
    assert sem_prazo["prazo"] is None


def test_resumo_do_mes(ana):
    ana.lancar(descricao="Salário", valor="4000", tipo="receita", categoria="Salário", data="2026-12-05")
    ana.lancar(descricao="Aluguel", valor="1200", categoria="Moradia", data="2026-12-10")
    ana.lancar(descricao="Mercado", valor="800", data="2026-12-12")
    ana.lancar(descricao="Mercado", valor="700", data="2026-11-12")

    r = ana.get("/api/resumo", params={"mes": "2026-12"}).json()
    assert (r["receitas_centavos"], r["despesas_centavos"], r["saldo_centavos"]) == (400000, 200000, 200000)
    assert r["taxa_economia"] == 0.5
    assert [c["categoria"] for c in r["por_categoria"]] == ["Moradia", "Alimentação"]
    assert [e["mes"] for e in r["evolucao"]] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert r["evolucao"][-2]["despesas_centavos"] == 70000


def test_backup_e_importacao_sem_duplicar(ana, bruno):
    ana.post("/api/categorias", json={"nome": "Pets", "tipo": "despesa", "cor": "#123456"})
    ana.lancar(descricao="Ração", categoria="Pets", valor="90")
    ana.lancar(descricao="Salário", valor="3000", tipo="receita", categoria="Salário")
    ana.post("/api/metas", json={"nome": "Viagem", "alvo": "5000"})
    backup = ana.get("/api/conta/backup").json()

    r = bruno.post("/api/conta/importar", json=backup)
    assert r.json() == {"categorias": 1, "transacoes": 2, "metas": 1}
    # Importar o mesmo arquivo de novo não duplica nada
    assert bruno.post("/api/conta/importar", json=backup).json() == {"categorias": 0, "transacoes": 0, "metas": 0}
    assert sorted(t["descricao"] for t in bruno.get("/api/transacoes").json()) == ["Ração", "Salário"]


def test_importacao_invalida_nao_grava_nada(ana):
    dados = {
        "transacoes": [
            {"descricao": "Ok", "valor_centavos": 100, "tipo": "despesa", "categoria": "Outros", "data": "2026-12-01"},
            {"descricao": "Ruim", "valor_centavos": -5, "tipo": "despesa", "categoria": "Outros", "data": "2026-12-01"},
        ]
    }
    assert ana.post("/api/conta/importar", json=dados).status_code == 422
    assert ana.get("/api/transacoes").json() == []


def test_exportacao_csv(ana):
    ana.lancar(descricao="=SOMA(A1)", valor="12,30")
    r = ana.get("/api/conta/exportar.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    linhas = r.text.lstrip("﻿").splitlines()
    assert linhas[0] == "Data;Descrição;Categoria;Tipo;Valor (R$)"
    assert linhas[1] == "10/12/2026;'=SOMA(A1);Alimentação;despesa;-12,30"
