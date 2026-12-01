# Deploy no Azure

O deploy usa Azure App Service (Linux/Python) e Azure Database for PostgreSQL Flexible Server. O App Service fornece HTTPS e elimina o deploy por SSH na EC2. O workflow em `.github/workflows/deploy.yml` valida o codigo em PRs e publica na Azure quando ha push em `main`.

## Recursos Azure

Crie os recursos na mesma regiao para reduzir latencia:

1. Crie um Azure Database for PostgreSQL Flexible Server, PostgreSQL 16, tier Burstable e armazenamento minimo. Desative alta disponibilidade para este projeto. Crie o banco `algoviz`.
2. Habilite acesso de rede para o App Service. Para um projeto estudantil, a regra temporaria "Allow public access from any Azure service" funciona; se possivel, restrinja depois aos IPs de saida do seu App Service.
3. Crie um Web App Linux com Python 3.12 e um App Service Plan compativel com seu credito. O plano F1 pode servir para demonstracao, mas pode ter limite de CPU e hibernacao.
4. No Web App, configure o startup command como `gunicorn --bind=0.0.0.0 --timeout 600 app:app`.
5. Ative **HTTPS Only** no Web App.
6. Em **Settings > Environment variables**, configure estes App Settings:

| Nome | Valor |
| --- | --- |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `1` |
| `PGHOST` | Hostname do PostgreSQL Flexible Server |
| `PGPORT` | `5432` |
| `PGDATABASE` | `algoviz` |
| `PGUSER` | `adminalgo` (usuario administrador criado no PostgreSQL Azure) |
| `PGPASSWORD` | Senha do PostgreSQL |
| `PGSSLMODE` | `require` |
| `FLASK_SECRET` | Segredo aleatorio longo, por exemplo `python -c "import secrets; print(secrets.token_hex(32))"` |
| `ADMIN_INITIAL_PASSWORD` | Senha inicial forte para a conta raiz `algoviz` |
| `GIPHY_API_KEY` | Chave da API GIPHY para habilitar a busca de GIFs no editor |

O app e `migrate.py` leem `PG*` do ambiente. O PostgreSQL exige TLS; `PGSSLMODE=require` configura o libpq/psycopg2. Defina `ADMIN_INITIAL_PASSWORD` antes do primeiro deploy para nao usar a senha de desenvolvimento `algoviz`. Ela so e usada quando a conta raiz ainda nao existe; mudar o App Setting depois nao troca a senha de uma conta ja criada.

A busca de GIFs usa a API GIPHY no servidor. Cadastre a chave de desenvolvedor GIPHY como App Setting `GIPHY_API_KEY`; ela nao e enviada ao navegador. Sem essa configuracao, o restante do editor e a publicacao de posts continuam funcionando.

## GitHub Actions

No repositorio, em **Settings > Environments > Actions-CD > Environment secrets**, adicione:

- `AZURE_WEBAPP_NAME`: nome exato do Web App (`projeto-sandra`).
- `AZURE_WEBAPP_PUBLISH_PROFILE`: XML do publish profile baixado na pagina **Overview** do Web App.

Para Linux, se o download do publish profile estiver desabilitado, habilite a autenticacao basica de publicacao conforme a configuracao do App Service e defina `WEBSITE_WEBDEPLOY_USE_SCM=true` antes de baixar o profile. Guarde o XML apenas no secret do GitHub.

O workflow usa o ambiente GitHub `Actions-CD`. Abra um PR para `main` para executar a validacao. Depois do merge em `main`, publica o pacote no Azure. O startup do `app.py` aplica as migrations pendentes.

## Banco novo, sem restaurar AWS

Como os dados antigos nao serao recuperados, crie o banco `algoviz` vazio. No primeiro startup, `app.py` aplica as migrations pendentes, incluindo monetizacao (`006`) e posts fixados (`007`), e cria a conta raiz `algoviz`; a senha vem de `ADMIN_INITIAL_PASSWORD`. Nenhum dado ou conta da AWS sera copiado.

Confira o custo estimado de App Service e PostgreSQL no Cost Management do Azure; o credito Azure for Students e limitado e os recursos podem continuar cobrando quando o credito acabar.
