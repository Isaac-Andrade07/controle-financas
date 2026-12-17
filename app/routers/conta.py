"""Dados da conta: backup, exportação, importação, troca de senha e exclusão (LGPD)."""

import csv
import io
from datetime import date

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from ..deps import Db, UsuarioAtual
from ..models import Categoria, Meta, Transacao
from ..schemas import BackupIn, ConfirmacaoSenhaIn, TokenOut, TrocaSenhaIn, UsuarioOut
from ..security import conferir_senha, criar_token, erro_429, exigir_dentro_do_limite, gerar_hash, limitador

router = APIRouter(prefix="/api/conta", tags=["Conta"])


def exigir_senha(usuario, senha: str) -> None:
    """Confere a senha antes de ações sensíveis. Erros repetidos bloqueiam por 15 minutos,
    para que um token roubado não sirva para descobrir a senha por tentativa e erro."""
    chave = f"senha-usuario:{usuario.id}"
    if limitador.excedeu(chave, 5, 15 * 60):
        raise erro_429()
    if not conferir_senha(senha, usuario.senha_hash):
        limitador.registrar(chave)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Senha incorreta.")
    limitador.limpar(chave)


@router.get("/backup")
def backup(usuario: UsuarioAtual, db: Db) -> dict:
    """Todos os dados da pessoa em JSON. O mesmo arquivo pode ser importado depois."""
    categorias = db.scalars(select(Categoria).where(Categoria.usuario_id == usuario.id)).all()
    transacoes = db.scalars(
        select(Transacao).where(Transacao.usuario_id == usuario.id).order_by(Transacao.data, Transacao.id)
    ).unique()
    metas = db.scalars(select(Meta).where(Meta.usuario_id == usuario.id).order_by(Meta.id)).all()
    return {
        "formato": "minhas-financas/1",
        "gerado_em": date.today().isoformat(),
        "usuario": {"nome": usuario.nome, "email": usuario.email},
        "categorias": [{"nome": c.nome, "tipo": c.tipo, "cor": c.cor} for c in categorias],
        "transacoes": [
            {
                "descricao": t.descricao,
                "valor_centavos": t.valor_centavos,
                "tipo": t.tipo,
                "categoria": t.categoria.nome,
                "data": t.data.isoformat(),
            }
            for t in transacoes
        ],
        "metas": [
            {
                "nome": m.nome,
                "alvo_centavos": m.alvo_centavos,
                "guardado_centavos": m.guardado_centavos,
                "prazo": m.prazo.isoformat() if m.prazo else None,
            }
            for m in metas
        ],
    }


