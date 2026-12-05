import asyncio
import logging
from dataclasses import dataclass
from typing import AsyncIterator, Dict, List, Optional
from src.app.dtos.chat_dto import AnswerDTO, AnswerStream, QuestionInput, SourceDTO
from src.domain.entities.chat_session import Message
from src.domain.entities.document import DocumentChunk
from src.domain.ports import ChatCompleter, EmbeddingGenerator, WebSearcher
from src.domain.repositories.chat_repository import ChatRepository
from src.domain.repositories.document_repository import DocumentRepository
from src.domain.service.prompt_builder_service import PromptBuilderService
from langchain_text_splitters import RecursiveCharacterTextSplitter
from src.domain.entities.web_search_result import WebSearchResult

WEB_CONTENT_MAX_CHARS = 8000
logger = logging.getLogger(__name__)

NO_CONTEXT_MESSAGE = (
    "Não encontrei informações sobre esse tema no meu banco de dados de "
    "estudos. Tente especificar a matéria ou reformular a pergunta."
)

PROMPT_HISTORY_LIMIT = 6
EXCERPT_MAX_CHARS = 240


@dataclass(frozen=True)
class _Prepared:
    chunks: List[DocumentChunk]
    messages: Optional[List[Dict[str, str]]]  # None = nenhum trecho relevante


