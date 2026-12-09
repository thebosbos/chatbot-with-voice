import sys
sys.dont_write_bytecode = True
import argparse
import os
import threading
from watchdog.observers import Observer
from core.config import KB_FOLDER, PDF_FOLDER, QDRANT_LOCAL_PATH, TERMINAL_SIGNATURE_FILE
from core.index_builder import build_index, close_engine
from core.logging_system.chat_logger import log_chat_event, now_iso
from core.monitoring.metrics import MetricsStore
from core.sessions.session_manager import SessionManager
from core.watcher import ReindexWatcher

def print_debug(result):
    """Affiche les détails techniques d’une réponse pour le diagnostic."""
    print('=== REQUÊTE REFORMULÉE ===')
    print(result.get('rewritten_question', ''), '\n')
    print('=== EVIDENCE ===')
    for i, item in enumerate(result.get('evidence', []), start=1):
        p = item['payload']
        print(f"{i}. final={item['final_score']:.4f} semantic={item['semantic_score']:.4f} lexical={item['lexical_score']:.4f} rerank={item['rerank_score']:.4f} source={p.get('source_type')} file={p.get('source_name')} page={p.get('page_number')} origin={p.get('origin_detail')} block_type={p.get('block_type')}")
        print(p.get('text', '')[:500], '\n')

def main():
    """Point d’entrée du mode terminal de l’application."""
    parser = argparse.ArgumentParser(description='SCMTools chatbot terminal')
    parser.add_argument('--rebuild', action='store_true', help="Reconstruire l'index au démarrage")
    parser.add_argument('--no-watch', action='store_true', help='Désactiver la surveillance KB/PDF')
    parser.add_argument('--debug', action='store_true', help='Afficher les evidences')
    args = parser.parse_args()
    debug = args.debug
    metrics = MetricsStore()
    sessions = SessionManager()
    session_id, memory = sessions.get_memory('terminal')
    print('Chargement du moteur RAG SCMTools...')
    engine = build_index(force_rebuild=args.rebuild, qdrant_path=QDRANT_LOCAL_PATH, signature_path=TERMINAL_SIGNATURE_FILE)
    engine_lock = threading.Lock()
    observer = None

    def auto_rebuild():
        """Reconstruit automatiquement l’index après une modification des documents."""
        nonlocal engine
        print('\nChangement détecté dans KB/PDF. Vérification de la base...\n')
        with engine_lock:
            close_engine(engine)
            engine = build_index(force_rebuild=False, qdrant_path=QDRANT_LOCAL_PATH, signature_path=TERMINAL_SIGNATURE_FILE)
        print('Base vectorielle prête.\n')
    if not args.no_watch:
        observer = Observer()
        handler = ReindexWatcher(auto_rebuild)
        if os.path.isdir(KB_FOLDER):
            observer.schedule(handler, KB_FOLDER, recursive=False)
        if os.path.isdir(PDF_FOLDER):
            observer.schedule(handler, PDF_FOLDER, recursive=False)
        observer.start()
    print('Assistant prêt.')
    print('Commandes : exit | rebuild | clear | debug_on | debug_off\n')
    try:
        while True:
            question = input('Vous : ').strip()
            if not question:
                continue
            q_lower = question.lower()
            if q_lower == 'exit':
                print('Fermeture.')
                break
            if q_lower == 'rebuild':
                print('Rebuild demandé. Libération mémoire...')
                with engine_lock:
                    close_engine(engine)
                    engine = build_index(force_rebuild=True, qdrant_path=QDRANT_LOCAL_PATH, signature_path=TERMINAL_SIGNATURE_FILE)
                print('Rebuild terminé.\n')
                continue
            if q_lower == 'clear':
                with engine_lock:
                    if hasattr(engine, 'memory'):
                        engine.memory.clear()
                print('Mémoire de conversation vidée.\n')
                continue
            if q_lower == 'debug_on':
                debug = True
                print('DEBUG activé.\n')
                continue
            if q_lower == 'debug_off':
                debug = False
                print('DEBUG désactivé.\n')
                continue
            try:
                with engine_lock:
                    result = engine.answer(question)
                print('\nAssistant :', result['answer'], '\n')
                if debug:
                    print_debug(result)
            except Exception as e:
                print(f'\nErreur pendant la réponse : {e}\n')
    except KeyboardInterrupt:
        print('\nFermeture.')
    finally:
        if observer:
            observer.stop()
            observer.join()
        close_engine(engine)
if __name__ == '__main__':
    main()
