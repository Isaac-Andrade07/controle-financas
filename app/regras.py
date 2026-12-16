"""Regras puras (sem banco), fáceis de testar."""

from datetime import date

CATEGORIAS_PADRAO = [
    ("Salário", "receita", "#16a34a"),
    ("Freelance", "receita", "#0ea5e9"),
    ("Moradia", "despesa", "#ef4444"),
    ("Alimentação", "despesa", "#f59e0b"),
    ("Transporte", "despesa", "#8b5cf6"),
    ("Lazer", "despesa", "#ec4899"),
    ("Estudos", "despesa", "#14b8a6"),
    ("Outros", "despesa", "#64748b"),
]


def ler_mes(mes: str) -> tuple[int, int]:
    """'2026-12' -> (2026, 12). Lança ValueError se o formato for inválido."""
    try:
        ano, m = (int(p) for p in mes.split("-"))
    except ValueError:
        raise ValueError("O mês precisa estar no formato AAAA-MM.") from None
    if not (1 <= m <= 12) or not (1900 <= ano <= 2999) or len(mes) != 7:
        raise ValueError("O mês precisa estar no formato AAAA-MM.")
    return ano, m


def intervalo_mes(mes: str) -> tuple[date, date]:
    """Primeiro dia do mês e primeiro dia do mês seguinte (intervalo semiaberto)."""
    ano, m = ler_mes(mes)
    inicio = date(ano, m, 1)
    fim = date(ano + 1, 1, 1) if m == 12 else date(ano, m + 1, 1)
    return inicio, fim


def meses_anteriores(mes: str, quantidade: int) -> list[str]:
    """Os 'quantidade' meses até 'mes' (inclusive), do mais antigo ao mais novo."""
    ano, m = ler_mes(mes)
    resultado = []
    for _ in range(quantidade):
        resultado.append(f"{ano:04d}-{m:02d}")
        m -= 1
        if m == 0:
            ano, m = ano - 1, 12
    return list(reversed(resultado))
