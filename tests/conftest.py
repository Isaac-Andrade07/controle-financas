"""Preparação dos testes da API.

Por padrão usam SQLite em memória. Com TEST_DATABASE_URL apontando para um PostgreSQL,
rodam no banco de verdade (é assim no GitHub Actions).
"""

import os

os.environ.setdefault("JWT_SECRET", "chave-somente-para-testes-automatizados-1234")
os.environ.setdefault("BCRYPT_CUSTO", "4")  # senhas mais rápidas só nos testes

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.database import Base, banco  # noqa: E402
from app.main import criar_app  # noqa: E402
from app.security import limite_login  # noqa: E402

URL = os.environ.get("TEST_DATABASE_URL") or "sqlite://"


@pytest.fixture
def cliente():
    aplicacao = criar_app(Settings(database_url=URL).database_url)
    Base.metadata.drop_all(banco.engine)
    Base.metadata.create_all(banco.engine)
    limite_login.resetar_tudo()
    with TestClient(aplicacao) as c:
        yield c
    banco.engine.dispose()


class Pessoa:
    """Uma conta de teste com atalhos para chamar a API já autenticada."""

    def __init__(self, cliente: TestClient, nome: str, email: str, senha: str = "senha1234") -> None:
        self.c, self.senha = cliente, senha
        r = cliente.post("/api/auth/registrar", json={"nome": nome, "email": email, "senha": senha})
        assert r.status_code == 201, r.text
        self.token = r.json()["access_token"]
        self.h = {"Authorization": f"Bearer {self.token}"}

    def get(self, url, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self.h, **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers=self.h, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self.h, **kw)

    def categoria(self, nome: str) -> int:
        return next(c["id"] for c in self.get("/api/categorias").json() if c["nome"] == nome)

    def lancar(self, descricao="Mercado", valor="100,00", tipo="despesa", categoria="Alimentação", data="2026-12-10"):
        r = self.post(
            "/api/transacoes",
            json={
                "descricao": descricao,
                "valor": valor,
                "tipo": tipo,
                "categoria_id": self.categoria(categoria),
                "data": data,
            },
        )
        assert r.status_code == 201, r.text
        return r.json()


@pytest.fixture
def ana(cliente):
    return Pessoa(cliente, "Ana Souza", "ana@exemplo.com")


@pytest.fixture
def bruno(cliente):
    return Pessoa(cliente, "Bruno Lima", "bruno@exemplo.com")
