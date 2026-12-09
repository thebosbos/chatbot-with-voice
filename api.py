import sys
sys.dont_write_bytecode = True
from contextlib import asynccontextmanager
import json, os, threading, time
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from watchdog.observers import Observer
from core.config import ACTIVE_INDEX_FILE, ADMIN_KEY, API_SIGNATURE_FILE_A, API_SIGNATURE_FILE_B, CHAT_LOG_FILE, ERROR_LOG_FILE, KB_FOLDER, PDF_FOLDER, QDRANT_LOCAL_PATH_A, QDRANT_LOCAL_PATH_B, SYSTEM_FALLBACK
from core.index_builder import build_index, close_engine
from core.logging_system.chat_logger import extract_sources, log_chat_event, log_error_event, now_iso, read_last_jsonl
from core.monitoring.metrics import MetricsStore
from core.sessions.session_manager import SessionManager
from core.streaming.sse import sse_event, stream_text_as_sse
from core.versioning.version_manager import read_index_versions, read_latest_index_version
from core.watcher import ReindexWatcher
engine = None
engine_lock = threading.RLock()
answer_lock = threading.Lock()
rebuild_lock = threading.Lock()
observer: Optional[Observer] = None
metrics = MetricsStore()
sessions = SessionManager()

class AskRequest(BaseModel):
    """Modèle de données utilisé pour recevoir une question depuis l’interface."""
    question: str
    profile: str = 'ALL'
    session_id: Optional[str] = None

class ClearSessionRequest(BaseModel):
    """Modèle de données utilisé pour vider une session de conversation."""
    session_id: str

def require_admin(x_admin_key: Optional[str]):
    """Vérifie la clé administrateur avant d’autoriser une action sensible."""
    metrics.record_admin()
    if x_admin_key != ADMIN_KEY:
        raise HTTPException(status_code=401, detail='Admin key invalide')

def slot_to_paths(slot: str):
    """Retourne les chemins de stockage associés au slot actif ou inactif."""
    slot = slot.upper()
    if slot == 'B':
        return (QDRANT_LOCAL_PATH_B, API_SIGNATURE_FILE_B)
    return (QDRANT_LOCAL_PATH_A, API_SIGNATURE_FILE_A)

