import asyncio
import logging
import time
from typing import List

import trafilatura
from ddgs import DDGS
from ddgs.exceptions import DDGSException

from src.domain.entities.web_search_result import WebSearchResult

logger = logging.getLogger(__name__)

# DuckDuckGo costuma responder vazio/rate-limitado de forma intermitente; tentamos
# de novo com espera crescente antes de desistir (a busca web é um fallback opcional).
_SEARCH_ATTEMPTS = 2
_RETRY_BACKOFF_SECONDS = 2.0
# Tempo máximo para baixar cada página (o padrão do trafilatura é 30s).
_PAGE_FETCH_TIMEOUT = "10"


class DuckDuckGoWebSearcher:
    def __init__(self, timeout: float = 15.0, search_timeout: float = 60.0):
        self.timeout = timeout
        self.search_timeout = search_timeout
        self._trafilatura_config = trafilatura.settings.use_config()
        self._trafilatura_config.set("DEFAULT", "DOWNLOAD_TIMEOUT", _PAGE_FETCH_TIMEOUT)

    async def search(self, query: str, max_results: int = 5) -> List[WebSearchResult]:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._search_sync, query, max_results),
                timeout=self.search_timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("Busca web excedeu %ss para '%s'.", self.search_timeout, query)
            return []

    def _search_sync(self, query: str, max_results: int) -> List[WebSearchResult]:
        raw: List[dict] = []
        for attempt in range(_SEARCH_ATTEMPTS):
            try:
                with DDGS(timeout=self.timeout) as ddgs:
                    raw = list(ddgs.text(query, max_results=max_results))
                break
            except DDGSException as exc:
                logger.warning(
                    "Busca web (tentativa %d/%d) falhou para '%s': %s",
                    attempt + 1, _SEARCH_ATTEMPTS, query, exc,
                )
                if attempt < _SEARCH_ATTEMPTS - 1:
                    time.sleep(_RETRY_BACKOFF_SECONDS * (attempt + 1))
        else:
            # Todas as tentativas falharam: degrada para "sem resultados" em vez
            # de deixar o erro derrubar a resposta.
            return []

        results: List[WebSearchResult] = []
        for r in raw:
            url = r.get("href")
            if not url:
                continue
            title = r.get("title", "")
            snippet = r.get("body", "") or ""
            content = self._fetch_page_text(url)
            if not content:
                content = f"{title}\n{snippet}"  # fallback se a página não abrir
            results.append(WebSearchResult(title=title, url=url, snippet=snippet, content=content))
        return results

    def _fetch_page_text(self, url: str) -> str:
        try:
            html = trafilatura.fetch_url(url, config=self._trafilatura_config)
            text = trafilatura.extract(html) if html else None
            return text or ""
        except Exception:
            return ""
