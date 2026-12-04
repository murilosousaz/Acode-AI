import shutil
import subprocess

import pymupdf
import pytest

from src.infrastructure.adapters.pymupdf_adapter import PyMuPDFAdapter


def _write_digital_pdf(path: str, text: str) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=200)
    page.insert_text((50, 100), text, fontsize=24)
    doc.save(path)
    doc.close()


def _write_scanned_pdf(path: str, text: str) -> None:
    """Gera um PDF só com imagem (sem camada de texto), simulando um scan."""
    src = pymupdf.open()
    page = src.new_page(width=600, height=200)
    page.insert_text((50, 100), text, fontsize=24)
    pix = page.get_pixmap(dpi=200)
    src.close()

    out = pymupdf.open()
    out_page = out.new_page(width=600, height=200)
    out_page.insert_image(out_page.rect, pixmap=pix)
    out.save(path)
    out.close()


def _tesseract_com_por() -> bool:
    if shutil.which("tesseract") is None:
        return False
    try:
        result = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return "por" in (result.stdout + result.stderr).split()


def test_extrai_texto_de_pdf_digital(tmp_path):
    pdf = tmp_path / "digital.pdf"
    _write_digital_pdf(str(pdf), "matematica")
    text = PyMuPDFAdapter.extract_text_from_pdf(str(pdf))
    assert "[Página 1]" in text
    assert "matematica" in text


@pytest.mark.skipif(
    not _tesseract_com_por(), reason="Tesseract com idioma 'por' indisponível"
)
def test_ocr_extrai_texto_de_pdf_escaneado(tmp_path):
    pdf = tmp_path / "escaneado.pdf"
    _write_scanned_pdf(str(pdf), "matematica")
    text = PyMuPDFAdapter.extract_text_from_pdf(str(pdf))
    assert "matematica" in text
