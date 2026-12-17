"""Configurações da aplicação, lidas de variáveis de ambiente (ou do arquivo .env)."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

CHAVE_PADRAO = "chave-de-desenvolvimento-troque-em-producao-0000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Banco de dados. Em produção: PostgreSQL. Em desenvolvimento e nos testes: SQLite.
    database_url: str = "sqlite:///./financas.db"

    # Segurança
    jwt_secret: str = CHAVE_PADRAO
    jwt_expira_dias: int = 30  # app de uso pessoal: a pessoa não precisa entrar toda hora
    bcrypt_custo: int = 12
    login_max_falhas: int = 5  # por e-mail e por IP, dentro da janela
    login_janela_min: int = 15
    cadastros_por_ip_hora: int = 5
    max_corpo_bytes: int = 3_000_000  # tamanho máximo de uma requisição (o backup completo cabe folgado)

    # No Render a API fica atrás de proxies (Cloudflare + balanceador). Localmente, não.
    confiar_cabecalhos_proxy: bool = False

    # Documentação interativa (/docs). Fica ligada em desenvolvimento e desligada em produção.
    docs_publicas: bool = True

    # Origens que podem chamar a API pelo navegador (separadas por vírgula)
    cors_origens: str = "http://localhost:8000,http://127.0.0.1:8000"

    # Em desenvolvimento a própria API entrega o front-end (index.html, css, js)
    servir_front: bool = True

    @field_validator("database_url")
    @classmethod
    def normalizar_url(cls, v: str) -> str:
        # Render e Neon entregam "postgres://" ou "postgresql://"; o SQLAlchemy com psycopg 3 espera outro prefixo.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def lista_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origens.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