def get_active_slot() -> str:
    """Lit le slot actuellement utilisé pour la base vectorielle."""
    if not os.path.exists(ACTIVE_INDEX_FILE):
        return 'A'
    try:
        with open(ACTIVE_INDEX_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return 'B' if str(data.get('active_slot', 'A')).upper() == 'B' else 'A'
    except Exception:
        return 'A'

def set_active_slot(slot: str):
    """Enregistre le slot qui doit être utilisé par l’application."""
    slot = 'B' if slot.upper() == 'B' else 'A'
    os.makedirs(os.path.dirname(ACTIVE_INDEX_FILE) or '.', exist_ok=True)
    with open(ACTIVE_INDEX_FILE, 'w', encoding='utf-8') as f:
        json.dump({'active_slot': slot}, f, ensure_ascii=False, indent=2)

def get_inactive_slot() -> str:
    """Retourne le slot disponible pour reconstruire une base sans interrompre le service."""
    return 'B' if get_active_slot() == 'A' else 'A'

def load_active_engine(force_rebuild: bool=False):
    """Charge le moteur depuis le slot actif."""
    qdrant_path, signature_path = slot_to_paths(get_active_slot())
    return build_index(force_rebuild=force_rebuild, qdrant_path=qdrant_path, signature_path=signature_path)

def build_engine_in_slot(slot: str, force_rebuild: bool):
    """Construit un moteur dans un slot précis."""
    qdrant_path, signature_path = slot_to_paths(slot)
    return build_index(force_rebuild=force_rebuild, qdrant_path=qdrant_path, signature_path=signature_path)

def auto_rebuild():
    """Reconstruit automatiquement l’index après une modification des documents."""
    global engine
    if not rebuild_lock.acquire(blocking=False):
        print('Rebuild déjà en cours. Événement ignoré.')
        return
    old_engine = None
    try:
        inactive_slot = get_inactive_slot()
        print(f'\nChangement détecté. Nouvelle indexation en arrière-plan dans le slot {inactive_slot}...\n')
        new_engine = build_engine_in_slot(inactive_slot, force_rebuild=True)
        with engine_lock:
            old_engine = engine
            engine = new_engine
            set_active_slot(inactive_slot)
        metrics.record_rebuild(now_iso())
        print(f'Nouvelle base vectorielle activée : slot {inactive_slot}.\n')
    except Exception as e:
        metrics.record_error(str(e))
        log_error_event(component='api.auto_rebuild', message=str(e))
        print(f'Erreur rebuild auto : {e}')
    finally:
        rebuild_lock.release()
        close_engine(old_engine)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise et libère les ressources de l’application FastAPI."""
    global engine, observer
    engine = load_active_engine(force_rebuild=False)
    observer = Observer()
    handler = ReindexWatcher(auto_rebuild)
    if os.path.isdir(KB_FOLDER):
        observer.schedule(handler, KB_FOLDER, recursive=False)
    if os.path.isdir(PDF_FOLDER):
        observer.schedule(handler, PDF_FOLDER, recursive=False)
    observer.start()
    yield
    if observer:
        observer.stop()
        observer.join()
    sessions.save()
    close_engine(engine)
app = FastAPI(title='SCMTools API', version='4.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

@app.get('/')
def root():
    """Retourne un message simple indiquant que l’API est disponible."""
    return {'message': 'API active'}

@app.get('/health')
def health():
    """Retourne l’état de santé de l’API et du moteur de recherche."""
    return {'engine_loaded': engine is not None, 'active_slot': get_active_slot(), 'rebuild_running': rebuild_lock.locked(), 'sessions_count': len(sessions.list_sessions())}

def execute_question(question: str, profile: str, session_id: Optional[str], route: str):
    """Exécute une question utilisateur et enregistre les informations utiles."""
    global engine
    started = time.perf_counter()
    session_id, memory = sessions.get_memory(session_id)
    try:
        with engine_lock:
            current_engine = engine
        if current_engine is None:
            raise HTTPException(status_code=500, detail='Engine non chargé')
        with answer_lock:
            current_engine.memory = memory
            result = current_engine.answer(question, profile=profile)
            sessions.save()
        response_time = time.perf_counter() - started
        fallback = result.get('answer', '') == SYSTEM_FALLBACK
        metrics.record_question(response_time_seconds=response_time, fallback=fallback, timestamp=now_iso())
        log_chat_event(session_id=session_id, question=question, result=result, response_time_seconds=response_time, profile=profile, route=route, error=None)
        return {'session_id': session_id, 'answer': result.get('answer', ''), 'action': result.get('action'), 'path': result.get('path'), 'mode': result.get('mode', 'rag'), 'rewritten_question': result.get('rewritten_question', question), 'sources': extract_sources(result), 'response_time_seconds': round(response_time, 4), 'active_slot': get_active_slot(), 'rebuild_running': rebuild_lock.locked()}
    except HTTPException:
        raise
    except Exception as e:
        response_time = time.perf_counter() - started
        message = str(e)
        metrics.record_error(message)
        log_error_event(component='api.ask', message=message, details={'question': question})
        error_result = {'answer': SYSTEM_FALLBACK, 'rewritten_question': question, 'evidence': [], 'mode': 'error'}
        log_chat_event(session_id=session_id, question=question, result=error_result, response_time_seconds=response_time, profile=profile, route=route, error=message)
        return {'session_id': session_id, 'answer': SYSTEM_FALLBACK, 'action': None, 'path': None, 'mode': 'error', 'rewritten_question': question, 'sources': [], 'response_time_seconds': round(response_time, 4), 'active_slot': get_active_slot(), 'rebuild_running': rebuild_lock.locked(), 'error': message}

@app.post('/ask')
def ask(payload: AskRequest):
    """Endpoint principal qui reçoit une question et retourne une réponse complète."""
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail='Question vide')
    return execute_question(question=question, profile=payload.profile, session_id=payload.session_id, route='/ask')

@app.get('/ask-stream')
async def ask_stream(question: str=Query(...), profile: str=Query('ALL'), session_id: Optional[str]=Query(None)):
    """Endpoint qui renvoie progressivement la réponse au format streaming."""
    metrics.record_stream()

    async def event_generator():
        """Génère les événements SSE utilisés pour envoyer une réponse en streaming."""
        yield sse_event('status', {'message': 'Recherche en cours...'})
        result = execute_question(question=question.strip(), profile=profile, session_id=session_id, route='/ask-stream')
        yield sse_event('metadata', {'session_id': result['session_id'], 'path': result.get('path'), 'sources': result.get('sources', []), 'response_time_seconds': result.get('response_time_seconds')})
        async for chunk in stream_text_as_sse(result.get('answer', '')):
            yield chunk
        yield sse_event('done', {'message': 'completed'})
    return StreamingResponse(event_generator(), media_type='text/event-stream')

@app.post('/rebuild')
def rebuild():
    """Reconstruit manuellement l’index de connaissances."""
    global engine
    if not rebuild_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail='Rebuild déjà en cours')
    old_engine = None
    try:
        inactive_slot = get_inactive_slot()
        new_engine = build_engine_in_slot(inactive_slot, force_rebuild=True)
        with engine_lock:
            old_engine = engine
            engine = new_engine
            set_active_slot(inactive_slot)
        metrics.record_rebuild(now_iso())
        return {'message': 'Index reconstruit et activé', 'active_slot': inactive_slot}
    except Exception as e:
        metrics.record_error(str(e))
        log_error_event(component='api.rebuild', message=str(e))
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        rebuild_lock.release()
        close_engine(old_engine)

@app.post('/clear')
def clear_chat(payload: Optional[ClearSessionRequest]=None):
    """Vide l’historique associé à une session utilisateur."""
    if payload and payload.session_id:
        found = sessions.clear_session(payload.session_id)
        return {'message': 'Session vidée' if found else 'Session introuvable'}
    sessions.clear_all()
    return {'message': 'Toutes les sessions ont été vidées'}

@app.get('/admin/status')
def admin_status(x_admin_key: Optional[str]=Header(None)):
    """Retourne l’état général de l’administration."""
    require_admin(x_admin_key)
    return {'engine_loaded': engine is not None, 'active_slot': get_active_slot(), 'rebuild_running': rebuild_lock.locked(), 'sessions_count': len(sessions.list_sessions()), 'kb_folder': KB_FOLDER, 'pdf_folder': PDF_FOLDER}

@app.get('/admin/metrics')
def admin_metrics(x_admin_key: Optional[str]=Header(None)):
    """Retourne les métriques d’utilisation de l’application."""
    require_admin(x_admin_key)
    return metrics.snapshot()

@app.get('/admin/index-info')
def admin_index_info(x_admin_key: Optional[str]=Header(None)):
    """Retourne les informations de version et de slot de l’index."""
    require_admin(x_admin_key)
    active_slot = get_active_slot()
    _, signature_path = slot_to_paths(active_slot)
    return {'active_slot': active_slot, 'latest': read_latest_index_version(signature_path), 'history': read_index_versions(signature_path, limit=20)}

@app.get('/admin/sessions')
def admin_sessions(x_admin_key: Optional[str]=Header(None)):
    """Liste les sessions enregistrées."""
    require_admin(x_admin_key)
    return {'sessions': sessions.list_sessions()}

@app.get('/admin/logs')
def admin_logs(x_admin_key: Optional[str]=Header(None), limit: int=Query(50, ge=1, le=500)):
    """Retourne les derniers logs de conversation."""
    require_admin(x_admin_key)
    return {'logs': read_last_jsonl(CHAT_LOG_FILE, limit=limit)}

@app.get('/admin/errors')
def admin_errors(x_admin_key: Optional[str]=Header(None), limit: int=Query(50, ge=1, le=500)):
    """Retourne les derniers logs d’erreurs."""
    require_admin(x_admin_key)
    return {'errors': read_last_jsonl(ERROR_LOG_FILE, limit=limit)}

@app.post('/admin/rebuild')
def admin_rebuild(x_admin_key: Optional[str]=Header(None)):
    """Déclenche une reconstruction complète de l’index depuis l’administration."""
    require_admin(x_admin_key)
    return rebuild()

@app.post('/admin/clear-session')
def admin_clear_session(payload: ClearSessionRequest, x_admin_key: Optional[str]=Header(None)):
    """Supprime une session précise depuis l’administration."""
    require_admin(x_admin_key)
    found = sessions.clear_session(payload.session_id)
    return {'message': 'Session vidée' if found else 'Session introuvable'}

@app.post('/admin/clear-all-sessions')
def admin_clear_all_sessions(x_admin_key: Optional[str]=Header(None)):
    """Supprime toutes les sessions depuis l’administration."""
    require_admin(x_admin_key)
    sessions.clear_all()
    return {'message': 'Toutes les sessions ont été vidées'}
