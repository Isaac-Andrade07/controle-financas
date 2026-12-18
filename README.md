# Minhas Finanças

![CI](https://github.com/Isaac-Andrade07/controle-financas/actions/workflows/ci.yml/badge.svg)

Controle financeiro pessoal em que cada pessoa tem a própria conta. Receitas, despesas, metas e categorias ficam guardadas em um banco PostgreSQL na nuvem: dá para trocar de celular ou de computador e continuar de onde parou. O site também pode ser instalado como aplicativo no celular.

**Acesse:** https://isaac-andrade07.github.io/controle-financas/

## Telas

![Visão geral do mês](capturas/painel.jpg)

![Lista de transações](capturas/transacoes.jpg)

<p align="center"><img src="capturas/celular.jpg" width="560" alt="Entrada e visão geral no celular"></p>

## Funcionalidades

**Conta**
- Cadastro e login com e-mail e senha
- Sessão mantida por 30 dias no aparelho
- Troca de senha e exclusão da conta com todos os dados
- Quem testou sem conta não perde nada: ao criar a conta, os dados do navegador são levados para ela

**Seus dados nunca ficam presos**
- Backup completo em JSON, que pode ser importado de novo
- Planilha CSV com todas as transações, pronta para o Excel
- Importar o mesmo backup duas vezes não duplica registros

**Finanças**
- Receitas e despesas com categoria, filtros por mês, tipo, categoria e busca
- Resumo do mês: receitas, despesas, saldo e taxa de economia
- Gráficos de receitas e despesas dos últimos 6 meses e de gastos por categoria
- Metas com prazo, aportes e retiradas, e cálculo de quanto guardar por mês

**Aplicativo instalável**
- Pode ser adicionado à tela inicial do celular ou do computador
- Abre a tela mesmo sem internet; os dados financeiros nunca ficam em cache

## Arquitetura

```
Navegador / app instalado (GitHub Pages)
  HTML, CSS e JavaScript
        |
        |  HTTPS + token JWT
        v
API em Python (FastAPI, no Render)
  autenticação, regras de negócio, validação
        |
        v
PostgreSQL (Neon)
  usuarios -> categorias, transacoes, metas
```

## Segurança e privacidade

- **Isolamento entre contas:** toda consulta filtra pelo usuário logado. Tentar acessar ou alterar o registro de outra pessoa devolve 404, como se ele não existisse. Isso é coberto por testes para cada tipo de operação.
- **Senhas:** guardadas apenas como hash bcrypt. Mínimo de 8 caracteres com letras e números; senhas muito comuns ou iguais ao e-mail são recusadas.
- **Força bruta:** bloqueio de 15 minutos depois de 5 senhas erradas (por e-mail e por IP), limite de cadastros por IP e de tentativas de senha em ações sensíveis. O IP é lido de um jeito que o cliente não consegue falsificar.
- **Login:** mesmo tempo de resposta para e-mail existente ou não, para não revelar quem tem conta.
- **Tokens:** JWT com algoritmo, audiência e validade conferidos. Trocar a senha, usar "Sair de todos os aparelhos" ou excluir a conta invalida na hora todos os tokens antigos.
- **Cabeçalhos e navegador:** HSTS, CSP, X-Frame-Options, nosniff e `Cache-Control: no-store` na API; CSP no site, que só roda scripts próprios e só conversa com a API oficial. Textos digitados são escapados antes de ir para a tela (contra XSS).
- **Servidor:** CORS só para o domínio do site, limite de 3 MB por requisição, `/docs` desligado em produção e container sem root.
- **Automação:** testes de segurança no CI, CodeQL a cada push, pip-audit nas dependências e Dependabot. Detalhes em [SECURITY.md](SECURITY.md).
- **LGPD:** política de privacidade no cadastro, exportação de todos os dados e exclusão definitiva da conta, feita pelo próprio banco com `ON DELETE CASCADE`.
- **Dinheiro em centavos:** valores guardados como inteiros, sem erro de arredondamento.
- **CSV seguro:** textos que começam com `=`, `+`, `-` ou `@` são escapados para o Excel não os executar como fórmula.

## API

Documentação interativa (Swagger) em `/docs` quando a API roda localmente (em produção fica desligada).

| Método | Rota | Descrição |
|---|---|---|
| POST | `/api/auth/registrar` | Cria a conta (já com categorias padrão) |
| POST | `/api/auth/login` | Login (OAuth2, devolve o token) |
| GET | `/api/auth/eu` | Dados de quem está logado |
| GET, POST | `/api/categorias` | Lista e cria categorias |
| DELETE | `/api/categorias/{id}` | Exclui (se não estiver em uso) |
| GET, POST | `/api/transacoes` | Lista com filtros e cria |
| PUT, DELETE | `/api/transacoes/{id}` | Edita e exclui |
| GET, POST | `/api/metas` | Lista e cria metas |
| POST | `/api/metas/{id}/aporte` | Guarda ou retira dinheiro |
| DELETE | `/api/metas/{id}` | Exclui a meta |
| GET | `/api/resumo?mes=AAAA-MM` | Resumo e evolução de 6 meses |
| GET | `/api/conta/backup` | Backup completo em JSON |
| GET | `/api/conta/exportar.csv` | Planilha com as transações |
| POST | `/api/conta/importar` | Importa um backup |
| PUT | `/api/conta/senha` | Troca a senha (encerra as sessões dos outros aparelhos) |
| POST | `/api/conta/sair-de-todos` | Encerra a sessão em todos os aparelhos |
| POST | `/api/conta/excluir` | Exclui a conta e todos os dados |

## Como rodar localmente

Requisitos: Python 3.12 ou superior e Node.js 20 (só para os testes do front-end).

```bash
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

alembic upgrade head             # cria o banco SQLite local
uvicorn app.main:app --reload    # abra http://localhost:8000
```

Em desenvolvimento a própria API entrega o site. Em produção, o site fica no GitHub Pages e a API no Render, com o PostgreSQL no Neon.

## Testes

```bash
pytest          # API: 36 testes (SQLite por padrão; PostgreSQL com TEST_DATABASE_URL)
npm test        # regras do front-end e modo demonstração
ruff check .
```

O GitHub Actions roda os testes com SQLite e com PostgreSQL, confere se as migrações batem com os modelos e compila a imagem Docker.

## Estrutura

```
app/            API: configuração, modelos, schemas, segurança e rotas
alembic/        migrações do banco
tests/          testes da API (pytest) e do front-end (node:test)
js/ css/        front-end
icones/         ícones do aplicativo instalável
sw.js           service worker (app instalável e tela offline)
Dockerfile      imagem usada no deploy
render.yaml     configuração do Render
```

## Tecnologias

Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Pydantic, JWT, bcrypt, pytest, JavaScript (módulos ES), Canvas, PWA (manifest e service worker), Docker, GitHub Actions, Render, Neon e GitHub Pages.

## Licença

MIT
