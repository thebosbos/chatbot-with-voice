from dataclasses import dataclass
from typing import Optional

@dataclass
class ChunkRecord:
    """Structure représentant un bloc de connaissance indexable."""
    chunk_id: str
    text: str
    source_type: str
    source_name: str
    page_number: Optional[int]
    section_title: Optional[str]
    priority: int
    origin_detail: Optional[str] = None
    block_type: Optional[str] = None
