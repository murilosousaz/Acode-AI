FROM python:3.13-slim

# uv fixado na mesma série do `uv_build` do pyproject.toml (>=0.12.13,<0.13). Com `:latest`, o Docker
# reaproveita uma imagem antiga em cache e o build quebra ao ler o uv.lock (ou diverge do uv_build).
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv

# - Todas as dependências têm wheel pronto para Linux (x86_64 e ARM), então não precisa de
#   compilador nem de apt-get: menos passos de rede, menos pontos de falha.
# - UV_PYTHON_DOWNLOADS=never: usa o Python 3.13 da imagem em vez de tentar baixar outro.
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Tesseract (binário + idioma português): o PyMuPDF roda OCR via get_textpage_ocr
# para extrair texto de PDFs escaneados (páginas sem camada de texto digital).
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*
# shortcut: caminho do tessdata muda se o Debian subir o Tesseract para a versão 6
# (/usr/share/tesseract-ocr/6/tessdata). Sem isso, o PyMuPDF não acha os dados de
# idioma no Tesseract 5 (que imprime --list-langs no stderr) e o OCR só loga warning.
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

# Só os manifestos primeiro: a camada com as dependências fica em cache enquanto elas não mudarem.
# Sem `|| uv sync` de reserva: se falhar, a mensagem de erro real aparece (antes ela era escondida).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:${PATH}"

EXPOSE 8000

# 127.0.0.1 (e não "localhost") evita resolver para IPv6, onde o uvicorn não está escutando.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

CMD ["uvicorn", "src.presentation.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
