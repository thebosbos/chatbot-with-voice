import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional
from core.config import CHAT_LOG_FILE, ERROR_LOG_FILE

def _ensure_parent(path: str):
    """Crée le dossier parent d’un fichier si nécessaire."""
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)

def now_iso() -> str:
    """Retourne la date courante au format ISO lisible."""
    return datetime.now().isoformat(timespec='seconds')

def extract_sources(result: Dict[str, Any], max_sources: int=5) -> List[Dict[str, Any]]:
    """Prépare la liste des sources utilisées dans une réponse."""
    sources = []
    for item in result.get('evidence', [])[:max_sources]:
        payload = item.get('payload', {})
        sources.append({'source_type': payload.get('source_type'), 'source_name': payload.get('source_name'), 'page_number': payload.get('page_number'), 'section_title': payload.get('section_title'), 'origin_detail': payload.get('origin_detail'), 'block_type': payload.get('block_type'), 'final_score': item.get('final_score'), 'semantic_score': item.get('semantic_score'), 'lexical_score': item.get('lexical_score'), 'rerank_score': item.get('rerank_score')})
    return sources

def log_chat_event(*, session_id: str, question: str, result: Dict[str, Any], response_time_seconds: float, profile: str='ALL', route: str='/ask', error: Optional[str]=None):
    """Ajoute un événement de conversation dans le fichier de logs."""
    _ensure_parent(CHAT_LOG_FILE)
    record = {'timestamp': now_iso(), 'session_id': session_id, 'profile': profile, 'route': route, 'question': question, 'rewritten_question': result.get('rewritten_question', question) if result else question, 'answer': result.get('answer', '') if result else '', 'path': result.get('path') if result else None, 'action': result.get('action') if result else None, 'mode': result.get('mode', 'rag') if result else 'error', 'sources': extract_sources(result or {}), 'response_time_seconds': round(response_time_seconds, 4), 'error': error}
    with open(CHAT_LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')

def log_error_event(*, component: str, message: str, details: Optional[Dict[str, Any]]=None):
    """Ajoute une erreur applicative dans le fichier de logs."""
    _ensure_parent(ERROR_LOG_FILE)
    record = {'timestamp': now_iso(), 'component': component, 'message': message, 'details': details or {}}
    with open(ERROR_LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')

def read_last_jsonl(path: str, limit: int=50) -> List[Dict[str, Any]]:
    """Lit les dernières lignes d’un fichier JSONL."""
    if not os.path.exists(path):
        return []
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.readlines()[-limit:]
    records = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except Exception:
            continue
    return records
