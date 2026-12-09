import io
import os
from typing import List
import fitz
from PIL import Image
from .config import OCR_MIN_TEXT_LEN, OCR_PAGE_TRIGGER_NATIVE_TEXT_LEN, OCR_RENDER_DPI, SOURCE_PRIORITY, USE_PDF_OCR, USE_PDF_TEXT
from .schemas import ChunkRecord
from .utils import detect_section_title, normalize_text, ocr_image_pil, pixmap_to_pil, safe_exists, sliding_chunks, stable_id

class PDFIngestor:
    """Extrait le contenu des documents PDF pour alimenter la base de connaissances."""

    def __init__(self, pdf_path: str):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.pdf_path = pdf_path

    def _extract_native_text_records(self, page: fitz.Page, pdf_name: str, page_number: int) -> List[ChunkRecord]:
        """Extrait le texte directement lisible dans un PDF."""
        if not USE_PDF_TEXT:
            return []
        native_text = normalize_text(page.get_text('text', sort=True))
        records: List[ChunkRecord] = []
        if not native_text:
            return records
        for i, chunk in enumerate(sliding_chunks(native_text)):
            records.append(ChunkRecord(chunk_id=stable_id(f'pdf_text_{page_number}_{i}', chunk), text=chunk, source_type='pdf_text', source_name=pdf_name, page_number=page_number, section_title=detect_section_title(chunk), priority=SOURCE_PRIORITY['pdf_text'], origin_detail='native_text', block_type='text'))
        return records

    def _extract_image_ocr_records(self, doc: fitz.Document, page: fitz.Page, pdf_name: str, page_number: int) -> List[ChunkRecord]:
        """Extrait le texte des pages PDF sous forme d’image."""
        if not USE_PDF_OCR:
            return []
        records: List[ChunkRecord] = []
        page_dict = page.get_text('dict')
        image_blocks = [b for b in page_dict.get('blocks', []) if b.get('type') == 1]
        for block_index, block in enumerate(image_blocks):
            xref = block.get('xref')
            if not xref:
                continue
            try:
                img_info = doc.extract_image(xref)
                img_bytes = img_info['image']
                img = Image.open(io.BytesIO(img_bytes)).convert('RGB')
                text = ocr_image_pil(img)
                if len(text) >= OCR_MIN_TEXT_LEN:
                    for j, chunk in enumerate(sliding_chunks(text)):
                        records.append(ChunkRecord(chunk_id=stable_id(f'pdf_ocr_img_{page_number}_{block_index}_{j}', chunk), text=chunk, source_type='pdf_ocr', source_name=pdf_name, page_number=page_number, section_title=detect_section_title(chunk), priority=SOURCE_PRIORITY['pdf_ocr'], origin_detail='image_block_ocr', block_type='text'))
            except Exception:
                continue
        native_text = normalize_text(page.get_text('text', sort=True))
        if len(native_text) < OCR_PAGE_TRIGGER_NATIVE_TEXT_LEN:
            try:
                zoom = OCR_RENDER_DPI / 72.0
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                img = pixmap_to_pil(pix)
                page_ocr_text = ocr_image_pil(img)
                if len(page_ocr_text) >= OCR_MIN_TEXT_LEN:
                    for j, chunk in enumerate(sliding_chunks(page_ocr_text)):
                        records.append(ChunkRecord(chunk_id=stable_id(f'pdf_ocr_page_{page_number}_{j}', chunk), text=chunk, source_type='pdf_ocr', source_name=pdf_name, page_number=page_number, section_title=detect_section_title(chunk), priority=SOURCE_PRIORITY['pdf_ocr'], origin_detail='full_page_ocr', block_type='text'))
            except Exception:
                pass
        return records

    def extract(self) -> List[ChunkRecord]:
        """Extrait tous les blocs de connaissance depuis une source donnée."""
        safe_exists(self.pdf_path, 'PDF')
        doc = fitz.open(self.pdf_path)
        pdf_name = os.path.basename(self.pdf_path)
        records: List[ChunkRecord] = []
        for page_index, page in enumerate(doc):
            page_number = page_index + 1
            records.extend(self._extract_native_text_records(page, pdf_name, page_number))
            records.extend(self._extract_image_ocr_records(doc, page, pdf_name, page_number))
        doc.close()
        return records
