import json
import os
from datetime import datetime
from typing import Any, Dict
from core.config import MODEL_PATH

def _version_file_for_signature(signature_path: str) -> str:
    """Calcule le nom du fichier de version associé à une signature."""
    folder = os.path.dirname(signature_path) or '.'
    return os.path.join(folder, 'index_versions.jsonl')

def save_index_version(*, signature_path: str, signature: Dict[str, Any], chunk_counts: Dict[str, int], qdrant_path: str):
    """Sauvegarde les métadonnées d’une version d’index."""
    os.makedirs(os.path.dirname(signature_path) or '.', exist_ok=True)
    record = {'index_version': datetime.now().strftime('%Y%m%d_%H%M%S'), 'created_at': datetime.now().isoformat(timespec='seconds'), 'signature_path': signature_path, 'qdrant_path': qdrant_path, 'model_path': MODEL_PATH, 'chunk_counts': chunk_counts, 'signature': signature}
    version_file = _version_file_for_signature(signature_path)
    with open(version_file, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')
    latest_file = os.path.join(os.path.dirname(signature_path) or '.', 'latest_index_version.json')
    with open(latest_file, 'w', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

def read_latest_index_version(signature_path: str) -> Dict[str, Any]:
    """Lit les métadonnées de la dernière version d’index."""
    latest_file = os.path.join(os.path.dirname(signature_path) or '.', 'latest_index_version.json')
    if not os.path.exists(latest_file):
        return {}
    try:
        with open(latest_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def read_index_versions(signature_path: str, limit: int=20):
    """Lit l’historique des versions d’index."""
    version_file = _version_file_for_signature(signature_path)
    if not os.path.exists(version_file):
        return []
    with open(version_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()[-limit:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out
