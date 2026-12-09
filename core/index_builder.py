import gc
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional
from .config import CHUNK_OVERLAP, CHUNK_SIZE, COLLECTION_NAME, EMBED_MODEL_NAME, KB_FOLDER, MODEL_PATH, PDF_FOLDER, QDRANT_LOCAL_PATH, RERANK_MODEL_NAME, USE_KB, USE_PDF_OCR, USE_PDF_TEXT
from .kb_ingestor import KBFolderIngestor
from .pdf_ingestor import PDFIngestor
from .rag_engine import RAGEngine
from .schemas import ChunkRecord
from .utils import file_md5, folder_signature, list_pdf_files, safe_exists
from .vector_store import VectorStore
from .versioning.version_manager import save_index_version
from .logging_system.chat_logger import log_error_event

def get_current_signature(store: Optional[VectorStore]=None) -> Dict[str, Any]:
    """Calcule la signature actuelle des sources de connaissances."""
    vector_size = str(store.vector_size) if store else 'unknown'
    pdf_files = {os.path.basename(path): file_md5(path) for path in list_pdf_files() if os.path.exists(path)}
    return {'kb_folder': KB_FOLDER, 'kb_files': folder_signature(KB_FOLDER), 'pdf_folder': PDF_FOLDER, 'pdf_files': pdf_files, 'collection': COLLECTION_NAME, 'embed_model': EMBED_MODEL_NAME, 'rerank_model': RERANK_MODEL_NAME, 'vector_size': vector_size, 'chunk_size': CHUNK_SIZE, 'chunk_overlap': CHUNK_OVERLAP, 'use_kb': USE_KB, 'use_pdf_text': USE_PDF_TEXT, 'use_pdf_ocr': USE_PDF_OCR}

def load_saved_signature(path: str='IndexChatbotSCMTools.json') -> Optional[Dict[str, Any]]:
    """Charge la dernière signature enregistrée sur disque."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None

def save_signature(signature: Dict[str, Any], path: str='IndexChatbotSCMTools.json'):
    """Sauvegarde la signature utilisée par l’index courant."""
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(signature, f, ensure_ascii=False, indent=2)

def build_index(force_rebuild: bool=False, qdrant_path: str=QDRANT_LOCAL_PATH, signature_path: str='IndexChatbotSCMTools.json') -> RAGEngine:
    """Construit ou recharge l’index vectoriel et le moteur de réponse."""
    safe_exists(KB_FOLDER, 'Dossier KB')
    if not list_pdf_files():
        print('Aucun PDF trouvé. Indexation KB uniquement.')
    safe_exists(MODEL_PATH, 'Modèle GGUF')
    os.makedirs(os.path.dirname(qdrant_path) or '.', exist_ok=True)
    os.makedirs(os.path.dirname(signature_path) or '.', exist_ok=True)
    store = VectorStore(qdrant_path=qdrant_path, collection_name=COLLECTION_NAME)
    current_sig = get_current_signature(store)
    old_sig = load_saved_signature(signature_path)
    collection_ok = store.collection_exists()
    need_rebuild = force_rebuild or current_sig != old_sig or (not collection_ok)
    if need_rebuild:
        print('Indexation en cours...')
        all_records: List[ChunkRecord] = []
        tasks = []
        with ThreadPoolExecutor(max_workers=4) as executor:
            if USE_KB:
                tasks.append(executor.submit(KBFolderIngestor(KB_FOLDER).extract))
            for pdf_path in list_pdf_files():
                tasks.append(executor.submit(PDFIngestor(pdf_path).extract))
            for future in as_completed(tasks):
                try:
                    records = future.result()
                    all_records.extend(records)
                except Exception as e:
                    log_error_event(component='index_builder', message=str(e), details={'stage': 'ingestion'})
        kb_count = len([r for r in all_records if r.source_type == 'kb'])
        pdf_text_count = len([r for r in all_records if r.source_type == 'pdf_text'])
        pdf_ocr_count = len([r for r in all_records if r.source_type == 'pdf_ocr'])
        print(f'KB chunks       : {kb_count}')
        print(f'PDF texte chunks: {pdf_text_count}')
        print(f'PDF OCR chunks  : {pdf_ocr_count}')
        print(f'Total           : {len(all_records)}')
        store.recreate_collection()
        store.index_records(all_records)
        save_signature(current_sig, signature_path)
        save_index_version(signature_path=signature_path, signature=current_sig, chunk_counts={'kb': kb_count, 'pdf_text': pdf_text_count, 'pdf_ocr': pdf_ocr_count, 'total': len(all_records)}, qdrant_path=qdrant_path)
        print('Indexation terminée.\n')
    else:
        print('Index déjà à jour.\n')
    return RAGEngine(store)

def close_engine(engine):
    """Libère proprement les ressources du moteur chargé."""
    try:
        if engine:
            if hasattr(engine, 'llm'):
                del engine.llm
            if hasattr(engine, 'reranker'):
                del engine.reranker
            if hasattr(engine, 'store') and hasattr(engine.store, 'client'):
                engine.store.client.close()
    except Exception:
        pass
    gc.collect()