@router.get("/exportar.csv")
def exportar_csv(usuario: UsuarioAtual, db: Db) -> Response:
    """Todas as transações em CSV, separado por ';', que abre direto no Excel."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["Data", "Descrição", "Categoria", "Tipo", "Valor (R$)"])
    for t in db.scalars(
        select(Transacao).where(Transacao.usuario_id == usuario.id).order_by(Transacao.data, Transacao.id)
    ).unique():
        sinal = "" if t.tipo == "receita" else "-"
        valor = f"{sinal}{t.valor_centavos // 100}.{t.valor_centavos % 100:02d}".replace(".", ",")
        descricao = t.descricao
        if descricao[:1] in ("=", "+", "-", "@"):  # evita que o Excel interprete o texto como fórmula
            descricao = "'" + descricao
        escritor.writerow([t.data.strftime("%d/%m/%Y"), descricao, t.categoria.nome, t.tipo, valor])
    return Response(
        content="﻿" + saida.getvalue(),  # BOM: o Excel reconhece os acentos
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="minhas-financas.csv"'},
    )


@router.post("/importar")
def importar(dados: BackupIn, usuario: UsuarioAtual, db: Db) -> dict:
    """Junta um backup (ou os dados do modo demonstração) à conta, numa transação só.

    Categorias com o mesmo nome e tipo são reaproveitadas. Transações idênticas a uma já
    existente (mesma data, descrição, valor, tipo e categoria) são ignoradas, então importar
    o mesmo arquivo duas vezes não duplica nada.
    """
    exigir_dentro_do_limite(f"importar:{usuario.id}", 10, 60, "Muitas importações seguidas. Tente de novo mais tarde.")
    categorias = {
        (c.nome.lower(), c.tipo): c for c in db.scalars(select(Categoria).where(Categoria.usuario_id == usuario.id))
    }
    novas_categorias = 0

    def categoria(nome: str, tipo: str, cor: str = "#64748b") -> Categoria:
        nonlocal novas_categorias
        chave = (nome.strip().lower(), tipo)
        if chave not in categorias:
            categorias[chave] = Categoria(usuario_id=usuario.id, nome=nome.strip(), tipo=tipo, cor=cor)
            db.add(categorias[chave])
            novas_categorias += 1
        return categorias[chave]

    for c in dados.categorias:
        categoria(c.nome, c.tipo, c.cor)
    db.flush()

    existentes = {
        (t.data, t.descricao, t.valor_centavos, t.tipo, t.categoria_id)
        for t in db.scalars(select(Transacao).where(Transacao.usuario_id == usuario.id)).unique()
    }
    novas_transacoes = 0
    for t in dados.transacoes:
        cat = categoria(t.categoria, t.tipo)
        db.flush()
        chave = (t.data, t.descricao.strip(), t.valor_centavos, t.tipo, cat.id)
        if chave in existentes:
            continue
        existentes.add(chave)
        db.add(
            Transacao(
                usuario_id=usuario.id,
                descricao=t.descricao.strip(),
                valor_centavos=t.valor_centavos,
                tipo=t.tipo,
                categoria_id=cat.id,
                data=t.data,
            )
        )
        novas_transacoes += 1

    nomes_metas = {m.lower() for m in db.scalars(select(Meta.nome).where(Meta.usuario_id == usuario.id))}
    novas_metas = 0
    for m in dados.metas:
        if m.nome.strip().lower() in nomes_metas:
            continue
        nomes_metas.add(m.nome.strip().lower())
        db.add(
            Meta(
                usuario_id=usuario.id,
                nome=m.nome.strip(),
                alvo_centavos=m.alvo_centavos,
                guardado_centavos=m.guardado_centavos,
                prazo=m.prazo,
            )
        )
        novas_metas += 1

    db.commit()
    return {"categorias": novas_categorias, "transacoes": novas_transacoes, "metas": novas_metas}


@router.put("/senha", response_model=TokenOut)
def trocar_senha(dados: TrocaSenhaIn, usuario: UsuarioAtual, db: Db) -> TokenOut:
    """Troca a senha e encerra as sessões em todos os outros aparelhos. Devolve um token novo para este."""
    exigir_senha(usuario, dados.senha_atual)
    if dados.nova_senha == dados.senha_atual:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A nova senha precisa ser diferente da atual.")
    usuario.senha_hash = gerar_hash(dados.nova_senha)
    usuario.token_versao += 1
    db.commit()
    return TokenOut(
        access_token=criar_token(usuario.id, usuario.token_versao), usuario=UsuarioOut.model_validate(usuario)
    )


@router.post("/sair-de-todos", status_code=status.HTTP_204_NO_CONTENT)
def sair_de_todos(usuario: UsuarioAtual, db: Db) -> Response:
    """Encerra a sessão em todos os aparelhos (útil se perder o celular ou entrar num computador público)."""
    usuario.token_versao += 1
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/excluir", status_code=status.HTTP_204_NO_CONTENT)
def excluir_conta(dados: ConfirmacaoSenhaIn, usuario: UsuarioAtual, db: Db) -> Response:
    """Apaga a conta e todos os dados dela. Pede a senha de novo para evitar exclusão acidental."""
    exigir_senha(usuario, dados.senha)
    db.delete(usuario)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
