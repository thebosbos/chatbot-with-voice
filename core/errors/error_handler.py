from typing import Any, Dict, Optional
from core.config import SYSTEM_FALLBACK
from core.logging_system.chat_logger import log_error_event

def safe_fallback(component: str, error: Exception, details: Optional[Dict[str, Any]]=None) -> Dict[str, Any]:
    """Retourne un message de secours lorsque le traitement échoue."""
    message = str(error)
    log_error_event(component=component, message=message, details=details or {})
    return {'answer': SYSTEM_FALLBACK, 'error': message, 'mode': 'fallback_error', 'evidence': []}