class AnswerStudentQuestionUseCase:
    def __init__(
        self,
        doc_repo: DocumentRepository,
        chat_repo: ChatRepository,
        embedding_generator: EmbeddingGenerator,
        chat_completer: ChatCompleter,
        web_searcher: Optional[WebSearcher] = None,
        top_k: int = 3,
        web_max_results: int = 5,
    ):
        self.doc_repo = doc_repo
        self.chat_repo = chat_repo
        self.embedding_generator = embedding_generator
        self.chat_completer = chat_completer
        self.web_searcher = web_searcher
        self.top_k = top_k
        self.web_max_results = web_max_results
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=150,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    async def execute(self, query: QuestionInput) -> AnswerDTO:
        prepared = await self._prepare(query)
        if prepared.messages is None:
            return AnswerDTO(session_id=query.session_id, answer=NO_CONTEXT_MESSAGE, sources=[])

        # Resposta do modelo de chat
        answer_text = await self.chat_completer.generate_chat_completion(prepared.messages, temperature=0.3)
        await self._save_exchange(query, answer_text)

        return AnswerDTO(
            session_id=query.session_id,
            answer=answer_text,
            sources=[self._to_source(c) for c in prepared.chunks],
        )

    async def stream(self, query: QuestionInput) -> AnswerStream:
        """Igual a `execute`, mas a resposta chega aos pedaços.

        A busca nos materiais acontece aqui, ANTES de devolver; assim, uma falha
        (ex.: Mongo fora do ar) ainda vira um erro HTTP normal. Falhas do modelo
        aparecem ao consumir `tokens`.
        """
        prepared = await self._prepare(query)

        if prepared.messages is None:
            async def no_context() -> AsyncIterator[str]:
                yield NO_CONTEXT_MESSAGE

            return AnswerStream(session_id=query.session_id, sources=[], tokens=no_context())

        async def tokens() -> AsyncIterator[str]:
            parts: List[str] = []
            async for piece in self.chat_completer.stream_chat_completion(prepared.messages, temperature=0.3):
                parts.append(piece)
                yield piece
            # Só chega aqui se o modelo terminou: resposta interrompida não entra no histórico.
            await self._save_exchange(query, "".join(parts).strip())

        return AnswerStream(
            session_id=query.session_id,
            sources=[self._to_source(c) for c in prepared.chunks],
            tokens=tokens(),
        )

    # ------------------------------------------------------------------ passos comuns
    async def _prepare(self, query: QuestionInput) -> "_Prepared":
        # 1. Histórico recente da conversa
        session = await self.chat_repo.get_session(query.session_id, owner_id=query.owner_id, limit=PROMPT_HISTORY_LIMIT)
        history = [{"role": m.role, "content": m.content} for m in session.messages]

        # 2. Busca vetorial dos chunks relevantes. Uma pergunta curta de acompanhamento
        # ("e a aceleração?") não tem assunto sozinho, então também se busca com a
        # pergunta anterior junto; os resultados das duas buscas são mesclados por score.
        retrieval_query = PromptBuilderService.build_retrieval_query(history, query.question)
        texts = [query.question] if retrieval_query == query.question else [query.question, retrieval_query]
        vectors = await self.embedding_generator.generate_embeddings(texts, purpose="query")
        result_lists = await asyncio.gather(
            *(
                self.doc_repo.search_similar_chunks(
                    query_vector=v, top_k=self.top_k, subject=query.subject, owner_id=query.owner_id
                )
                for v in vectors
            )
        )
        chunks = PromptBuilderService.merge_ranked_chunks(result_lists, self.top_k)
        if not chunks and self.web_searcher is not None:
            query_vector = vectors[0] if vectors else None
            chunks = await self._search_web_and_persist(query.subject, query.owner_id, retrieval_query, query_vector)
        if not chunks:
            return _Prepared(chunks=[], messages=None)

        # 3. Prompt (regra de domínio isolada no PromptBuilderService)
        context_text = PromptBuilderService.build_context(chunks)
        messages = PromptBuilderService.build_messages(history, context_text, query.question)
        return _Prepared(chunks=chunks, messages=messages)

    async def _save_exchange(self, query: QuestionInput, answer_text: str) -> None:
        """Persiste a troca (pergunta + resposta) de uma vez só."""
        await self.chat_repo.add_messages(
            query.session_id,
            [
                Message(role="user", content=query.question),
                Message(role="assistant", content=answer_text),
            ],
            owner_id=query.owner_id,
        )

    @staticmethod
    def _to_source(chunk: DocumentChunk) -> SourceDTO:
        excerpt = " ".join(chunk.content.split())
        if len(excerpt) > EXCERPT_MAX_CHARS:
            excerpt = excerpt[: EXCERPT_MAX_CHARS - 1].rstrip() + "…"
        return SourceDTO(
            title=chunk.metadata.get("title", "Material"),
            subject=chunk.metadata.get("subject", "Geral"),
            excerpt=excerpt,
            url=chunk.metadata.get("url"),
            score=chunk.metadata.get("score"),
        )

    async def _search_web_and_persist(self, subject, owner_id, search_query, query_vector=None):
        # A web é um fallback: qualquer falha aqui degrada para "sem resultados",
        # nunca deve virar um erro HTTP.
        search_query = " ".join(search_query.split())
        try:
            results = await self.web_searcher.search(search_query, max_results=self.web_max_results)
        except Exception:
            logger.warning("Busca web falhou para '%s'.", search_query, exc_info=True)
            return []
        if not results:
            return []

        fresh = []
        for r in results:
            if not await self.doc_repo.source_exists(r.url, owner_id=owner_id):
                fresh.append(r)
        if not fresh:
            return []

        # divide o texto completo de cada página em chunks, como na ingestão de PDF
        texts: List[str] = []
        sources: List[WebSearchResult] = []
        for r in fresh:
            for text in self._split(r.content[:WEB_CONTENT_MAX_CHARS]):
                texts.append(text)
                sources.append(r)
        if not texts:
            return []

        vectors = await self.embedding_generator.generate_embeddings(texts, purpose="document")

        # Sem ordenar, o prompt recebe só o começo de cada página (menu/introdução),
        # não o trecho que responde. Ordena pela semelhança com a pergunta.
        triples = list(zip(sources, texts, vectors))
        if query_vector is not None:
            triples.sort(key=lambda rtv: self._cosine(query_vector, rtv[2]), reverse=True)

        chunks = [
            DocumentChunk(
                content=text,
                embedding=vector,
                metadata={
                    "title": r.title,
                    "subject": subject or "Geral",
                    "source_file": r.url,
                    "url": r.url,
                    "source_type": "web",
                    "embedding_model": self.embedding_generator.embedding_model,
                    "embedding_document_prefix": self.embedding_generator.document_prefix,
                    **({"owner_id": owner_id} if owner_id is not None else {}),
                },
            )
            for r, text, vector in triples
        ]
        await self.doc_repo.save_chunks(chunks)
        logger.info("Fallback web: %d chunks de %d páginas persistidos.", len(chunks), len(fresh))
        return chunks[: self.top_k]  # prompt limitado ao mesmo top_k da busca vetorial

    @staticmethod
    def _cosine(a, b):
        dot = sum(x * y for x, y in zip(a, b))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(x * x for x in b) ** 0.5
        return dot / (na * nb) if na and nb else 0.0

    def _split(self, text: str) -> List[str]:
        normalized = " ".join(text.split())
        return self.text_splitter.split_text(normalized) if normalized else []
