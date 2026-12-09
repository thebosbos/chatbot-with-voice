import os
from typing import List
from .config import SOURCE_PRIORITY
from .schemas import ChunkRecord
from .utils import detect_section_title, extract_block_id, extract_block_title, extract_block_type, normalize_text, safe_exists, sliding_chunks, split_kb_atomic_blocks, stable_id

class KBFolderIngestor:
    """Charge les fichiers texte de la base de connaissances et les transforme en blocs exploitables."""

    def __init__(self, kb_folder: str):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.kb_folder = kb_folder

    def _extract_one_file(self, path: str) -> List[ChunkRecord]:
        """Extrait les blocs exploitables depuis un fichier texte."""
        with open(path, 'r', encoding='utf-8') as f:
            raw = normalize_text(f.read())
        records: List[ChunkRecord] = []
        file_name = os.path.basename(path)
        if not raw:
            return records
        if 'TYPE:' in raw and 'ID:' in raw:
            blocks = split_kb_atomic_blocks(raw)
            for idx, block in enumerate(blocks):
                block = normalize_text(block)
                if not block:
                    continue
                block_id = extract_block_id(block)
                block_type = extract_block_type(block)
                block_title = extract_block_title(block)
                records.append(ChunkRecord(chunk_id=stable_id(f'kb_{file_name}_{idx}_{block_id}', block), text=block, source_type='kb', source_name=file_name, page_number=None, section_title=block_title or detect_section_title(block), priority=SOURCE_PRIORITY['kb'], origin_detail=block_id, block_type=block_type))
            return records
        chunks = sliding_chunks(raw)
        for idx, chunk in enumerate(chunks):
            records.append(ChunkRecord(chunk_id=stable_id(f'kb_{file_name}_{idx}', chunk), text=chunk, source_type='kb', source_name=file_name, page_number=None, section_title=detect_section_title(chunk), priority=SOURCE_PRIORITY['kb'], origin_detail=f'chunk_{idx + 1}', block_type='text'))
        return records

    def extract(self) -> List[ChunkRecord]:
        """Extrait tous les blocs de connaissance depuis une source donnée."""
        safe_exists(self.kb_folder, 'Dossier KB')
        files = [os.path.join(self.kb_folder, name) for name in sorted(os.listdir(self.kb_folder)) if name.lower().endswith('.txt')]
        if not files:
            raise FileNotFoundError(f'Aucun fichier .txt trouvé dans : {self.kb_folder}')
        all_records: List[ChunkRecord] = []
        for path in files:
            all_records.extend(self._extract_one_file(path))
        return all_records
