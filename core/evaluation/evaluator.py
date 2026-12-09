from typing import Dict, List

def evaluate_answer(answer: str, expected_keywords: List[str]) -> Dict[str, object]:
    """Évalue simplement si une réponse respecte les critères attendus."""
    answer_lower = (answer or '').lower()
    found = [kw for kw in expected_keywords if kw.lower() in answer_lower]
    missing = [kw for kw in expected_keywords if kw.lower() not in answer_lower]
    score = len(found) / max(1, len(expected_keywords))
    return {'score': round(score, 4), 'found': found, 'missing': missing, 'passed': score >= 0.7}
