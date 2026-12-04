import logging

import pymupdf

logger = logging.getLogger(__name__)

# Idioma do OCR (dados em tesseract-ocr-por). Use "por+eng" se o material
# misturar inglês; troque junto com o pacote de idioma instalado no host/Docker.
OCR_LANGUAGE = "por"
# Resolução do OCR: 300 equilibra acurácia e tempo (72 é o padrão, mas erra mais).
OCR_DPI = 300


class PyMuPDFAdapter:
    @staticmethod
    def extract_text_from_pdf(file_path: str) -> str:
        doc = pymupdf.open(file_path)
        pages_text: list[str] = []

        try:
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                cleaned = _clean(page.get_text("text"))

                # Página sem camada de texto = scan/imagem: roda OCR só nesse
                # caso, para não degradar PDFs digitais nem gastar tempo à toa.
                if not cleaned:
                    try:
                        text_page = page.get_textpage_ocr(
                            language=OCR_LANGUAGE, dpi=OCR_DPI
                        )
                        cleaned = _clean(text_page.extractText())
                    except Exception as exc:  # noqa: BLE001 — Tesseract/tessdata indisponível
                        logger.warning(
                            "OCR falhou na página %d de '%s': %s",
                            page_num + 1, file_path, exc,
                        )

                if cleaned:
                    pages_text.append(f"[Página {page_num + 1}]\n{cleaned}")
        finally:
            doc.close()

        return "\n\n".join(pages_text)


def _clean(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())
