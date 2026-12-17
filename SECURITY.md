# Segurança

## Como reportar uma vulnerabilidade

Se você encontrar uma falha de segurança, **não abra uma issue pública**. Use a aba
**Security > Report a vulnerability** deste repositório (relato privado do GitHub).
Respondo em até 7 dias.

## O que o projeto faz para proteger os dados

**Contas e acesso**
- Senhas guardadas com bcrypt (custo 12), nunca em texto. Mínimo de 8 caracteres com letras e números,
  recusa senhas muito comuns e senhas iguais ao e-mail.
- Login com proteção contra força bruta: bloqueio de 15 minutos após 5 erros, por e-mail e por IP.
  O IP é lido de forma que o cliente não consegue falsificar (o primeiro item do X-Forwarded-For é ignorado).
- O login leva o mesmo tempo com e-mail existente ou não, para não revelar quem tem conta.
- Limite de cadastros por IP, de importações por conta e de tentativas de senha em ações sensíveis.
- Tokens JWT com algoritmo fixo (HS256), audiência e validade conferidas. Trocar a senha ou usar
  "Sair de todos os aparelhos" invalida na hora todos os tokens antigos.

**Dados**
- Cada consulta filtra pelo dono do dado. Acessar o registro de outra pessoa devolve 404.
- Consultas ao banco feitas pelo ORM (SQLAlchemy), sem SQL montado com texto do usuário.
- Excluir a conta apaga tudo em cascata (LGPD). Exportação em CSV protegida contra injeção de fórmulas.

**Servidor e navegador**
- Cabeçalhos de segurança: HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy,
  Permissions-Policy e CSP restritiva nas respostas da API. Respostas da API com `Cache-Control: no-store`.
- CORS liberado só para o domínio do site.
- Requisições maiores que 3 MB são recusadas antes de serem lidas.
- Documentação interativa (/docs) desligada em produção. Container roda sem root.
- Site com Content-Security-Policy: só executa scripts do próprio domínio e só conversa com a API oficial.
  Todo texto digitado é escapado antes de ir para a tela (proteção contra XSS).

**Processo**
- Testes automatizados de segurança (tokens forjados, força bruta, cabeçalhos, isolamento entre contas).
- CodeQL analisa o código a cada push. pip-audit verifica vulnerabilidades conhecidas nas dependências.
- Dependabot abre atualizações automaticamente.
