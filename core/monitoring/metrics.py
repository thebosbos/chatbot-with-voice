import json
import os
import threading
from typing import Any, Dict
from core.config import METRICS_FILE

class MetricsStore:
    """Centralise les compteurs et statistiques de supervision de l’application."""

    def __init__(self, path: str=METRICS_FILE):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.path = path
        self.lock = threading.Lock()
        self.data = self._load()

    def _default(self) -> Dict[str, Any]:
        """Retourne la structure initiale des métriques."""
        return {'total_questions': 0, 'total_errors': 0, 'total_fallbacks': 0, 'total_rebuilds': 0, 'total_stream_requests': 0, 'total_admin_requests': 0, 'response_time_total_seconds': 0.0, 'response_time_count': 0, 'last_error': None, 'last_question_at': None, 'last_rebuild_at': None}

    def _load(self) -> Dict[str, Any]:
        """Charge les données persistées depuis le disque."""
        if not os.path.exists(self.path):
            return self._default()
        try:
            with open(self.path, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
            data = self._default()
            data.update(loaded)
            return data
        except Exception:
            return self._default()

    def _save(self):
        """Sauvegarde les données courantes sur disque."""
        os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def record_question(self, response_time_seconds: float, fallback: bool, timestamp: str):
        """Incrémente les statistiques liées aux questions utilisateur."""
        with self.lock:
            self.data['total_questions'] += 1
            self.data['response_time_total_seconds'] += float(response_time_seconds)
            self.data['response_time_count'] += 1
            self.data['last_question_at'] = timestamp
            if fallback:
                self.data['total_fallbacks'] += 1
            self._save()

    def record_error(self, message: str):
        """Incrémente les statistiques d’erreurs."""
        with self.lock:
            self.data['total_errors'] += 1
            self.data['last_error'] = message
            self._save()

    def record_rebuild(self, timestamp: str):
        """Enregistre une opération de reconstruction de l’index."""
        with self.lock:
            self.data['total_rebuilds'] += 1
            self.data['last_rebuild_at'] = timestamp
            self._save()

    def record_stream(self):
        """Incrémente les statistiques liées au streaming."""
        with self.lock:
            self.data['total_stream_requests'] += 1
            self._save()

    def record_admin(self):
        """Incrémente les statistiques liées aux actions administrateur."""
        with self.lock:
            self.data['total_admin_requests'] += 1
            self._save()

    def snapshot(self) -> Dict[str, Any]:
        """Retourne une copie des métriques courantes."""
        with self.lock:
            data = dict(self.data)
        count = max(1, data.get('response_time_count', 0))
        total_questions = max(1, data.get('total_questions', 0))
        data['average_response_time_seconds'] = round(data.get('response_time_total_seconds', 0.0) / count, 4)
        data['fallback_rate'] = round(data.get('total_fallbacks', 0) / total_questions, 4)
        data['error_rate'] = round(data.get('total_errors', 0) / total_questions, 4)
        return data
