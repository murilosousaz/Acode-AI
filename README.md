# AcodeAI

Tutor de estudos com IA para vestibulares (ENEM, FUVEST e outros), construído com **FastAPI, MongoDB Atlas Vector Search e Ollama**. O sistema usa RAG (*Retrieval-Augmented Generation*): extrai texto de PDFs, divide o conteúdo em trechos, gera embeddings e recupera os trechos mais relevantes para fundamentar as respostas do tutor.

O projeto inclui uma interface web em HTML/CSS/JavaScript, cadastro e login com JWT, conversas persistidas e uma biblioteca de materiais privada por usuário.

> **Importante:** o AcodeAI não depende de uma API paga de IA. Os modelos de chat e embeddings são executados localmente pelo Ollama. A primeira instalação precisa baixar as imagens Docker e os modelos, portanto exige internet e espaço em disco. Depois dos downloads, o uso dos modelos pode ocorrer localmente.

## Sumário

- [1. Funcionalidades](#1-funcionalidades)
- [2. Arquitetura](#2-arquitetura)
- [3. Requisitos](#3-requisitos)
- [4. Configuração inicial](#4-configuração-inicial)
- [5. Executar localmente](#5-executar-localmente)
- [6. Executar tudo com Docker Compose](#6-executar-tudo-com-docker-compose)
- [7. Primeiro acesso e autenticação](#7-primeiro-acesso-e-autenticação)
- [8. Interface web](#8-interface-web)
- [9. Adicionar materiais PDF](#9-adicionar-materiais-pdf)
- [10. Endpoints da API](#10-endpoints-da-api)
- [11. Configurações de ambiente](#11-configurações-de-ambiente)
- [12. Deploy em VPS](#12-deploy-em-vps)
- [13. Testes](#13-testes)
- [14. Solução de problemas](#14-solução-de-problemas)
- [15. Segurança, dados e limitações](#15-segurança-dados-e-limitações)

## 1. Funcionalidades

- Cadastro, login e autenticação por token JWT.
- Tutor de estudos com respostas fundamentadas nos materiais indexados.
- Respostas em streaming (SSE), exibidas conforme são geradas.
- Histórico de conversas persistido no MongoDB e associado à conta autenticada.
- Upload de vários PDFs pela interface web.
- Biblioteca de materiais individual por usuário: um usuário não consulta os documentos de outro.
- Filtro de perguntas por matéria e exibição das fontes recuperadas.
- Fallback de busca na web (DuckDuckGo): quando a biblioteca local não tem material relevante, a API busca páginas na internet e usa o conteúdo como contexto da resposta.
- Interface responsiva, em português, com suporte a tema claro/escuro.
- Limite de requisições por IP configurável.

## 2. Arquitetura

```text
Navegador
   │
   ▼
Frontend estático (frontend/)
   │ HTTP / SSE + JWT
   ▼
FastAPI (porta 8000)
   ├── Autenticação e autorização (JWT)
   ├── Casos de uso / regras da aplicação
   ├── Ollama ── modelo de chat
   │          └─ modelo de embeddings
   └── MongoDB Atlas Local ou MongoDB Atlas
                  ├── usuários
                  ├── sessões e mensagens
                  └── document_chunks + índice vetorial
```

A API serve o frontend na mesma origem por padrão: acessar `http://localhost:8000/` abre a aplicação. Não é necessário executar um servidor Node nem fazer build do frontend.

A organização do backend segue camadas inspiradas em DDD:

```text
src/
├── domain/             # Entidades, value objects, portas e contratos
├── app/                # Casos de uso e DTOs
├── infrastructure/     # MongoDB, Ollama, PDF, segurança e configurações
├── presentation/api/   # Rotas, schemas, dependências e erros HTTP
└── bootstrap.py        # Composição das dependências

frontend/               # HTML, CSS, JavaScript e bibliotecas locais
scripts/                # Índice vetorial, ingestão de PDFs e verificações
 tests/                 # Testes do backend, frontend e E2E
 data/raw_pdfs/          # Diretório usado pela ingestão em lote
```

## 3. Requisitos

### Para executar a API localmente

- Linux, macOS ou Windows com WSL2.
- **Python 3.13** (versão indicada em `.python-version`).
- [uv](https://docs.astral.sh/uv/) para instalar e executar as dependências Python.
- [Ollama](https://ollama.com/download) instalado e em execução.
- MongoDB compatível com Atlas Vector Search. Para desenvolvimento, pode ser iniciado pelo serviço `mongodb` do `docker-compose.yml`.
- Memória, CPU e armazenamento suficientes para os modelos escolhidos. O modelo recomendado neste guia é `llama3.2:3b`, uma opção mais leve para começar. O consumo real depende do contexto, quantização e hardware.

### Para executar tudo em containers

- [Docker Engine](https://docs.docker.com/engine/install/) e Docker Compose v2 (`docker compose`).
- Internet no primeiro build e na primeira obtenção dos modelos Ollama.
- Espaço em disco para as imagens, banco de dados e modelos.

Não é necessário instalar Python, uv, MongoDB ou Ollama no host quando todos os serviços forem executados pelo Compose.

## 4. Configuração inicial

### 4.1 Obter o projeto

Clone o repositório ou entre na pasta onde o projeto já está disponível:

```bash
git clone <URL_DO_REPOSITORIO>
cd AcodeAI
```

Se você já possui o código, apenas execute `cd` para a raiz do projeto (a pasta que contém `pyproject.toml`, `docker-compose.yml` e `README.md`).

### 4.2 Criar o arquivo `.env`

```bash
cp .env.example .env
```

Gere uma chave JWT aleatória:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Edite o arquivo `.env` e substitua `JWT_SECRET_KEY` pelo valor gerado. A chave precisa ter pelo menos 32 caracteres. Não compartilhe esse valor nem o envie ao Git.

Exemplo das configurações principais:

```dotenv
MONGO_URI="mongodb://admin:admin@localhost:27017/?authSource=admin&directConnection=true"
MONGO_DB_NAME="acode-ai"
MONGO_ROOT_USERNAME="admin"
MONGO_ROOT_PASSWORD="admin"

AUTH_REQUIRED=true
JWT_SECRET_KEY="COLE_AQUI_UMA_CHAVE_ALEATORIA_FORTE"
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
PASSWORD_MIN_LENGTH=12

OLLAMA_BASE_URL="http://localhost:11434/v1"
OLLAMA_CHAT_MODEL="llama3.2:3b"
OLLAMA_EMBEDDING_MODEL="nomic-embed-text"
EMBEDDING_DIMENSIONS=768
```

As credenciais `admin/admin` são apenas valores de exemplo para desenvolvimento local. Troque-as por uma senha forte, especialmente se a porta do MongoDB ficar acessível pela rede. Se mudar as credenciais, atualize também `MONGO_URI` para que usuário e senha correspondam.

> **Atenção às portas:** se já houver MongoDB ou Ollama instalado no computador, as portas padrão `27017` e `11434` podem estar ocupadas. As portas publicadas pelo Compose podem ser alteradas com `MONGO_PORT` e `OLLAMA_PORT`; isso muda a porta no host, não a comunicação interna entre os containers. Consulte [Solução de problemas](#14-solução-de-problemas).

## 5. Executar localmente

Neste modo, a **API roda diretamente no Python**, o **Ollama roda no host** e o **MongoDB roda em container**. É uma configuração útil para desenvolvimento, depuração e hot reload.

### Passo 1 — Instalar as dependências Python

Instale o uv conforme a documentação oficial e, na raiz do projeto, execute:

```bash
uv sync
```

O comando cria o ambiente virtual e instala as dependências definidas em `uv.lock`.

### Passo 2 — Iniciar o MongoDB

Com Docker e Compose instalados:

```bash
docker compose up -d mongodb
```

Verifique se o container está saudável:

```bash
docker compose ps mongodb
docker compose logs -f mongodb
```

O banco fica persistido no volume Docker `mongo_data`. Para a configuração padrão, a API local conecta em `localhost:27017` por meio de `MONGO_URI` no `.env`.

### Passo 3 — Iniciar o Ollama e baixar os modelos

Inicie o serviço Ollama no host. Em sistemas com systemd:

```bash
sudo systemctl enable --now ollama
```

Se a sua instalação não disponibilizar o serviço systemd, inicie manualmente em outro terminal:

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve
```

Em um segundo terminal, baixe os modelos configurados no `.env`:

```bash
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

Neste guia, use `llama3.2:3b` como modelo de conversa. Confirme que o `.env` contém `OLLAMA_CHAT_MODEL=llama3.2:3b`; o serviço `ollama-pull` usa essa variável para baixar o modelo no modo Docker. O modelo `nomic-embed-text` continua responsável pelos embeddings.

Confira se estão disponíveis:

```bash
ollama list
```

O `OLLAMA_CONTEXT_LENGTH=8192` aumenta o contexto disponível ao modelo. Se iniciar o Ollama pelo serviço systemd, configure essa variável no serviço conforme a documentação do Ollama/distribuição; a variável definida apenas no terminal não altera um serviço já em execução.

Se escolher outro modelo de embeddings, ajuste `EMBEDDING_DIMENSIONS` para a dimensão que ele produz e recrie o índice vetorial. O modelo padrão `nomic-embed-text` usa 768 dimensões.

### Passo 4 — Criar ou atualizar o índice vetorial

Com MongoDB e Ollama disponíveis, execute:

```bash
uv run python -m scripts.create_vector_index
```

O script garante a existência da coleção `document_chunks` e solicita a criação ou atualização do índice `vector_index`, com os campos de vetor e filtros de matéria e proprietário (`metadata.owner_id`). Aguarde a conclusão indicada no terminal antes de ingerir materiais.

> Se estiver usando uma instalação MongoDB que não implemente a API de Search Index do Atlas, o comando poderá falhar. O modo de busca vetorial deste projeto requer suporte compatível com Atlas Vector Search; o MongoDB Community padrão não oferece necessariamente essa funcionalidade.

### Passo 5 — Iniciar a API

```bash
uv run uvicorn src.presentation.api.main:app --reload --host 0.0.0.0 --port 8000
```

A opção `--reload` reinicia a API quando arquivos Python são alterados. Para desenvolvimento apenas na própria máquina, você também pode usar `--host 127.0.0.1`.

### Passo 6 — Abrir a aplicação

Acesse:

- Aplicação: <http://localhost:8000/>
- Documentação Swagger: <http://localhost:8000/docs>
- OpenAPI: <http://localhost:8000/openapi.json>
- Liveness: <http://localhost:8000/health>
- Readiness: <http://localhost:8000/health/ready>

O endpoint `/health` verifica se a API está respondendo. `/health/ready` verifica dependências, incluindo MongoDB e Ollama; deve retornar `200` quando os serviços estiverem prontos.

## 6. Executar tudo com Docker Compose

Neste modo, MongoDB, Ollama, download dos modelos e API são executados em containers. O frontend é servido pela própria API.

### Passo 1 — Configurar o ambiente

Na raiz do projeto:

```bash
cp .env.example .env
```

Gere uma chave JWT e configure `JWT_SECRET_KEY` no `.env`, como explicado na seção [Configuração inicial](#42-criar-o-arquivo-env). Revise também as credenciais do MongoDB.

### Passo 2 — Construir e iniciar os serviços

```bash
docker compose up -d --build
```

O Compose inicia os serviços nesta ordem lógica:

1. `mongodb`: banco local com volume persistente.
2. `ollama`: servidor de modelos com volume persistente.
3. `ollama-pull`: aguarda o Ollama ficar saudável e baixa o modelo de chat e o de embeddings.
4. `api`: aguarda o MongoDB saudável e a conclusão bem-sucedida do download dos modelos; depois inicia o FastAPI.

Na primeira execução, o download das imagens e dos modelos pode demorar. A API só inicia depois que `ollama-pull` termina com sucesso.

### Passo 3 — Acompanhar os serviços

```bash
docker compose ps
docker compose logs -f mongodb
docker compose logs -f ollama
docker compose logs -f ollama-pull
docker compose logs -f api
```

Para acompanhar todos os serviços:

```bash
docker compose logs -f
```

### Passo 4 — Criar/atualizar o índice vetorial

Depois que o MongoDB estiver ativo, execute o script dentro do container da API:

```bash
docker compose run --rm --no-deps api python -m scripts.create_vector_index
```

Esse comando cria um container temporário usando a imagem da API e a configuração de rede do Compose. Não inicia uma segunda API persistente.

### Passo 5 — Acessar

Abra <http://localhost:8000/>. Os demais endereços úteis são `/docs`, `/health` e `/health/ready`.

### Comandos de operação

```bash
# Parar os containers, preservando os dados dos volumes
docker compose down

# Iniciar novamente
docker compose up -d

# Reconstruir a imagem da API após mudanças no código
docker compose up -d --build api

# Ver estado e logs
docker compose ps
docker compose logs -f api
```

Para apagar também os dados persistidos do MongoDB e os modelos baixados pelo Ollama:

```bash
docker compose down -v
```

> **Atenção:** `down -v` apaga os volumes `mongo_data` e `ollama_data`. Isso remove o banco local, contas, conversas, materiais indexados e modelos baixados. Faça backup antes.

### Usar Ollama já instalado no host

Se o Ollama já estiver instalado e ocupando a porta `11434`, há conflito com a publicação de porta do serviço `ollama` do Compose. Escolha uma das opções:

- **Recomendado para o modo totalmente containerizado:** pare temporariamente o Ollama do host e mantenha `OLLAMA_PORT=11434` (ou deixe o padrão).
- **Se quiser manter o Ollama do host:** use o modo [Executar localmente](#5-executar-localmente), em que a API usa `http://localhost:11434/v1` e o Compose sobe apenas o MongoDB.

Alterar `OLLAMA_PORT` apenas muda a porta publicada no host; não faz a API do Compose usar o Ollama do host. Dentro do Compose, a API e o serviço de download usam o nome DNS interno `ollama:11434`.

## 7. Primeiro acesso e autenticação

Com a API em execução:

1. Abra <http://localhost:8000/>.
2. Crie uma conta na tela de cadastro.
3. Use o e-mail e a senha para entrar.
4. Acesse a aba **Tutor** para conversar ou **Meus materiais** para enviar PDFs.

A senha precisa ter pelo menos o número de caracteres definido em `PASSWORD_MIN_LENGTH` (12 por padrão). O cadastro retorna um token JWT; a interface o utiliza nas chamadas autenticadas. Quando o token expira, faça login novamente.

### Criar conta pela API (opcional)

```bash
curl -i -X POST http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"aluno@example.com","password":"uma-senha-forte-com-12-caracteres"}'
```

A resposta contém `access_token`, `token_type`, `expires_in` e os dados básicos do usuário. Para login:

```bash
curl -i -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"aluno@example.com","password":"uma-senha-forte-com-12-caracteres"}'
```

O status da autenticação pode ser consultado em `GET /api/v1/auth/status`. Para validar o usuário autenticado, use `GET /api/v1/auth/me` com `Authorization: Bearer <access_token>`.

### Sessão no navegador e renovação da chave JWT

O frontend mantém o access token na `sessionStorage` com a chave `acodeai:access_token` e o identificador do usuário em `acodeai:user_id`. O token é enviado nas chamadas autenticadas pelo cabeçalho `Authorization: Bearer <access_token>`. Não use `acodeai_token`: esse não é o nome da chave usado pelo frontend atual.

Para conferir a sessão no console do navegador (`F12` → **Console**) sem imprimir o segredo do token:

```javascript
const token = sessionStorage.getItem("acodeai:access_token");
console.log("Token disponível:", Boolean(token));
```

Para validar a sessão:

```javascript
fetch("/api/v1/auth/me", {
  headers: { Authorization: `Bearer ${sessionStorage.getItem("acodeai:access_token")}` }
}).then(async response => ({
  status: response.status,
  body: await response.json()
})).then(console.log);
```

Uma resposta HTTP `200` confirma que o token atual foi aceito. `401` indica token ausente, inválido ou expirado; faça login novamente.

Se precisar **rotacionar `JWT_SECRET_KEY`**, gere um segredo novo no servidor e atualize `.env`:

```bash
JWT_SECRET="$(openssl rand -hex 32)"
if grep -q '^JWT_SECRET_KEY=' .env; then
  sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${JWT_SECRET}|" .env
else
  printf '\nJWT_SECRET_KEY=%s\n' "$JWT_SECRET" >> .env
fi
unset JWT_SECRET
```

Reconstrua/recrie a API para carregar a nova configuração:

```bash
docker compose up -d --build --force-recreate api
```

A rotação invalida **todos os access tokens emitidos com a chave anterior**. Todos os usuários precisarão entrar novamente. Ela não apaga contas, conversas ou materiais, e não exige reingestão de PDFs nem recriação do índice vetorial. Não gere uma nova chave a cada falha de chat: primeiro confira o status de `/api/v1/auth/me` e os logs da API.

## 8. Interface web

O frontend é servido diretamente pelo FastAPI. Não há etapa de compilação, bundler ou servidor Node obrigatório para executar a aplicação. Os arquivos ficam em `frontend/` e são entregues pela mesma origem da API.

### Principais áreas

- **Autenticação:** telas de cadastro e login; o acesso às áreas privadas depende de uma sessão autenticada.
- **Tutor:** conversa com o modelo local, seleção de matéria, histórico de mensagens e apresentação das fontes recuperadas pelo RAG.
- **Meus materiais:** seleção ou arraste de PDFs, definição de matéria e título, fila de envio e retorno do processamento.
- **Tema e responsividade:** interface em português, layout adaptável a desktop e dispositivos móveis e suporte aos temas claro/escuro.

A atualização visual mais recente aprimora a hierarquia de informações, navegação, cartões de sugestões, área de conversa, formulários de autenticação e experiência de upload. A lógica de autenticação, chamadas à API, streaming e fila de arquivos permanece nos módulos JavaScript do projeto.

### Estrutura do frontend

```text
frontend/
├── index.html              # Aplicação principal
├── config.js               # Configurações do frontend
├── assets/
│   ├── css/app.css         # Estilos e responsividade
│   ├── favicon.svg
│   ├── js/
│   │   ├── api.js          # Cliente HTTP e envio do JWT
│   │   ├── auth.js         # Cadastro, login e sessão
│   │   ├── chat.js         # Conversa e streaming SSE
│   │   ├── materials.js    # Biblioteca e upload de PDFs
│   │   ├── upload-queue.js # Fila de arquivos
│   │   ├── markdown.js     # Renderização de mensagens
│   │   ├── math.js         # Renderização matemática
│   │   ├── tabs.js         # Navegação entre áreas
│   │   └── dom.js          # Utilitários de interface
│   └── vendor/             # Bibliotecas de frontend empacotadas
└── THIRD_PARTY.md          # Avisos/licenças de dependências frontend
```

### Personalização e desenvolvimento

- Edite `frontend/assets/css/app.css` para alterar cores, espaçamentos, tipografia e breakpoints.
- Edite `frontend/index.html` para alterar a estrutura e os textos da interface.
- Edite os módulos em `frontend/assets/js/` para alterar comportamentos. Evite duplicar chamadas HTTP: utilize o cliente compartilhado em `api.js`, que adiciona o token de autenticação.
- Como o frontend é servido pela API, após alterar arquivos estáticos basta atualizar o navegador. Se estiver usando Docker com os arquivos incorporados à imagem, reconstrua a API:

```bash
docker compose up -d --build api
```

Use `Ctrl + F5` no navegador para evitar carregar CSS/JavaScript antigo do cache.

## 9. Adicionar materiais PDF

### Pela interface web (recomendado)

1. Entre na sua conta.
2. Abra a aba **Meus materiais**.
3. Selecione ou arraste um ou mais arquivos PDF.
4. Escolha a matéria e informe/ajuste o título de cada material.
5. Inicie o envio e aguarde a indexação.

O sistema envia os arquivos individualmente e mostra o estado de cada um. O tamanho máximo padrão é 200 MB por arquivo (`MAX_UPLOAD_MB`). O arquivo precisa conter texto extraível; PDFs que sejam apenas imagens digitalizadas não são processados porque OCR ainda não está implementado.

### Pela linha de comando — um PDF

O script exige o e-mail da conta que será proprietária do material. A conta precisa existir previamente pelo cadastro na aplicação ou pela API.

```bash
uv run python -m scripts.ingest_cli \
  caminho/para/Fisica_Cinematica.pdf \
  Fisica \
  "Cinemática - Capítulo 1" \
  --email aluno@example.com
```

### Pela linha de comando — vários PDFs

Coloque os PDFs em `data/raw_pdfs/`:

```bash
mkdir -p data/raw_pdfs
```

O nome do arquivo determina a matéria e o título. Exemplo: `Fisica_Cinematica.pdf` será associado à matéria `Fisica` e ao título `Fisica Cinematica`.

Execute:

```bash
uv run python -m scripts.ingest_bulks_pdf --email aluno@example.com
```

Arquivos já ingeridos para aquela conta são ignorados. Para reingerir e substituir os chunks correspondentes daquela conta:

```bash
uv run python -m scripts.ingest_bulks_pdf --email aluno@example.com --force
```

### Ingestão pela CLI usando Docker

Para executar a ingestão no ambiente do Compose, monte ou copie os PDFs para um caminho disponível no container. Uma forma simples é usar `docker compose run` com bind mount:

```bash
docker compose run --rm --no-deps \
  -v "$PWD/arquivos-pdf:/arquivos-pdf:ro" \
  api python -m scripts.ingest_cli \
  /arquivos-pdf/Fisica_Cinematica.pdf Fisica "Cinemática" \
  --email aluno@example.com
```

Para ingestão em lote, monte a pasta `data/raw_pdfs` do host no mesmo caminho do container:

```bash
docker compose run --rm --no-deps \
  -v "$PWD/data/raw_pdfs:/app/data/raw_pdfs:ro" \
  api python -m scripts.ingest_bulks_pdf --email aluno@example.com
```

Esses comandos pressupõem que a imagem `api` já foi construída e que MongoDB e Ollama estão ativos. A API temporária usa as configurações de rede do Compose.

## 10. Endpoints da API

A documentação interativa e os schemas completos estão em `http://localhost:8000/docs`.

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/api/v1/auth/register` | Cria uma conta e retorna JWT |
| `POST` | `/api/v1/auth/login` | Autentica e retorna JWT |
| `GET` | `/api/v1/auth/status` | Informa se autenticação é obrigatória |
| `GET` | `/api/v1/auth/me` | Retorna o usuário autenticado |
| `POST` | `/api/v1/chat/messages` | Envia pergunta e recebe resposta e fontes |
| `POST` | `/api/v1/chat/messages/stream` | Envia pergunta e recebe resposta por SSE |
| `GET` | `/api/v1/chat/sessions/{id}` | Consulta histórico da sessão do usuário |
| `DELETE` | `/api/v1/chat/sessions/{id}` | Exclui histórico da sessão do usuário |
| `GET` | `/api/v1/subjects` | Lista matérias disponíveis |
| `POST` | `/api/v1/documents` | Envia PDF para a biblioteca pessoal do usuário |
| `GET` | `/health` | Liveness da API |
| `GET` | `/health/ready` | Verifica disponibilidade das dependências |

### Exemplo de pergunta autenticada

```bash
export ACCESS_TOKEN='COLE_O_TOKEN_JWT_AQUI'

curl -X POST http://localhost:8000/api/v1/chat/messages \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Explique velocidade média com um exemplo.","subject":"Fisica"}'
```

Na primeira pergunta, `session_id` pode ser omitido; a API cria uma sessão e devolve seu identificador. Para continuar a conversa, envie o mesmo `session_id` nas próximas perguntas. O identificador não substitui a autenticação: o acesso à sessão é validado pelo usuário autenticado.

### Exemplo de upload autenticado

```bash
curl -X POST http://localhost:8000/api/v1/documents \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -F 'file=@Fisica_Cinematica.pdf' \
  -F 'subject=Fisica' \
  -F 'title=Cinemática - Capítulo 1'
```

O proprietário é obtido do JWT validado no servidor. Não envie `owner_id` nem chave administrativa: a biblioteca é vinculada automaticamente à conta autenticada.

## 11. Configurações de ambiente

As configurações são lidas do arquivo `.env` (ou de variáveis de ambiente). Os valores abaixo refletem `.env.example` e os padrões do projeto.

| Variável | Padrão / obrigatória | Finalidade |
|---|---|---|
| `MONGO_URI` | Obrigatória | URI de conexão do MongoDB |
| `MONGO_DB_NAME` | `acode-ai` | Nome do banco |
| `MONGO_ROOT_USERNAME` | `admin` no Compose | Usuário inicial do Mongo local |
| `MONGO_ROOT_PASSWORD` | Definir no `.env` para Compose | Senha inicial do Mongo local |
| `MONGO_PORT` | `27017` no Compose | Porta do Mongo publicada no host |
| `OLLAMA_PORT` | `11434` no Compose | Porta do Ollama publicada no host |
| `API_PORT` | `8000` no Compose | Porta da API publicada no host |
| `AUTH_REQUIRED` | `true` | Exige autenticação |
| `JWT_SECRET_KEY` | Obrigatória se auth ativa | Segredo usado para assinar JWT; mínimo 32 caracteres |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Duração do access token |
| `PASSWORD_MIN_LENGTH` | `12` | Tamanho mínimo de senha |
| `CORS_ALLOW_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Origens permitidas, separadas por vírgula |
| `MAX_UPLOAD_MB` | `200` | Tamanho máximo de cada PDF |
| `SERVE_FRONTEND` | `true` | Serve `frontend/` na raiz da API |
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | Endpoint OpenAI-compatível do Ollama; no Compose é sobrescrito para `http://ollama:11434/v1` |
| `OLLAMA_CHAT_MODEL` | `llama3.2:3b` (recomendado neste guia; defina no `.env`) | Modelo de geração de respostas |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Modelo para gerar embeddings |
| `OLLAMA_MAX_TOKENS` | `2048` | Limite de tokens da resposta |
| `OLLAMA_TIMEOUT_SECONDS` | `180` | Timeout das chamadas ao Ollama |
| `OLLAMA_CONTEXT_LENGTH` | `8192` no serviço Compose | Contexto configurado no servidor Ollama |
| `EMBEDDING_DIMENSIONS` | `768` | Dimensão dos vetores; deve corresponder ao modelo e ao índice |
| `EMBEDDING_BATCH_SIZE` | `32` | Textos enviados por chamada ao Ollama na ingestão |
| `EMBEDDING_CONCURRENCY` | `4` | Lotes de embeddings processados em paralelo na ingestão |
| `EMBEDDING_QUERY_PREFIX` | vazio | Prefixo opcional do texto da pergunta |
| `EMBEDDING_DOCUMENT_PREFIX` | vazio | Prefixo opcional do texto indexado |
| `RATE_LIMIT_REQUESTS` | `5` | Número de perguntas por IP na janela |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Janela do rate limit em segundos |
| `WEB_SEARCH_ENABLE` | `false` no código (`true` no `.env.example`) | Ativa o fallback de busca na web |
| `WEB_SEARCH_MAX_RESULTS` | `5` | Páginas buscadas por pergunta no fallback web |

### Sobre as dimensões e os prefixos de embeddings

O modelo padrão `nomic-embed-text` produz embeddings de 768 dimensões. O valor de `EMBEDDING_DIMENSIONS` deve corresponder ao modelo e à definição do índice vetorial.

O projeto permite configurar os prefixos `search_query:` e `search_document:` para o `nomic-embed-text`. Para ativá-los, configure ambos no `.env`:

```dotenv
EMBEDDING_QUERY_PREFIX=search_query:
EMBEDDING_DOCUMENT_PREFIX=search_document:
```

**Ao alterar somente o modelo de chat (`OLLAMA_CHAT_MODEL`), não é necessário recriar o índice nem reingerir os PDFs. Ao alterar o modelo de embeddings ou os prefixos, reingira os materiais da(s) conta(s) afetada(s).** Vetores antigos e novos não devem ser misturados como se tivessem sido produzidos com a mesma configuração. Para reingerir a biblioteca de uma conta:

```bash
uv run python -m scripts.ingest_bulks_pdf --email aluno@example.com --force
uv run python -m scripts.check_embeddings
```

## 12. Deploy em VPS

O Compose pode ser usado em uma VPS Linux. Para produção, não exponha diretamente MongoDB, Ollama ou a porta da API à internet. Publique a aplicação por um proxy reverso com HTTPS.

### Requisitos sugeridos

- VPS Ubuntu Server 24.04 LTS ou distribuição Linux equivalente.
- Docker Engine e plugin Docker Compose v2.
- DNS apontando um domínio/subdomínio para o IP público da VPS.
- RAM e armazenamento compatíveis com o modelo Ollama escolhido. `llama3.2:3b` é mais leve que modelos de 7B, mas ainda exige memória para modelo, contexto, API e banco.

### 12.1 Instalar Docker

Instale Docker Engine e Docker Compose seguindo a documentação oficial para sua distribuição. Valide:

```bash
docker --version
docker compose version
```

### 12.2 Preparar a aplicação

Envie/clonе o projeto para a VPS e entre na pasta:

```bash
git clone <URL_DO_REPOSITORIO> AcodeAI
cd AcodeAI
cp .env.example .env
```

Gere uma chave forte para JWT:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Edite `.env` e configure pelo menos:

```dotenv
MONGO_ROOT_USERNAME=acodeai
MONGO_ROOT_PASSWORD=UMA_SENHA_FORTE_SEM_CARACTERES_ESPECIAIS
JWT_SECRET_KEY=COLE_A_CHAVE_ALEATORIA_GERADA
AUTH_REQUIRED=true
PASSWORD_MIN_LENGTH=12
OLLAMA_CHAT_MODEL=llama3.2:3b
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIMENSIONS=768
API_PORT=127.0.0.1:8000:8000
MONGO_PORT=127.0.0.1:27017:27017
OLLAMA_PORT=127.0.0.1:11434:11434
```

A `MONGO_URI` usada pelo Compose é montada internamente a partir de `MONGO_ROOT_USERNAME` e `MONGO_ROOT_PASSWORD`; mantenha as credenciais consistentes. Se usar caracteres especiais na senha, codifique-os corretamente na URI ou prefira uma senha alfanumérica forte. Não reutilize as credenciais de exemplo.

Os mapeamentos com `127.0.0.1` fazem os serviços ficarem acessíveis apenas localmente na VPS. A API será publicada pelo proxy reverso, e não diretamente na interface pública.

### 12.3 Iniciar e preparar o banco

```bash
docker compose up -d --build

docker compose ps
docker compose logs -f ollama-pull
```

A primeira execução baixa as imagens e os modelos e pode demorar. Depois que o serviço da API estiver ativo, crie o índice vetorial:

```bash
docker compose run --rm --no-deps api python -m scripts.create_vector_index
```

Confira a prontidão:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/ready
```

### 12.4 Configurar HTTPS com Caddy

Instale o Caddy na VPS conforme a documentação oficial e crie `/etc/caddy/Caddyfile`, substituindo `estudos.exemplo.com` pelo seu domínio:

```caddy
estudos.exemplo.com {
    reverse_proxy 127.0.0.1:8000
}
```

Valide e recarregue:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Com DNS correto e as portas TCP 80 e 443 liberadas, o Caddy pode provisionar e renovar certificados TLS automaticamente.

### 12.5 Firewall

Mantenha abertas somente as portas necessárias, normalmente:

- SSH (preferencialmente restrito ao seu IP ou VPN).
- TCP 80 e 443 para HTTP/HTTPS e emissão/renovação de certificados.

Não libere publicamente 27017 (MongoDB), 11434 (Ollama) ou 8000 (API). Verifique também as regras do firewall do provedor da VPS, além do firewall do sistema operacional.

### 12.6 Atualizar a aplicação

Faça backup antes de atualizar. Depois:

```bash
git pull
docker compose up -d --build
```

Se a atualização alterar o modelo de embeddings, siga as instruções de reindexação na seção de embeddings. Alterar somente o modelo de chat não exige recriar os vetores.

### 12.7 Backups em produção

Faça backups periódicos do banco MongoDB e mantenha cópias fora da VPS. Os volumes Docker não substituem backup: perda do disco ou exclusão acidental pode remover os dados. Proteja também `.env` e mantenha os modelos Ollama recuperáveis por novo download.

> Este roteiro é uma base de implantação. Antes de uso público, configure monitoramento, política de atualização, backup testado, limites de recursos e estratégia de recuperação.

## 13. Testes

### Testes do backend

```bash
uv run pytest
```

Os testes do backend usam dependências simuladas para cobrir regras de negócio e endpoints sem exigir um MongoDB ou Ollama reais para cada teste.

### Testes unitários do frontend

Node.js 20 ou superior:

```bash
node --test "tests/frontend/*.test.mjs"
```

### Testes E2E do frontend (opcional)

Os testes E2E usam Playwright e Chromium:

```bash
uv add --dev playwright
uv run playwright install chromium
uv run pytest tests/e2e
```

## 14. Solução de problemas

### Porta 8000 já está em uso

Altere a porta publicada no Compose no `.env`:

```dotenv
API_PORT=8001
```

Acesse então `http://localhost:8001/`. Para execução local com Uvicorn, altere o argumento `--port`.

### Porta 27017 já está em uso

Se o MongoDB já estiver instalado no host e você quiser usar o Mongo do Compose, altere a porta publicada:

```dotenv
MONGO_PORT=27018
```

No modo de API local, atualize também a porta em `MONGO_URI`, por exemplo `localhost:27018`. No modo totalmente containerizado, a API usa o hostname interno `mongodb:27017`; portanto, a porta publicada no host não altera a comunicação entre containers.

### Porta 11434 já está em uso

Isso normalmente significa que já existe um Ollama no host. No modo local, use esse Ollama e suba apenas o MongoDB com `docker compose up -d mongodb`. No modo totalmente containerizado, pare o Ollama do host antes de iniciar o serviço Ollama do Compose, ou ajuste a publicação de porta no `.env` se só precisar evitar o conflito de porta no host.

### API não inicia / `/health/ready` retorna 503

Confira os serviços e logs:

```bash
docker compose ps
docker compose logs --tail=200 mongodb ollama ollama-pull api
```

No modo local, confirme que `MONGO_URI` aponta para o MongoDB acessível e que `OLLAMA_BASE_URL` aponta para o servidor Ollama. Teste:

```bash
ollama list
curl http://localhost:11434/api/tags
```

O `/health` pode responder `200` mesmo quando uma dependência está indisponível; use `/health/ready` para verificar a prontidão completa.

### `ollama-pull` falha ou não resolve `ollama`

O serviço `ollama-pull` precisa estar na mesma rede Compose que o serviço `ollama`. Verifique:

```bash
docker compose ps
docker network ls
docker compose logs ollama ollama-pull
```

Se houver erro de DNS ou conectividade entre containers, verifique o estado da rede Docker e a resolução DNS do próprio host. Não tente corrigir isso alterando `OLLAMA_BASE_URL` para `localhost` dentro do container: nesse contexto, `localhost` aponta para o próprio container, não para o serviço Ollama.

### Download de modelo demora ou falha

A primeira execução baixa os modelos. Confira espaço em disco, conectividade com o registry do Ollama e os logs:

```bash
docker compose logs -f ollama-pull
```

Se o serviço `ollama-pull` já encerrou com sucesso, os modelos permanecem no volume `ollama_data` e não precisam ser baixados novamente a cada inicialização.

### Índice vetorial não fica pronto

Verifique se a instância MongoDB suporta a API de Search Index/Vector Search utilizada pelo projeto. O índice é criado/atualizado de forma assíncrona em algumas implementações; aguarde e confira os logs do script. Se a atualização de um índice preexistente falhar, confira a compatibilidade da versão MongoDB Atlas Local em uso antes de apagar ou recriar índices.

### PDF é rejeitado ou não gera trechos

- Confirme que o arquivo é um PDF válido e começa com a assinatura PDF.
- Confira se não ultrapassa `MAX_UPLOAD_MB`.
- PDFs digitalizados ou compostos apenas por imagens não são processados: OCR não está implementado.
- Verifique se a matéria informada corresponde a uma opção retornada por `GET /api/v1/subjects`.

### `401` ou token expirado

Faça login novamente. O token é um access token sem refresh token; após expirar, a aplicação precisa obter um novo token pelo endpoint de login.

### Mensagem “Chave de administrador incorreta” ao iniciar uma conversa

Essa mensagem pertence ao fluxo legado da antiga tela administrativa de envio de materiais; ela **não é uma resposta esperada do fluxo de conversa autenticado por JWT**. Na interface atual, a aba **Meus materiais** usa o token JWT e associa os PDFs ao usuário conectado. O endpoint de chat também usa JWT; não deve exigir `ADMIN_API_KEY`, `x-api-key` ou chave administrativa.

Se a mensagem aparecer ao conversar:

1. Confirme que está na aplicação principal (`/`), na aba **Tutor**, e não na rota legada `/admin/`.
2. Faça uma atualização forçada com `Ctrl + Shift + R`. Se necessário, em `F12` → **Application** → **Storage**, use **Clear site data** e entre novamente. Isso encerra a sessão local do navegador, mas não apaga contas ou dados do MongoDB.
3. Confirme `GET /api/v1/auth/me` com o token atual. HTTP `200` significa que a autenticação está válida; não é necessário rotacionar o segredo JWT novamente.
4. Em `F12` → **Network**, envie uma pergunta e localize `POST /api/v1/chat/messages/stream` (ou `POST /api/v1/chat/messages`). Inspecione **Request URL**, **Status**, **Response** e **Initiator**. Isso distingue uma mensagem retornada pela API de uma mensagem criada pelo JavaScript.
5. Em outro terminal, acompanhe a API durante a tentativa:

```bash
docker compose logs -f --since=1m api
```

6. Procure referências antigas no código-fonte:

```bash
grep -RniE \
  'Chave de administrador incorreta|Confira a chave e tente de novo|ADMIN_API_KEY|x-api-key|admin.?key' \
  frontend src --exclude-dir=__pycache__ --exclude='*.pyc' --exclude='*.map'
```

Se não houver uma requisição `POST` de chat nos logs, a falha está ocorrendo no navegador antes de chegar ao endpoint. Se houver uma requisição, use o corpo de **Response** e o status para localizar o componente responsável. Não remova a autenticação JWT nem desative a autorização para contornar essa mensagem.

## 15. Segurança, dados e limitações

- Mantenha `AUTH_REQUIRED=true` e use uma `JWT_SECRET_KEY` aleatória e exclusiva.
- Não versione `.env`, tokens, senhas, chaves ou PDFs privados.
- Senhas são armazenadas com PBKDF2-HMAC-SHA256, salt aleatório e 600.000 iterações.
- Conversas e materiais são vinculados a `owner_id`. A API deriva o proprietário do JWT validado; não confia em um ID enviado pelo navegador.
- O identificador UUID da conversa não concede acesso à sessão: a API também valida o proprietário.
- A autenticação usa access tokens sem refresh token. Quando expiram, o usuário precisa entrar novamente.
- Configure HTTPS antes de disponibilizar a aplicação fora da máquina local ou de uma rede confiável.
- O limitador de requisições é por IP e mantido em memória no processo. Em escolas/cursinhos, vários usuários podem compartilhar o mesmo IP; ajuste os limites conforme necessário. Em múltiplas réplicas, considere um limitador compartilhado.
- PDFs digitalizados exigem OCR, ainda não implementado.
- O fallback de busca na web exige internet e persiste o conteúdo baixado como material (`source_type: web`) na biblioteca do usuário. A busca usa DuckDuckGo e falhas degradam silenciosamente para "sem resultados".
- Materiais e conversas antigos que não tenham `owner_id` não são automaticamente atribuídos a uma conta. Faça backup e reenvie os PDFs pela conta correta ou planeje uma migração controlada.
- `AUTH_REQUIRED=false` existe para testes/desenvolvimento isolado e não deve ser usado em produção.

### Backup dos dados Docker

O MongoDB e os modelos Ollama ficam em volumes nomeados (`mongo_data` e `ollama_data`). `docker compose down` preserva esses volumes; `docker compose down -v` os remove. Faça backup do banco antes de atualizar ou remover volumes.

---

## Licença e créditos

Consulte os arquivos de licença e avisos de terceiros incluídos no repositório, especialmente `frontend/THIRD_PARTY.md` para as bibliotecas empacotadas no frontend.
