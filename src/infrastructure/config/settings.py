from typing import Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Campos que não podem ficar em branco no .env (o Pydantic aceita "" como
# string válida, então sem essa checagem o erro só aparece depois, de forma
# confusa, dentro do SDK que consome o valor).
_REQUIRED_NON_EMPTY = ("MONGO_URI",)


class Settings(BaseSettings):
    MONGO_URI: str
    MONGO_DB_NAME: str = "acode-ai"
    # Usadas apenas pelo docker-compose.yml para subir o container do
    # MongoDB local (lidas diretamente do shell/`.env` pelo Compose, não
    # pelo código Python). Ficam aqui como opcionais só para não quebrar a
    # inicialização do bot quando ele roda contra um Atlas remoto, sem
    # subir o container local.
    MONGO_ROOT_USERNAME: Optional[str] = None
    MONGO_ROOT_PASSWORD: Optional[str] = None

    # Ollama (https://ollama.com) — roda os modelos localmente, sem custo e
    # sem chave de API. O Ollama expõe um endpoint compatível com o formato
    # da OpenAI em `/v1`, então reaproveitamos o mesmo OpenAIAdapter para
    # embeddings e chat.
    OLLAMA_BASE_URL: str = "http://localhost:11434/v1"
    # Modelo de chat. Qualquer modelo de `ollama list` serve; qwen2.5:7b vai
    # bem em português. Para máquinas mais fracas, use `llama3.2:3b`.
    OLLAMA_CHAT_MODEL: str = "qwen2.5:7b"
    # Modelo de embeddings. nomic-embed-text gera vetores de 768 dimensões
    # (mesma dimensão do índice vetorial já criado em
    # scripts/create_vector_index.py).
    OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"
    # Limite de tokens da resposta do chat.
    OLLAMA_MAX_TOKENS: int = 2048
    # Tempo máximo (s) esperando o Ollama. Modelos locais podem ser lentos,
    # principalmente na primeira chamada (carregando o modelo na memória).
    OLLAMA_TIMEOUT_SECONDS: float = 180.0

    # Dimensão esperada do vetor de embedding. Usada no índice vetorial do
    # MongoDB e para validar a saída do modelo de embeddings. Se trocar de
    # modelo, ajuste este valor e recrie o índice + reingira os PDFs.
    EMBEDDING_DIMENSIONS: int = 768
    # Tamanho do lote de textos enviado por chamada ao Ollama (menos chamadas
    # HTTP) e quantos lotes rodam em paralelo na ingestão (sobrepõe a latência).
    EMBEDDING_BATCH_SIZE: int = 32
    EMBEDDING_CONCURRENCY: int = 4
    # Prefixos de tarefa do modelo de embeddings. O nomic-embed-text foi treinado com
    # "search_document:" nos textos guardados e "search_query:" nas perguntas, e a busca
    # melhora usando-os. ATENÇÃO: mudar estes valores exige REINGERIR todos os PDFs
    # (python -m scripts.ingest_bulks_pdf); a API avisa no log se houver incompatibilidade.
    # Vazios = sem prefixo (padrão, compatível com o que já foi ingerido).
    EMBEDDING_QUERY_PREFIX: str = ""
    EMBEDDING_DOCUMENT_PREFIX: str = ""

    # Máximo de perguntas por cliente (IP) dentro da janela abaixo.
    RATE_LIMIT_REQUESTS: int = 5
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # Autenticação por conta para endpoints privados e bibliotecas pessoais.
    AUTH_REQUIRED: bool = True
    JWT_SECRET_KEY: str = ""
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    PASSWORD_MIN_LENGTH: int = 12
    # Origens do frontend autorizadas pelo CORS, separadas por vírgula.
    CORS_ALLOW_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    # Tamanho máximo do PDF enviado, em MB.
    MAX_UPLOAD_MB: int = 200
    # Serve a pasta `frontend/` em "/" (mesma origem da API, sem CORS). Desligue
    # se o frontend for hospedado separadamente.
    SERVE_FRONTEND: bool = True
    WEB_SEARCH_ENABLE: bool = False
    WEB_SEARCH_MAX_RESULTS: int = 5
    # `extra="ignore"` evita erro caso o .env antigo ainda tenha variáveis
    # removidas (DISCORD_BOT_TOKEN, GOOGLE_API_KEY, DEEPSEEK_*...).
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ALLOW_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def _validate_jwt_secret(self):
        if self.AUTH_REQUIRED and (len(self.JWT_SECRET_KEY) < 32 or "SUBSTITUA" in self.JWT_SECRET_KEY):
            raise ValueError("JWT_SECRET_KEY deve ter pelo menos 32 caracteres quando AUTH_REQUIRED=true.")
        return self

    @field_validator(*_REQUIRED_NON_EMPTY)
    @classmethod
    def _not_blank(cls, value: str, info) -> str:
        if not value or not value.strip():
            raise ValueError(
                f"'{info.field_name}' está vazio no .env — preencha com um valor real "
                f"(veja .env.example) antes de rodar o projeto."
            )
        return value


settings = Settings()
