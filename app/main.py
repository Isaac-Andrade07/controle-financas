"""Ponto de entrada da API."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .config import CHAVE_PADRAO, get_settings
from .database import banco
from .routers import auth, conta, financas

RAIZ = Path(__file__).resolve().parent.parent

DESCRICAO = """
API do **Minhas Finanças**, um controle financeiro pessoal: cada pessoa tem a própria conta,
e receitas, despesas, metas e categorias ficam guardadas no banco de dados.

**Como testar aqui:** crie uma conta em `POST /api/auth/registrar`, clique em **Authorize**
e entre com o e-mail (no campo *username*) e a senha.
"""

NOMES_CAMPOS = {
    "nome": "Nome",
    "email": "E-mail",
    "senha": "Senha",
    "nova_senha": "Nova senha",
    "descricao": "Descrição",
    "valor": "Valor",
    "alvo": "Valor da meta",
    "tipo": "Tipo",
    "categoria_id": "Categoria",
    "data": "Data",
    "prazo": "Prazo",
    "cor": "Cor",
    "mes": "Mês",
}


def traduzir_erro(e: dict, campo: str) -> str:
    """Converte os erros do Pydantic (em inglês) em mensagens curtas em português."""
    tipo, ctx = e.get("type", ""), e.get("ctx") or {}
    nome = NOMES_CAMPOS.get(campo.split(".")[-1], campo)
    if tipo == "value_error":
        mensagem = str(e.get("msg", "")).removeprefix("Value error, ")
        return f"{nome}: endereço inválido" if "email" in mensagem.lower() else mensagem
    mensagens = {
        "missing": f"{nome}: campo obrigatório",
        "string_too_short": f"{nome}: campo obrigatório"
        if ctx.get("min_length") == 1
        else f"{nome}: mínimo de {ctx.get('min_length')} caracteres",
        "string_too_long": f"{nome}: máximo de {ctx.get('max_length')} caracteres",
        "literal_error": f"{nome}: valor não permitido",
        "string_pattern_mismatch": f"{nome}: formato inválido",
        "too_long": f"{nome}: itens demais",
    }
    if tipo in mensagens:
        return mensagens[tipo]
    if tipo.startswith(("int_", "float_", "date", "greater", "less")):
        return f"{nome}: valor inválido"
    return f"{nome}: valor inválido"


CABECALHOS_SEGURANCA = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
# A API só devolve JSON/CSV: nada ali deve rodar script, carregar recurso ou abrir dentro de outro site.
CSP_API = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


class LimiteCorpo:
    """Recusa requisições grandes demais antes de ler tudo para a memória (evita travar o servidor)."""

    def __init__(self, app, maximo: int) -> None:
        self.app, self.maximo = app, maximo

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        tamanho = dict(scope.get("headers") or []).get(b"content-length")
        if tamanho is not None and (not tamanho.isdigit() or int(tamanho) > self.maximo):
            resposta = JSONResponse(status_code=413, content={"detail": "Arquivo ou requisição grande demais."})
            return await resposta(scope, receive, send)
        recebido = 0

        async def receive_limitado():
            nonlocal recebido
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                recebido += len(mensagem.get("body", b""))
                if recebido > self.maximo:
                    raise ValueError("corpo grande demais")
            return mensagem

        try:
            await self.app(scope, receive_limitado, send)
        except ValueError as e:
            if str(e) != "corpo grande demais":
                raise
            resposta = JSONResponse(status_code=413, content={"detail": "Arquivo ou requisição grande demais."})
            await resposta(scope, receive, send)


def criar_app(database_url: str | None = None) -> FastAPI:
    s = get_settings()
    url = database_url or s.database_url
    if not url.startswith("sqlite") and (s.jwt_secret == CHAVE_PADRAO or len(s.jwt_secret) < 32):
        raise RuntimeError("Defina JWT_SECRET (no mínimo 32 caracteres aleatórios) antes de usar um banco de produção.")
    banco.configurar(url)

    docs = s.docs_publicas
    app = FastAPI(
        title="Minhas Finanças API",
        version="2.1.0",
        description=DESCRICAO,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )

    @app.middleware("http")
    async def cabecalhos_seguranca(request: Request, call_next):
        resposta = await call_next(request)
        for nome, valor in CABECALHOS_SEGURANCA.items():
            resposta.headers.setdefault(nome, valor)
        caminho = request.url.path
        if caminho.startswith("/api/"):
            resposta.headers["Content-Security-Policy"] = CSP_API
            resposta.headers["Cache-Control"] = "no-store"  # dados financeiros nunca ficam em cache
        return resposta

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.lista_cors,
        allow_credentials=False,  # o token vai no cabeçalho Authorization, não em cookie
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )
    app.add_middleware(LimiteCorpo, maximo=s.max_corpo_bytes)

    @app.exception_handler(RequestValidationError)
    async def erro_validacao(_: Request, exc: RequestValidationError) -> JSONResponse:
        erros = []
        for e in exc.errors():
            campo = ".".join(str(p) for p in e.get("loc", [])[1:]) or "dados"
            erros.append({"campo": campo, "mensagem": traduzir_erro(e, campo)})
        detalhe = erros[0]["mensagem"] if erros else "Dados inválidos."
        return JSONResponse(status_code=422, content={"detail": detalhe, "erros": erros})

    @app.get("/api/saude", tags=["Sistema"])
    def saude() -> dict:
        """Usado pela hospedagem para saber se a API está no ar."""
        with banco.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(financas.router)
    app.include_router(conta.router)

    if s.servir_front:
        # Em desenvolvimento, abre tudo em http://localhost:8000. Em produção o front fica no GitHub Pages.
        for pasta in ("css", "js", "icones"):
            if (RAIZ / pasta).is_dir():
                app.mount(f"/{pasta}", StaticFiles(directory=RAIZ / pasta), name=pasta)
        for arquivo in ("index.html", "manifest.webmanifest", "sw.js"):
            if (RAIZ / arquivo).exists():
                app.add_api_route(
                    "/" if arquivo == "index.html" else f"/{arquivo}",
                    (lambda caminho=RAIZ / arquivo: FileResponse(caminho)),
                    include_in_schema=False,
                )
    return app


app = criar_app()
