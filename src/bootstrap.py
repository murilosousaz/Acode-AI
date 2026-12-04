"""Raiz de composição: monta repositórios, adaptadores e casos de uso."""

import logging
from dataclasses import dataclass
from typing import Awaitable, Callable, Dict, Optional

from src.app.use_cases.answer_student_question import AnswerStudentQuestionUseCase
from src.app.use_cases.check_embedding_compatibility import CheckEmbeddingCompatibilityUseCase
from src.app.use_cases.chat_history import ClearChatHistoryUseCase, GetChatHistoryUseCase
from src.app.use_cases.ingest_educational_material import IngestEducationalMaterialUseCase
from src.infrastructure.adapters.ollama_adapter import OllamaAdapter
from src.infrastructure.adapters.rate_limiter import SlidingWindowRateLimiter
from src.infrastructure.adapters.web_search_adapter import DuckDuckGoWebSearcher
from src.infrastructure.config.settings import Settings
from src.infrastructure.database.mongodb.mongo_chat_repo import MongoChatRepository
from src.infrastructure.database.mongodb.mongo_document_repo import MongoDocumentRepository
from src.infrastructure.database.mongodb.mongo_user_repo import MongoUserRepository

logger = logging.getLogger(__name__)

@dataclass
class Container:
    settings: Settings
    answer_question: AnswerStudentQuestionUseCase
    ingest_material: IngestEducationalMaterialUseCase
    get_history: GetChatHistoryUseCase
    clear_history: ClearChatHistoryUseCase
    rate_limiter: SlidingWindowRateLimiter
    # Verificações usadas por GET /health/ready: cada uma levanta exceção se falhar.
    readiness_checks: Dict[str, Callable[[], Awaitable[None]]]
    user_repo: Optional[MongoUserRepository] = None
    # Diagnóstico do banco de vetores (usado no startup e em scripts/check_embeddings.py).
    check_embeddings: Optional[CheckEmbeddingCompatibilityUseCase] = None


async def warn_if_embeddings_are_stale(check: CheckEmbeddingCompatibilityUseCase) -> None:
    """Loga (sem impedir a inicialização) se o banco foi vetorizado com outra configuração."""
    try:
        for line in (await check.execute()).lines():
            logger.warning("Embeddings: %s", line)
    except Exception:
        logger.warning("Não foi possível verificar a compatibilidade dos embeddings.", exc_info=True)


async def build_container(settings: Settings, db) -> Container:
    doc_repo = MongoDocumentRepository(db)
    chat_repo = MongoChatRepository(db)
    await chat_repo.ensure_indexes()
    user_repo = MongoUserRepository(db)
    await user_repo.ensure_indexes()

    ollama = OllamaAdapter(
        base_url=settings.OLLAMA_BASE_URL,
        chat_model=settings.OLLAMA_CHAT_MODEL,
        embedding_model=settings.OLLAMA_EMBEDDING_MODEL,
        embedding_dimensions=settings.EMBEDDING_DIMENSIONS,
        embedding_batch_size=settings.EMBEDDING_BATCH_SIZE,
        embedding_concurrency=settings.EMBEDDING_CONCURRENCY,
        max_tokens=settings.OLLAMA_MAX_TOKENS,
        timeout=settings.OLLAMA_TIMEOUT_SECONDS,
        query_prefix=settings.EMBEDDING_QUERY_PREFIX,
        document_prefix=settings.EMBEDDING_DOCUMENT_PREFIX,
    )
    check_embeddings = CheckEmbeddingCompatibilityUseCase(doc_repo, ollama)
    await warn_if_embeddings_are_stale(check_embeddings)

    web_searcher = DuckDuckGoWebSearcher() if settings.WEB_SEARCH_ENABLE else None

    async def ping_mongo() -> None:
        await db.command("ping")

    return Container(
        settings=settings,
        answer_question=AnswerStudentQuestionUseCase(
            doc_repo,
            chat_repo,
            ollama,
            ollama,
            web_searcher=web_searcher,
            web_max_results=settings.WEB_SEARCH_MAX_RESULTS,
        ),
        ingest_material=IngestEducationalMaterialUseCase(doc_repo, ollama),
        get_history=GetChatHistoryUseCase(chat_repo),
        clear_history=ClearChatHistoryUseCase(chat_repo),
        user_repo=user_repo,
        rate_limiter=SlidingWindowRateLimiter(
            requests_limit=settings.RATE_LIMIT_REQUESTS,
            window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
        ),
        readiness_checks={"mongodb": ping_mongo, "ollama": ollama.ping},
        check_embeddings=check_embeddings,
    )
