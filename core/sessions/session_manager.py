import json
import os
import threading
import uuid
from typing import Dict, List, Optional
from core.config import MEMORY_SIZE, SESSIONS_FILE
from core.memory import ConversationMemory

class SessionManager:
    """Gère la création, la lecture et la suppression des sessions utilisateur."""

    def __init__(self, path: str=SESSIONS_FILE):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.path = path
        self.lock = threading.Lock()
        self.sessions: Dict[str, ConversationMemory] = {}
        self._load()

    def _ensure_parent(self):
        """Crée le dossier parent d’un fichier si nécessaire."""
        os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)

    def _load(self):
        """Charge les données persistées depuis le disque."""
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, 'r', encoding='utf-8') as f:
                raw = json.load(f)
            for session_id, history in raw.items():
                memory = ConversationMemory(size=MEMORY_SIZE)
                memory.history = [tuple(item) for item in history][-MEMORY_SIZE:]
                self.sessions[session_id] = memory
        except Exception:
            self.sessions = {}

    def save(self):
        """Exécute le traitement associé à save."""
        self._ensure_parent()
        data = {session_id: memory.history for session_id, memory in self.sessions.items()}
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def create_session_id(self) -> str:
        """Génère un identifiant unique pour une nouvelle session."""
        return str(uuid.uuid4())

    def get_memory(self, session_id: Optional[str]) -> tuple[str, ConversationMemory]:
        """Retourne la mémoire associée à une session donnée."""
        with self.lock:
            if not session_id:
                session_id = self.create_session_id()
            if session_id not in self.sessions:
                self.sessions[session_id] = ConversationMemory(size=MEMORY_SIZE)
                self.save()
            return (session_id, self.sessions[session_id])

    def clear_session(self, session_id: str) -> bool:
        """Supprime la mémoire d’une session donnée."""
        with self.lock:
            if session_id not in self.sessions:
                return False
            self.sessions[session_id].clear()
            self.save()
            return True

    def clear_all(self):
        """Supprime toutes les sessions enregistrées."""
        with self.lock:
            for memory in self.sessions.values():
                memory.clear()
            self.save()

    def list_sessions(self) -> List[dict]:
        """Retourne la liste des sessions connues."""
        with self.lock:
            return [{'session_id': sid, 'history_size': len(mem.history)} for sid, mem in self.sessions.items()]
