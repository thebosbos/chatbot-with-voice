import threading
from watchdog.events import FileSystemEventHandler

class ReindexWatcher(FileSystemEventHandler):
    """Surveille les modifications des dossiers de connaissances pour relancer l’indexation."""

    def __init__(self, rebuild_callback, debounce_seconds: float=2.0):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.rebuild_callback = rebuild_callback
        self.debounce_seconds = debounce_seconds
        self.timer = None
        self.lock = threading.Lock()

    def on_any_event(self, event):
        """Réagit à une modification détectée dans les dossiers surveillés."""
        if event.is_directory:
            return
        path = event.src_path.lower()
        if not path.endswith(('.txt', '.pdf')):
            return
        with self.lock:
            if self.timer:
                self.timer.cancel()
            self.timer = threading.Timer(self.debounce_seconds, self.rebuild_callback)
            self.timer.start()
