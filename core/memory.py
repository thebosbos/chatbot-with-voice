from typing import List, Tuple
from .config import MEMORY_SIZE
from .utils import normalize_text

class ConversationMemory:
    """Gère l’historique court de conversation pour une session donnée."""

    def __init__(self, size: int=MEMORY_SIZE):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.size = size
        self.history: List[Tuple[str, str]] = []

    def add(self, user_text: str, assistant_text: str):
        """Ajoute un échange utilisateur/réponse dans l’historique."""
        self.history.append((user_text, assistant_text))
        self.history = self.history[-self.size:]

    def clear(self):
        """Vide l’historique conservé en mémoire."""
        self.history = []

    def build_memory_context(self) -> str:
        """Construit un résumé court de l’historique pour contextualiser la réponse."""
        if not self.history:
            return ''
        lines = []
        for user_text, assistant_text in self.history[-self.size:]:
            lines.append(f'Utilisateur : {normalize_text(user_text)}')
            lines.append(f'Assistant : {normalize_text(assistant_text)}')
        return '\n'.join(lines).strip()
