"""Categorias, transações, metas e resumo do mês.

Toda consulta filtra por usuario_id: um usuário nunca enxerga nem altera dados de outro.
Quando o registro existe mas é de outra pessoa, a resposta é 404, como se não existisse.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import Db, UsuarioAtual
from ..models import Categoria, Meta, Transacao
from ..regras import intervalo_mes, meses_anteriores
from ..schemas import AporteIn, CategoriaIn, CategoriaOut, MetaIn, MetaOut, Tipo, TransacaoIn, TransacaoOut

router = APIRouter(prefix="/api", tags=["Finanças"])


def nao_encontrado(o_que: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{o_que} não encontrada.")


def mes_valido(mes: str | None) -> tuple[date, date] | None:
    if mes is None:
        return None
    try:
        return intervalo_mes(mes)
    except ValueError as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erro)) from None


def saida(t: Transacao) -> TransacaoOut:
    return TransacaoOut(
        id=t.id,
        descricao=t.descricao,
        valor_centavos=t.valor_centavos,
        tipo=t.tipo,
        categoria_id=t.categoria_id,
        categoria=t.categoria.nome,
        cor=t.categoria.cor,
        data=t.data,
    )


# ---------- Categorias ----------


@router.get("/categorias", response_model=list[CategoriaOut])
def listar_categorias(usuario: UsuarioAtual, db: Db):
    return db.scalars(
        select(Categoria).where(Categoria.usuario_id == usuario.id).order_by(Categoria.tipo.desc(), Categoria.nome)
    ).all()


@router.post("/categorias", response_model=CategoriaOut, status_code=status.HTTP_201_CREATED)
def criar_categoria(dados: CategoriaIn, usuario: UsuarioAtual, db: Db):
    categoria = Categoria(usuario_id=usuario.id, **dados.model_dump())
    db.add(categoria)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma categoria com esse nome.") from None
    return categoria


@router.delete("/categorias/{id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_categoria(id: int, usuario: UsuarioAtual, db: Db):
    categoria = db.get(Categoria, id)
    if not categoria or categoria.usuario_id != usuario.id:
        raise nao_encontrado("Categoria")
    em_uso = db.scalar(select(func.count()).select_from(Transacao).where(Transacao.categoria_id == id))
    if em_uso:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Categoria em uso por {em_uso} transação(ões).")
    db.delete(categoria)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def categoria_do_usuario(db: Db, usuario_id: int, categoria_id: int, tipo: str) -> Categoria:
    categoria = db.get(Categoria, categoria_id)
    if not categoria or categoria.usuario_id != usuario_id:
        raise nao_encontrado("Categoria")
    if categoria.tipo != tipo:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A categoria não combina com o tipo da transação.")
    return categoria


# ---------- Transações ----------


@router.get("/transacoes", response_model=list[TransacaoOut])
def listar_transacoes(
    usuario: UsuarioAtual,
    db: Db,
    mes: Annotated[str | None, Query(description="AAAA-MM")] = None,
    tipo: Tipo | None = None,
    categoria_id: int | None = None,
    busca: Annotated[str | None, Query(max_length=80)] = None,
):
    consulta = select(Transacao).where(Transacao.usuario_id == usuario.id)
    if intervalo := mes_valido(mes):
        consulta = consulta.where(Transacao.data >= intervalo[0], Transacao.data < intervalo[1])
    if tipo:
        consulta = consulta.where(Transacao.tipo == tipo)
    if categoria_id:
        consulta = consulta.where(Transacao.categoria_id == categoria_id)
    if busca and busca.strip():
        termo = busca.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        consulta = consulta.where(Transacao.descricao.ilike(f"%{termo}%", escape="\\"))
    consulta = consulta.order_by(Transacao.data.desc(), Transacao.id.desc())
    return [saida(t) for t in db.scalars(consulta).unique()]


@router.post("/transacoes", response_model=TransacaoOut, status_code=status.HTTP_201_CREATED)
def criar_transacao(dados: TransacaoIn, usuario: UsuarioAtual, db: Db):
    categoria_do_usuario(db, usuario.id, dados.categoria_id, dados.tipo)
    transacao = Transacao(
        usuario_id=usuario.id,
        descricao=dados.descricao,
        valor_centavos=dados.valor,
        tipo=dados.tipo,
        categoria_id=dados.categoria_id,
        data=dados.data,
    )
    db.add(transacao)
    db.commit()
    db.refresh(transacao)
    return saida(transacao)


def transacao_do_usuario(db: Db, usuario_id: int, id: int) -> Transacao:
    transacao = db.get(Transacao, id)
    if not transacao or transacao.usuario_id != usuario_id:
        raise nao_encontrado("Transação")
    return transacao


@router.put("/transacoes/{id}", response_model=TransacaoOut)
def atualizar_transacao(id: int, dados: TransacaoIn, usuario: UsuarioAtual, db: Db):
    transacao = transacao_do_usuario(db, usuario.id, id)
    categoria_do_usuario(db, usuario.id, dados.categoria_id, dados.tipo)
    transacao.descricao, transacao.valor_centavos, transacao.tipo = dados.descricao, dados.valor, dados.tipo
    transacao.categoria_id, transacao.data = dados.categoria_id, dados.data
    db.commit()
    db.refresh(transacao)
    return saida(transacao)


@router.delete("/transacoes/{id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_transacao(id: int, usuario: UsuarioAtual, db: Db):
    db.delete(transacao_do_usuario(db, usuario.id, id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Metas ----------


def meta_do_usuario(db: Db, usuario_id: int, id: int) -> Meta:
    meta = db.get(Meta, id)
    if not meta or meta.usuario_id != usuario_id:
        raise nao_encontrado("Meta")
    return meta


@router.get("/metas", response_model=list[MetaOut])
def listar_metas(usuario: UsuarioAtual, db: Db):
    return db.scalars(
        select(Meta).where(Meta.usuario_id == usuario.id).order_by(Meta.prazo.is_(None), Meta.prazo, Meta.id)
    ).all()


@router.post("/metas", response_model=MetaOut, status_code=status.HTTP_201_CREATED)
def criar_meta(dados: MetaIn, usuario: UsuarioAtual, db: Db):
    meta = Meta(usuario_id=usuario.id, nome=dados.nome, alvo_centavos=dados.alvo, prazo=dados.prazo)
    db.add(meta)
    db.commit()
    return meta


@router.post("/metas/{id}/aporte", response_model=MetaOut)
def aportar(id: int, dados: AporteIn, usuario: UsuarioAtual, db: Db):
    """Guarda (valor positivo) ou retira (valor negativo) dinheiro da meta."""
    meta = meta_do_usuario(db, usuario.id, id)
    novo = meta.guardado_centavos + dados.valor
    if novo < 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Não é possível retirar mais do que o valor guardado."
        )
    meta.guardado_centavos = novo
    db.commit()
    return meta


@router.delete("/metas/{id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_meta(id: int, usuario: UsuarioAtual, db: Db):
    db.delete(meta_do_usuario(db, usuario.id, id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Resumo ----------


@router.get("/resumo")
def resumo(usuario: UsuarioAtual, db: Db, mes: Annotated[str, Query(description="AAAA-MM")]):
    inicio, fim = mes_valido(mes)
    do_mes = (Transacao.usuario_id == usuario.id, Transacao.data >= inicio, Transacao.data < fim)

    totais = dict(
        db.execute(select(Transacao.tipo, func.sum(Transacao.valor_centavos)).where(*do_mes).group_by(Transacao.tipo))
        .tuples()
        .all()
    )
    por_categoria = [
        {"categoria": nome, "cor": cor, "total_centavos": int(total)}
        for nome, cor, total in db.execute(
            select(Categoria.nome, Categoria.cor, func.sum(Transacao.valor_centavos).label("total"))
            .join(Categoria, Categoria.id == Transacao.categoria_id)
            .where(*do_mes, Transacao.tipo == "despesa")
            .group_by(Categoria.id, Categoria.nome, Categoria.cor)
            .order_by(func.sum(Transacao.valor_centavos).desc())
        )
    ]

    meses = meses_anteriores(mes, 6)
    primeiro = intervalo_mes(meses[0])[0]
    evolucao = {m: {"mes": m, "receitas_centavos": 0, "despesas_centavos": 0} for m in meses}
    for data, tipo, valor in db.execute(
        select(Transacao.data, Transacao.tipo, Transacao.valor_centavos).where(
            Transacao.usuario_id == usuario.id, Transacao.data >= primeiro, Transacao.data < fim
        )
    ):
        chave = "receitas_centavos" if tipo == "receita" else "despesas_centavos"
        evolucao[data.strftime("%Y-%m")][chave] += valor

    receitas, despesas = int(totais.get("receita") or 0), int(totais.get("despesa") or 0)
    return {
        "mes": mes,
        "receitas_centavos": receitas,
        "despesas_centavos": despesas,
        "saldo_centavos": receitas - despesas,
        "taxa_economia": round((receitas - despesas) / receitas, 4) if receitas else 0,
        "por_categoria": por_categoria,
        "evolucao": list(evolucao.values()),
    }
