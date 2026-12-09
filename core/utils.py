import hashlib
import math
import os
import re
from typing import Dict, List, Optional
import fitz
from PIL import Image
import pytesseract
from .config import CHUNK_OVERLAP, CHUNK_SIZE, OCR_LANG, PDF_FOLDER, TESSERACT_CMD
if TESSERACT_CMD and os.path.exists(TESSERACT_CMD):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

def list_pdf_files() -> List[str]:
    """Liste les fichiers PDF présents dans un dossier."""
    files = []
    if os.path.isdir(PDF_FOLDER):
        for name in sorted(os.listdir(PDF_FOLDER)):
            if name.lower().endswith('.pdf'):
                files.append(os.path.join(PDF_FOLDER, name))
    return files

def normalize_text(text: str) -> str:
    """Normalise un texte pour faciliter la comparaison."""
    if not text:
        return ''
    text = text.replace('\r', '\n').replace('\xa0', ' ')
    text = re.sub('[ \\t]+', ' ', text)
    text = re.sub('\\n{3,}', '\n\n', text)
    text = re.sub('[ ]+\\n', '\n', text)
    return text.strip()

def safe_exists(path: str, label: str):
    """Vérifie l’existence d’un chemin sans interrompre l’application."""
    if not os.path.exists(path):
        raise FileNotFoundError(f'{label} introuvable : {path}')

def stable_id(prefix: str, text: str) -> str:
    """Génère un identifiant stable à partir d’une valeur texte."""
    digest = hashlib.md5(text.encode('utf-8', errors='ignore')).hexdigest()
    return f'{prefix}_{digest}'

def stable_int_id(text: str) -> int:
    """Génère un identifiant numérique stable à partir d’une valeur texte."""
    return int(hashlib.md5(text.encode('utf-8', errors='ignore')).hexdigest()[:15], 16)

def file_md5(path: str) -> str:
    """Calcule l’empreinte MD5 d’un fichier."""
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            h.update(chunk)
    return h.hexdigest()

def folder_signature(folder: str) -> Dict[str, str]:
    """Calcule une signature globale pour le contenu d’un dossier."""
    sig = {}
    if not os.path.isdir(folder):
        return sig
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(('.txt', '.pdf')):
            full = os.path.join(folder, name)
            if os.path.isfile(full):
                sig[name] = file_md5(full)
    return sig

