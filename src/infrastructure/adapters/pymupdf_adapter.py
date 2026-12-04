import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import pymupdf

logger = logging.getLogger(__name__)

# Idioma do OCR (dados em tesseract-ocr-por). Use "por+eng" se o material
# misturar inglês; troque junto com o pacote de idioma instalado no host/Docker.
OCR_LANGUAGE = "por"
# Resolução do OCR: 150 reduz bastante o tempo por página em relação a 300,
# com pouca perda de acurácia para texto impresso (72 erra demais).
OCR_DPI = 150


class PyMuPDFAdapter:
    @staticmethod
    def extract_text_from_pdf(file_path: str) -> str:
        doc = pymupdf.open(file_path)
        try:
            page_count = len(doc)
            pages_text: list[str | None] = [None] * page_count
            needs_ocr: list[int] = []

            # 1ª passada (barata): extrai a camada de texto digital e marca as
            # páginas que precisam de OCR (scan/imagem), sem gastar OCR nelas.
            for page_num in range(page_count):
                page = doc.load_page(page_num)
                cleaned = _clean(page.get_text("text"))
                if cleaned:
                    pages_text[page_num] = f"[Página {page_num + 1}]\n{cleaned}"
                else:
                    needs_ocr.append(page_num)
        finally:
            doc.close()

        # 2ª passada (cara): OCR só nas páginas sem texto, em paralelo. Cada
        # thread abre o próprio Document: pymupdf.Document não é thread-safe.
        if needs_ocr:
            with ThreadPoolExecutor() as executor:
                futures = {
                    executor.submit(_ocr_page, file_path, n): n for n in needs_ocr
                }
                for future in as_completed(futures):
                    page_num = futures[future]
                    try:
                        cleaned = future.result()
                    except Exception as exc:  # noqa: BLE001 — Tesseract/tessdata indisponível
                        logger.warning(
                            "OCR falhou na página %d de '%s': %s",
                            page_num + 1, file_path, exc,
                        )
                        continue
                    if cleaned:
                        pages_text[page_num] = f"[Página {page_num + 1}]\n{cleaned}"

        return "\n\n".join(t for t in pages_text if t)


def _ocr_page(file_path: str, page_num: int) -> str:
    doc = pymupdf.open(file_path)
    try:
        page = doc.load_page(page_num)
        text_page = page.get_textpage_ocr(language=OCR_LANGUAGE, dpi=OCR_DPI)
        return _clean(text_page.extractText())
    finally:
        doc.close()


def _clean(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())
