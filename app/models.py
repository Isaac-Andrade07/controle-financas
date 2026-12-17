"""Tabelas do banco. Todo dado financeiro pertence a um usuário (coluna usuario_id).

Valores em dinheiro ficam em centavos (inteiros) para não haver erro de arredondamento.
"""

from datetime import UTC, date, datetime

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base, UTCDateTime

TIPOS = ("receita", "despesa")


def agora() -> datetime:
    return datetime.now(UTC)


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    senha_hash: Mapped[str] = mapped_column(String(100))
    # Sobe quando a pessoa troca a senha ou pede "sair de todos os aparelhos": invalida os tokens antigos.
    token_versao: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    criado_em: Mapped[datetime] = mapped_column(UTCDateTime(), default=agora)

    # Ao excluir a conta, o banco apaga junto tudo o que é da pessoa (LGPD: direito à eliminação).
    categorias: Mapped[list["Categoria"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    transacoes: Mapped[list["Transacao"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    metas: Mapped[list["Meta"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class Categoria(Base):
    __tablename__ = "categorias"
    __table_args__ = (
        UniqueConstraint("usuario_id", "nome", "tipo", name="uq_categoria_usuario_nome_tipo"),
        CheckConstraint("tipo IN ('receita', 'despesa')", name="ck_categoria_tipo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(30))
    tipo: Mapped[str] = mapped_column(String(7))
    cor: Mapped[str] = mapped_column(String(7), default="#64748b")


class Transacao(Base):
    __tablename__ = "transacoes"
    __table_args__ = (
        CheckConstraint("valor_centavos > 0", name="ck_transacao_valor_positivo"),
        CheckConstraint("tipo IN ('receita', 'despesa')", name="ck_transacao_tipo"),
        Index("ix_transacoes_usuario_data", "usuario_id", "data"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    descricao: Mapped[str] = mapped_column(String(80))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    tipo: Mapped[str] = mapped_column(String(7))
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categorias.id", ondelete="CASCADE"))
    data: Mapped[date] = mapped_column(Date)
    criado_em: Mapped[datetime] = mapped_column(UTCDateTime(), default=agora)

    categoria: Mapped[Categoria] = relationship(lazy="joined")


class Meta(Base):
    __tablename__ = "metas"
    __table_args__ = (
        CheckConstraint("alvo_centavos > 0", name="ck_meta_alvo_positivo"),
        CheckConstraint("guardado_centavos >= 0", name="ck_meta_guardado_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(50))
    alvo_centavos: Mapped[int] = mapped_column(Integer)
    guardado_centavos: Mapped[int] = mapped_column(Integer, default=0)
    prazo: Mapped[date | None] = mapped_column(Date, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(UTCDateTime(), default=agora)