def detect_section_title(text: str) -> Optional[str]:
    """Détecte le titre de section associé à un bloc de texte."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0][:120] if lines else None

def split_kb_atomic_blocks(text: str) -> List[str]:
    """Découpe un fichier de connaissance en blocs atomiques."""
    text = text.replace('\r', '\n').replace('\xa0', ' ')
    text = re.sub('\\n{3,}', '\n\n', text).strip()
    blocks = re.split('\\n(?=TYPE:\\s*)', text)
    return [b.strip() for b in blocks if b.strip()]

def extract_block_field(block: str, field_name: str) -> Optional[str]:
    """Extrait la valeur d’un champ dans un bloc structuré."""
    pattern = f'^{re.escape(field_name)}:\\s*(.+)$'
    match = re.search(pattern, block, flags=re.MULTILINE)
    if match:
        return match.group(1).strip()
    return None

def extract_block_type(block: str) -> str:
    """Extrait le type fonctionnel d’un bloc."""
    value = extract_block_field(block, 'TYPE')
    return value.lower().strip() if value else 'text'

def extract_block_id(block: str) -> str:
    """Extrait l’identifiant métier d’un bloc."""
    value = extract_block_field(block, 'ID')
    return value.strip() if value else stable_id('block', block)

def extract_block_title(block: str) -> Optional[str]:
    """Extrait le titre lisible d’un bloc."""
    return extract_block_field(block, 'TITLE')

def extract_path_line(text: str) -> Optional[str]:
    """Extrait le chemin de navigation mentionné dans un bloc."""
    match = re.search('(?im)^PATH:\\s*(.+)$', text)
    if match:
        return normalize_text(match.group(1))
    return None

def extract_answer_line(text: str) -> Optional[str]:
    """Extrait la réponse courte mentionnée dans un bloc."""
    match = re.search('(?ims)^ANSWER:\\s*(.+?)(?:\\n[A-Z_]+:|\\Z)', text)
    if match:
        return normalize_text(match.group(1))
    return None

def extract_action_line(text: str) -> Optional[str]:
    """Extrait l’action utilisateur mentionnée dans un bloc."""
    match = re.search('(?im)^ACTION:\\s*(.+)$', text)
    if match:
        return normalize_text(match.group(1))
    return None

def extract_profiles_line(text: str) -> List[str]:
    """Extrait les profils autorisés mentionnés dans un bloc."""
    match = re.search('(?im)^PROFILES:\\s*(.+)$', text)
    if not match:
        return ['ALL']
    profiles = [p.strip().upper() for p in re.split('[,;]', match.group(1)) if p.strip()]
    return profiles or ['ALL']

def is_navigation_question(question: str) -> bool:
    """Détermine si la question concerne une navigation dans l’interface."""
    q = normalize_text(question).lower().strip()
    starters = ('où', 'ou', 'où trouver', 'ou trouver', 'où voir', 'ou voir', 'où cliquer', 'ou cliquer', 'comment accéder', 'comment acceder', 'chemin', 'path', 'dans quelle rubrique', 'dans quel menu')
    return q.startswith(starters)

def sliding_chunks(text: str, chunk_size: int=CHUNK_SIZE, overlap: int=CHUNK_OVERLAP) -> List[str]:
    """Découpe un long texte en morceaux avec chevauchement."""
    text = normalize_text(text)
    if not text:
        return []
    chunks = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        piece = text[start:end]
        if end < n:
            last_boundary = max(piece.rfind('. '), piece.rfind('\n'), piece.rfind('; '), piece.rfind(': '), piece.rfind('! '), piece.rfind('? '))
            if last_boundary > int(chunk_size * 0.55):
                end = start + last_boundary + 1
                piece = text[start:end]
        piece = piece.strip()
        if piece and len(piece) > 25:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks

def tokenize(text: str) -> List[str]:
    """Transforme un texte en liste de mots normalisés."""
    text = normalize_text(text).lower()
    tokens = re.findall('[a-zA-ZÀ-ÿ0-9_]{2,}', text)
    stop = {'de', 'la', 'le', 'les', 'un', 'une', 'des', 'du', 'dans', 'sur', 'et', 'ou', 'à', 'au', 'aux', 'pour', 'par', 'avec', 'sans', 'que', 'qui', 'quoi', 'est', 'sont', 'je', 'tu', 'il', 'elle', 'nous', 'vous', 'ils', 'elles', 'mon', 'ma', 'mes', 'ton', 'ta', 'tes', 'son', 'sa', 'ses', 'ce', 'cet', 'cette', 'ces', 'en', 'se', 'si', 'plus', 'moins', 'comment', 'quand', 'où', 'ou', 'via', 'faire', 'cest', 'quoi', 'procedure'}
    return [t for t in tokens if t not in stop]

def lexical_overlap_score(query: str, text: str) -> float:
    """Calcule un score de recouvrement lexical entre deux textes."""
    q_tokens = set(tokenize(query))
    t_tokens = set(tokenize(text))
    if not q_tokens or not t_tokens:
        return 0.0
    inter = len(q_tokens & t_tokens)
    denom = max(1, len(q_tokens))
    return min(inter / denom, 1.0)

def sigmoid(x: float) -> float:
    """Applique une normalisation sigmoïde à une valeur numérique."""
    try:
        return 1.0 / (1.0 + math.exp(-x))
    except OverflowError:
        return 0.0 if x < 0 else 1.0

def pixmap_to_pil(pix: fitz.Pixmap) -> Image.Image:
    """Convertit une image PyMuPDF en image PIL."""
    if pix.alpha:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    return Image.frombytes('RGB', [pix.width, pix.height], pix.samples)

def ocr_image_pil(img: Image.Image) -> str:
    """Lance l’OCR sur une image PIL."""
    try:
        text = pytesseract.image_to_string(img, lang=OCR_LANG)
        return normalize_text(text)
    except Exception:
        return ''
