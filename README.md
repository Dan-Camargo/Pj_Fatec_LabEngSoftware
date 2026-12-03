# AlgoViz - Visualizador de Algoritmos

## Descrição
AlgoViz é uma plataforma web para visualização e demonstração de algoritmos de ordenação e estruturas de dados. Permite que administradores cadastrem novos algoritmos, usuários possam executá-los com dados personalizados e visualizem os resultados em tempo real.

## Funcionalidades

- **Autenticação de usuários** - Login/register com papel (Aluno/Admin)
- **Cadastro de algoritmos** - Administradores podem criar novos algoritmos de ordenação
- **Execução de algoritmos** - Usuários podem executar algoritmos com entradas personalizadas
- **Visualização de execuções** - Histórico de execuções com métricas (comparações, trocas, tempo)
- **Feed de posts** - Comunidade pode comentar e curtir posts sobre algoritmos
- **Institucional** - Licenças institucionais com múltiplas contas

## Instalação

### Pré-requisitos

- Python 3.11+
- PostgreSQL 13+
- Git

### Backend

1. Clone o repositório:
   ```bash
   git clone https://github.com/Dan-Camargo/Pj_Fatec_LabEngSoftware.git
   cd Pj_Fatec_LabEngSoftware
   ```

2. Crie e ative o ambiente virtual:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```

4. Configure as variáveis de ambiente:
   ```bash
   export PGHOST=seu-servidor-postgres
   export PGPORT=5432
   export PGDATABASE=algoviz
   export PGUSER=adminalgo
   export PGPASSWORD=sua_senha
   export FLASK_SECRET=sua_chave_secreta
   ```

5. Execute as migrações de banco:
   ```bash
   python migrate.py
   ```

6. Rode o aplicativo:
   ```bash
   python app.py
   ```

O servidor estará disponível em `http://localhost:5000`.

### Deploy no Azure

Para deploy no Azure App Service:

1. Configure as variáveis de ambiente no Azure App Service:
   - `PGHOST`: hostname do PostgreSQL Flexible Server
   - `PGUSER`: usuário do banco
   - `PGPASSWORD`: senha do banco
   - `PGDATABASE`: nome do banco (algoviz)
   - `GIPHY_API_KEY`: chave da API GIPHY (para busca de GIFs)
   - `SCM_DO_BUILD_DURING_DEPLOYMENT=true`

2. Certifique-se de que o PostgreSQL aceita conexões públicas do Azure:
   - No Portal do Azure: PostgreSQL → Networking → "Allow public access from any Azure service"

3. O workflow GitHub Actions já está configurado em `.github/workflows/deploy.yml`

### Variáveis de Ambiente Obrigatórias

| Variável | Descrição |
|---|---|
| `PGHOST` | Host do PostgreSQL |
| `PGUSER` | Usuário do PostgreSQL |
| `PGPASSWORD` | Senha do PostgreSQL |
| `PGDATABASE` | Nome do banco de dados |
| `FLASK_SECRET` | Chave secreta do Flask |
| `GIPHY_API_KEY` | Chave da API GIPHY (opcional, para busca de GIFs) |

## API Principal

### Autenticação

- `POST /api/login` - Login de usuário
- `POST /api/register` - Registro de nova conta (papel 'Aluno' por padrão)
- `GET /api/me` - Retorna dados do usuário logado
- `POST /api/logout` - Logout

### Conta de Usuário

- `POST /api/account/password` - Alterar senha
- `DELETE /api/account` - Excluir conta própria (admin restricted)

### Algoritmos (Admin)

- `GET /api/algorithms` - Listar todos os algoritmos cadastrados
- `POST /api/algorithms` - Criar novo algoritmo (admin apenas)
- `PUT /api/algorithms/:id` - Atualizar algoritmo (admin apenas)
- `DELETE /api/algorithms/:id` - Excluir algoritmo (admin apenas)

### Posts e Comunidade

- `GET /api/posts` - Listar posts (ordenados por pinned primeiro)
- `POST /api/posts` - Criar novo post
- `GET /api/posts/:id` - obter post específico
- `PUT /api/posts/:id/pin` - Fixar/desfixar post (admin apenas)
- `DELETE /api/posts/:id` - Excluir post (admin apenas)
- `POST /api/posts/:id/like` - Curtir/descurtir post

### Institucional (Licença)

- `GET /api/institution/accounts` - Listar contas da licença (admin titular)
- `POST /api/institution/accounts` - Criar conta subordinada (admin titular)
- `DELETE /api/institution/accounts/:id` - Remover conta subordinada (admin titular)

### Busca de GIFs

- `GET /api/gifs/search?q=TERMO` - Buscar GIFs na GIPHY

## Testes

Para rodar os testes unitários:

```bash
python -m pytest tests/
```

Os testes cobrem (CT-01 a CT-09):
- CT-01: Cadastro de novo usuário
- CT-02: Login e logout
- CT-03: Criar post como usuário comum
- CT-04: Admin fixar post
- CT-05: Busca de GIFs
- CT-06: Plano premium/institucional
- CT-07: Limite de contas institucionais
- CT-08: Personalização de ícone/cor/fonte
- CT-09: Rodar migrações de banco

## Licença

Este projeto está licenciado sob a licença MIT - veja o arquivo [LICENSE](LICENSE) para detalhes.