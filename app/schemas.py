"""Formatos de entrada e saída da API.

Os valores em dinheiro chegam como o usuário digitou ("49,90", "1.234,56", 49.9) e saem em centavos.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Tipo = Literal["receita", "despesa"]
LIMITE_CENTAVOS = 100_000_000_00  # R$ 100 milhões


def para_centavos(bruto, permitir_negativo: bool = False) -> int:
    """Converte 49.9, "49,90" ou "1.234,56" para centavos (int)."""
    if isinstance(bruto, str):
        bruto = bruto.strip().replace("R$", "").strip()
        if "," in bruto:
            bruto = bruto.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", bruto):
            bruto = bruto.replace(".", "")  # "20.000" no padrão brasileiro = vinte mil
    if isinstance(bruto, bool) or bruto is None:
        raise ValueError("Informe um valor numérico.")
    try:
        valor = Decimal(str(bruto))
    except (InvalidOperation, ValueError):
        raise ValueError("Informe um valor numérico.") from None
    if not valor.is_finite():
        raise ValueError("Informe um valor numérico.")
    resultado = int((valor * 100).quantize(Decimal("1")))
    if resultado == 0 or (resultado < 0 and not permitir_negativo):
        raise ValueError("O valor precisa ser maior que zero.")
    if abs(resultado) > LIMITE_CENTAVOS:
        raise ValueError("O valor passou do limite permitido.")
    return resultado


class Texto(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


# ---------- Conta ----------


class RegistroIn(Texto):
    nome: str = Field(min_length=2, max_length=80)
    email: EmailStr
    senha: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def minusculo(cls, v: str) -> str:
        return v.lower()

    @field_validator("senha")
    @classmethod
    def senha_forte(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("A senha precisa ter letras e números.")
        return v


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    email: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioOut


class TrocaSenhaIn(BaseModel):
    senha_atual: str
    nova_senha: str = Field(min_length=8, max_length=72)

    @field_validator("nova_senha")
    @classmethod
    def senha_forte(cls, v: str) -> str:
        return RegistroIn.senha_forte(v)


class ConfirmacaoSenhaIn(BaseModel):
    senha: str


# ---------- Categorias ----------


class CategoriaIn(Texto):
    nome: str = Field(min_length=1, max_length=30)
    tipo: Tipo
    cor: str = Field(default="#64748b", pattern=r"^#[0-9a-fA-F]{6}$")


class CategoriaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    tipo: str
    cor: str


# ---------- Transações ----------


class TransacaoIn(Texto):
    descricao: str = Field(min_length=1, max_length=80)
    valor: str | float | int
    tipo: Tipo
    categoria_id: int
    data: date

    @field_validator("valor")
    @classmethod
    def converter(cls, v) -> int:
        return para_centavos(v)


class TransacaoOut(BaseModel):
    id: int
    descricao: str
    valor_centavos: int
    tipo: str
    categoria_id: int
    categoria: str
    cor: str
    data: date


# ---------- Metas ----------


class MetaIn(Texto):
    nome: str = Field(min_length=1, max_length=50)
    alvo: str | float | int
    prazo: date | None = None

    @field_validator("alvo")
    @classmethod
    def converter(cls, v) -> int:
        return para_centavos(v)

    @field_validator("prazo", mode="before")
    @classmethod
    def vazio_vira_nulo(cls, v):
        return v or None


class AporteIn(BaseModel):
    valor: str | float | int

    @field_validator("valor")
    @classmethod
    def converter(cls, v) -> int:
        return para_centavos(v, permitir_negativo=True)


class MetaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    alvo_centavos: int
    guardado_centavos: int
    prazo: date | None


# ---------- Backup ----------


class CategoriaBackup(BaseModel):
    nome: str = Field(min_length=1, max_length=30)
    tipo: Tipo
    cor: str = Field(default="#64748b", pattern=r"^#[0-9a-fA-F]{6}$")


class TransacaoBackup(BaseModel):
    descricao: str = Field(min_length=1, max_length=80)
    valor_centavos: int = Field(gt=0, le=LIMITE_CENTAVOS)
    tipo: Tipo
    categoria: str = Field(min_length=1, max_length=30)
    data: date


class MetaBackup(BaseModel):
    nome: str = Field(min_length=1, max_length=50)
    alvo_centavos: int = Field(gt=0, le=LIMITE_CENTAVOS)
    guardado_centavos: int = Field(default=0, ge=0, le=LIMITE_CENTAVOS)
    prazo: date | None = None


class BackupIn(BaseModel):
    """Mesmo formato gerado por GET /api/conta/backup. Também recebe os dados do modo demonstração."""

    categorias: list[CategoriaBackup] = Field(default_factory=list, max_length=200)
    transacoes: list[TransacaoBackup] = Field(default_factory=list, max_length=20_000)
    metas: list[MetaBackup] = Field(default_factory=list, max_length=200)
