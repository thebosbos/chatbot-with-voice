import os
import re
from typing import Any, Dict, List, Optional, Tuple
from llama_cpp import Llama
from sentence_transformers import CrossEncoder
from .config import MAX_CONTEXT_CHARS, MIN_SEMANTIC_SCORE, MODEL_PATH, RERANK_MODEL_NAME, SOURCE_BOOSTS, SYSTEM_FALLBACK, TOP_K_FINAL, TOP_K_VECTOR
from .memory import ConversationMemory
from .utils import extract_action_line, extract_answer_line, extract_path_line, extract_profiles_line, is_navigation_question, lexical_overlap_score, normalize_text, sigmoid
from .vector_store import VectorStore
from .logging_system.chat_logger import log_error_event

class RAGEngine:
    """Moteur principal chargé de rechercher le contexte et de générer une réponse fiable."""

    def __init__(self, store: VectorStore):
        """Initialise l’objet avec les dépendances nécessaires."""
        self.store = store
        self.memory = ConversationMemory()
        self.reranker = CrossEncoder(RERANK_MODEL_NAME)
        self.llm = Llama(model_path=MODEL_PATH, n_ctx=8192, n_threads=min(8, os.cpu_count() or 4), temperature=0.0, logits_all=False, verbose=False)

    def _route_non_business(self, question: str) -> Optional[str]:
        """Traite les salutations et messages simples hors procédure métier."""
        q = normalize_text(question).lower()
        if q in {'bonjour', 'salut', 'hello', 'bonsoir'}:
            return 'Bonjour. Comment puis-je vous aider sur SCMTools ?'
        return None

    def _route_out_of_scope_sensitive(self, question: str) -> Optional[str]:
        """
        Hard safety/business-scope filter.

        These topics are outside the collaborator help scope of SCMTools KB.
        We return the fallback directly, without retrieval, without path/action,
        to avoid hallucinated procedures.
        """
        q = normalize_text(question).lower().replace('’', "'")
        sensitive_patterns = ['modifier le salaire', 'changer le salaire', "salaire d'un collaborateur", 'salaire d’un collaborateur', 'modifier salaire', 'augmenter salaire', "paie d'un collaborateur", 'paie d’un collaborateur', 'supprimer un collaborateur', 'supprimer employe', 'supprimer employé', 'supprimer utilisateur', 'supprimer un compte', 'créer un compte', 'creer un compte', 'créer un administrateur', 'creer un administrateur', 'compte administrateur', "droits d'accès", "droits d'acces", 'modifier les droits', 'changer les droits', 'role admin', 'rôle admin', 'valider les congés', 'valider les conges', 'approuver une demande', 'refuser une demande', 'en tant que manager', 'manager valide', 'validation manager', 'base de données', 'base de donnees', 'modifier la base', 'qdrant', 'serveur', 'vpn', 'configurer le serveur', 'changer le logo', 'publier le planning', 'planning de toute une équipe', 'planning de toute une equipe', 'exporter toutes les absences', 'notification à tous', 'notification a tous']
        if any((pattern in q for pattern in sensitive_patterns)):
            return SYSTEM_FALLBACK
        return None

    def _is_contextual_followup(self, question: str) -> bool:
        """
        Returns True only for short/vague follow-up questions that need
        conversation memory to be understood.

        Clear questions like:
        - comment faire une demande de congé ?
        - où voir mon planning ?
        should NOT be rewritten by the LLM.
        """
        q = normalize_text(question).lower().strip()
        if not q:
            return False
        if not self.memory.history:
            return False
        q_clean = q.replace('’', "'")
        vague_exact = {'et après', 'et apres', "et pour l'annuler", 'et pour annuler', 'et pour le supprimer', 'et pour la supprimer', 'et pour le suivre', 'et pour la suivre', 'comment faire', 'où voir ça', 'ou voir ca', 'où voir cela', 'ou voir cela', 'et ça', 'et ca'}
        if q_clean.rstrip(' ?!.') in vague_exact:
            return True
        vague_starters = ('et ', 'et pour ', 'et si ', 'et après', 'et apres', 'après ', 'apres ', 'ensuite', 'puis ', 'pour ça', 'pour ca', 'pour cela')
        if any((q_clean.startswith(starter) for starter in vague_starters)):
            return True
        vague_markers = (' ça', ' ca', ' cela', ' ceci', 'cette demande', 'cette page', 'ce document', "l'annuler", "l'annulation", 'le supprimer', 'la supprimer', 'le suivre', 'la suivre', "l'ouvrir")
        if len(q_clean.split()) <= 7 and any((marker in q_clean for marker in vague_markers)):
            return True
        return False

    def _get_query_for_retrieval(self, question: str) -> str:
        """
        Uses LLM rewriting only when the current question is a contextual
        follow-up. This avoids harmful rewrites for already clear questions.
        """
        if not self._is_contextual_followup(question):
            return question
        rewritten = self._rewrite_question_with_llm(question)
        rewritten_clean = normalize_text(rewritten)
        if not rewritten_clean:
            return question
        bad_markers = ['tu reformules', 'règles', 'regles', 'historique récent', 'historique recent', 'question actuelle', 'question reformulée', 'question reformulee', 'réponse', 'reponse', 'answer:', 'path:', 'steps:', 'type:']
        if any((marker in rewritten_clean.lower() for marker in bad_markers)):
            return question
        if len(rewritten_clean) > max(120, len(question) * 3):
            return question
        return rewritten_clean

    def _rewrite_question_with_llm(self, question: str) -> str:
        """Reformule une question courte en utilisant le contexte de conversation."""
        memory_context = self.memory.build_memory_context()
        prompt = f"""\nTu reformules une question utilisateur pour améliorer la recherche documentaire SCMTools.\n\nRègles :\n- Ne réponds jamais à la question.\n- Reformule seulement la question.\n- Si la question contient "ça", "ce", "cette demande", "le", "la", "l'", "lui", utilise l'historique pour remplacer par le sujet exact.\n- Si l'utilisateur dit "et pour annuler ?", "et après ?", "comment faire ?", utilise le dernier sujet de conversation.\n- Si la question est déjà claire, recopie-la simplement.\n- Ne donne jamais de chemin.\n- Ne donne jamais de procédure.\n- Ne donne jamais de réponse.\n- Une seule ligne courte.\n\nHistorique récent :\n{(memory_context if memory_context else 'Aucun')}\n\nQuestion actuelle :\n{question}\n\nQuestion reformulée :\n""".strip()
        output = self.llm(prompt, max_tokens=80, stop=['\n\n', 'Question actuelle :', 'Historique récent :', 'Réponse :', 'ANSWER:'])
        rewritten = normalize_text(output['choices'][0]['text'])
        if not rewritten or len(rewritten) < 3:
            return question
        bad_markers = ['path :', 'réponse', 'reponse', 'answer:', 'steps:', 'type:']
        if any((marker in rewritten.lower() for marker in bad_markers)):
            return question
        return rewritten

    def _detect_question_domain(self, question: str) -> Optional[str]:
        """Identifie le domaine fonctionnel visé par la question."""
        q = normalize_text(question).lower()
        domains = {'login': ['login', 'connexion', 'connecter', 'authentification', 'mot de passe oublié', 'mot de passe oublie', 'identifiant'], 'demande_absence': ['demande absence', 'demander absence', 'poser conge', 'poser congé', 'faire conge', 'faire congé', 'passer conge', 'passer congé', 'teletravail', 'télétravail', 'demi journee', 'demi-journée', 'shift', 'conge paye', 'congé payé', 'nouvelle demande'], 'mes_absences': ['mes absences', 'historique absence', 'historique de mes demandes', 'statut demande', 'etat demande', 'état demande', 'suivi absence', 'solde conge', 'solde congé', 'supprimer demande', 'annuler demande', 'demandes en cours', 'apercu des soldes', 'aperçu des soldes', 'apercu des totaux', 'aperçu des totaux'], 'planning': ['planning', 'horaire', 'horaires', 'calendrier', 'equipe', 'équipe', 'semaine', 'semaines', 'jour off', 'journée off', 'repos hebdomadaire', 'teletravail planning', 'télétravail planning'], 'documents': ['document', 'documents', 'attestation', 'fiche de paie', 'fiches de paie', 'bulletin salaire', 'bulletins salaire', 'certificat', 'historique document'], 'profil': ['profil', 'parametre', 'paramètre', 'mot de passe', 'paie', 'compte', 'informations personnelles', 'information sur le profil', 'informations sur le profil', 'éléments de paie', 'elements de paie', 'matricule', 'trigramme'], 'publications': ['publication', 'publications', 'reglement', 'règlement', 'actualite', 'actualité', 'communication', 'opportunite', 'opportunité', 'formation', 'convention', 'avantage'], 'annuaire': ['annuaire', 'collaborateur', 'collaborateurs', 'employe', 'employé', 'collegue', 'collègue', 'telephone', 'téléphone', 'email', 'mail', 'contact']}
        for domain, keywords in domains.items():
            if any((k in q for k in keywords)):
                return domain
        return None

    def _detect_chunk_domain(self, text: str, source_name: str='') -> Optional[str]:
        """Identifie le domaine fonctionnel d’un bloc de connaissance."""
        t = normalize_text(text + ' ' + source_name).lower()
        if any((x in t for x in ['login_page', 'connexion', 'authentification', 'mot de passe oublié', 'mot de passe oublie'])):
            return 'login'
        if any((x in t for x in ['absence_request', "demande d'absence", "demande & déclaration d'absence", "demande & declaration d'absence"])):
            return 'demande_absence'
        if any((x in t for x in ['absences_', 'mes absences', 'apercu de mes absences', 'aperçu de mes absences', 'historique de mes demandes', 'aperçu des soldes', 'apercu des soldes'])):
            return 'mes_absences'
        if 'planning' in t or 'passer une demande' in t:
            return 'planning'
        if any((x in t for x in ['documents_', 'mes documents', 'document ou attestation', 'fiche de paie', 'attestation de travail'])):
            return 'documents'
        if any((x in t for x in ['profile_', 'profil', 'parametre', 'paramètre', 'information sur le profil', 'informations sur le profil', 'éléments de paie', 'elements de paie', 'changer le mot de passe', 'matricule', 'trigramme'])):
            return 'profil'
        if any((x in t for x in ['publications_', 'publications', 'réglementaires', 'reglementaires', 'opportunités internes', 'opportunites internes'])):
            return 'publications'
        if any((x in t for x in ['annuaire', 'collaborateurs', 'utilisateurs', 'collaborator_'])):
            return 'annuaire'
        return None

    def _validate_ranked_results(self, original_question: str, rewritten_question: str, ranked: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Filtre les résultats qui ne correspondent pas au domaine demandé."""
        if not ranked:
            return []
        question_domain = self._detect_question_domain(rewritten_question)
        valid = []
        for item in ranked:
            payload = item['payload']
            text = normalize_text(payload.get('text', ''))
            source_name = payload.get('source_name', '')
            lexical = lexical_overlap_score(rewritten_question, text)
            semantic = item.get('semantic_score', 0.0)
            final_score = item.get('final_score', 0.0)
            chunk_domain = self._detect_chunk_domain(text, source_name)
            if question_domain and chunk_domain and (question_domain != chunk_domain):
                if not (question_domain == 'demande_absence' and chunk_domain == 'planning'):
                    continue
            if semantic < 0.3:
                continue
            if lexical < 0.15 and final_score < 0.5:
                continue
            valid.append(item)
        if not valid:
            strong = [item for item in ranked if item.get('semantic_score', 0.0) >= 0.42 and item.get('final_score', 0.0) >= 0.58]
            return strong[:TOP_K_FINAL]
        return valid[:TOP_K_FINAL]

    def _hybrid_rank(self, query_for_ranking: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Classe les résultats en combinant similarité, mots-clés et reranking."""
        if not items:
            return []
        pairs = [(query_for_ranking, item['payload']['text']) for item in items]
        try:
            rerank_logits = self.reranker.predict(pairs)
        except Exception as e:
            log_error_event(component='rag_engine.reranker', message=str(e), details={'query': query_for_ranking})
            rerank_logits = [0.0 for _ in pairs]
        ranked = []
        q_lower = normalize_text(query_for_ranking).lower()
        navigation_query = is_navigation_question(query_for_ranking)
        for item, rr in zip(items, rerank_logits):
            payload = item['payload']
            raw_text = payload['text']
            text_norm = normalize_text(raw_text)
            text_lower = text_norm.lower()
            semantic_score = float(item['vector_score'])
            if semantic_score < MIN_SEMANTIC_SCORE:
                continue
            lexical_score = lexical_overlap_score(query_for_ranking, raw_text)
            rerank_score = sigmoid(float(rr))
            source_boost = SOURCE_BOOSTS.get(payload['source_type'], 0.0)
            exact_phrase_boost = 0.0
            block_type_boost = 0.0
            path_boost = 0.0
            block_type = str(payload.get('block_type', '')).lower()
            if navigation_query:
                if block_type == 'navigation':
                    block_type_boost += 0.25
                if re.search('(?im)^PATH:\\s*', raw_text):
                    path_boost += 0.35
            if any((x in q_lower for x in ['comment', 'étapes', 'etapes', 'faire', 'passer', 'réinitialiser', 'reinitialiser'])):
                if block_type == 'procedure':
                    block_type_boost += 0.18
            if any((x in q_lower for x in ['règle', 'regle', 'autorisé', 'autorise', 'possible', 'supprimer'])):
                if block_type == 'rule':
                    block_type_boost += 0.16
            if any((x in q_lower for x in ['statut', 'validation', 'refus', 'état', 'etat'])):
                if block_type in {'state', 'workflow'}:
                    block_type_boost += 0.16
            if 'congé' in q_lower or 'conge' in q_lower or 'absence' in q_lower:
                if 'congé' in text_lower or 'conge' in text_lower or 'absence' in text_lower:
                    exact_phrase_boost += 0.05
            if 'fiche de paie' in q_lower or 'paie' in q_lower:
                if 'fiche de paie' in text_lower or 'paie' in text_lower:
                    exact_phrase_boost += 0.05
            if 'mot de passe' in q_lower or 'login' in q_lower:
                if 'mot de passe' in text_lower or 'login' in text_lower:
                    exact_phrase_boost += 0.05
            if 'notification' in q_lower:
                if 'notification' in text_lower:
                    exact_phrase_boost += 0.05
            synonym_groups = [(['demande', 'absence', 'congé', 'conge', 'télétravail', 'teletravail'], ['demande', 'absence', 'congé', 'conge', 'télétravail', 'teletravail']), (['document', 'attestation', 'fiche', 'paie', 'bulletin'], ['document', 'attestation', 'fiche', 'paie', 'bulletin']), (['planning', 'horaire', 'calendrier', 'off', 'repos'], ['planning', 'horaire', 'calendrier', 'off', 'repos']), (['profil', 'paramètre', 'parametre', 'mot de passe', 'compte'], ['profil', 'paramètre', 'parametre', 'mot de passe', 'compte'])]
            for query_words, text_words in synonym_groups:
                if any((word in q_lower for word in query_words)) and any((word in text_lower for word in text_words)):
                    exact_phrase_boost += 0.04
                    break
            final_score = 0.34 * semantic_score + 0.21 * lexical_score + 0.22 * rerank_score + source_boost + exact_phrase_boost + block_type_boost + path_boost
            ranked.append({'payload': payload, 'semantic_score': semantic_score, 'lexical_score': lexical_score, 'rerank_score': rerank_score, 'final_score': final_score})
        ranked.sort(key=lambda x: x['final_score'], reverse=True)
        return ranked

    def retrieve(self, question: str) -> Tuple[str, List[Dict[str, Any]]]:
        """Recherche les passages les plus utiles dans la base vectorielle."""
        rewritten_question = self._get_query_for_retrieval(question)
        initial = self.store.search(rewritten_question, limit=TOP_K_VECTOR)
        ranked = self._hybrid_rank(rewritten_question, initial)[:TOP_K_FINAL]
        return (rewritten_question, ranked)

    def _build_context(self, ranked: List[Dict[str, Any]]) -> str:
        """Construit le contexte textuel fourni au moteur de réponse."""
        if not ranked:
            return ''
        blocks = []
        total = 0
        for idx, item in enumerate(ranked, start=1):
            payload = item['payload']
            piece = normalize_text(payload['text'])
            source_name = payload.get('source_name', 'inconnu')
            page_number = payload.get('page_number')
            if page_number:
                block = f'Information {idx} | Page {page_number} | {source_name}\n{piece}'
            else:
                block = f'Information {idx} | {source_name}\n{piece}'
            if total + len(block) > MAX_CONTEXT_CHARS:
                break
            blocks.append(block)
            total += len(block)
        return '\n\n'.join(blocks)

    def _prompt_answer(self, question: str, context: str) -> str:
        """Construit le prompt final à partir de la question et du contexte."""
        return f"""\nTu es un assistant SCMTools fiable, précis et humain.\n\nObjectif :\nRépondre correctement à la question de l'utilisateur avec les informations disponibles.\n\nRègles obligatoires :\n- Réponds uniquement avec les informations fournies.\n- Ne mélange jamais deux fonctionnalités différentes.\n- Si la question concerne une demande d'absence, ne réponds pas avec Mes absences sauf si la question parle de suivi, historique, statut ou suppression.\n- Si la question concerne Mes absences, ne réponds pas avec Demande d'absence sauf si la question parle de créer une nouvelle demande.\n- Si plusieurs informations utiles répondent à la question, combine-les sans répéter.\n- Si une procédure est disponible, donne les étapes utiles une seule fois.\n- Ne répète jamais les mêmes étapes deux fois.\n- Ne dis jamais : "Voici les étapes détaillées" après avoir déjà donné les étapes.\n- Ne jamais ajouter de note générique.\n- Ne jamais dire : "selon votre version", "cela peut varier", "il est important de noter".\n- Ne donne pas toute la page si l'utilisateur demande seulement une information précise.\n- Pour une question qui commence par "pourquoi", "c'est quoi", "c’est quoi", "quelle est la différence", "explique", ou "que veut dire", réponds en 1 à 3 phrases maximum.\n- Pour une question de définition ou d'explication, ne donne pas de chemin sauf si l'utilisateur demande explicitement où cliquer ou où accéder.\n- Si un PATH est présent et que la question demande où aller, où cliquer, où trouver, comment accéder ou comment ouvrir, affiche le chemin.\n- Si une règle, limite ou condition existe, indique-la clairement.\n- Ne fabrique jamais une information absente.\n- Si l'information n'est pas clairement présente, réponds exactement :\nJe ne sais pas, veuillez contacter votre manager.\n- Ne mentionne jamais : source, contexte, chunk, metadata, document, fichier.\n\nStyle :\n- Réponse humaine, claire et professionnelle.\n- Utilise des phrases simples.\n- Donne d'abord la réponse directe.\n- Pour les questions simples, réponds court.\n- Pour les procédures, utilise une seule liste numérotée.\n- Pour les définitions, évite les listes longues.\n\nInformations utiles :\n{context}\n\nQuestion utilisateur :\n{question}\n\nRéponse complète :\n<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n""".strip()

    def _filter_by_profile(self, ranked: List[Dict[str, Any]], profile: str) -> List[Dict[str, Any]]:
        """Filtre les blocs de connaissance selon le profil utilisateur."""
        profile = normalize_text(profile or 'ALL').upper()
        if not profile or profile == 'ALL':
            return ranked
        filtered = []
        for item in ranked:
            text = normalize_text(item['payload'].get('text', ''))
            allowed_profiles = extract_profiles_line(text)
            if 'ALL' in allowed_profiles or profile in allowed_profiles:
                filtered.append(item)
        return filtered

    def _extract_navigation_info(self, ranked):
        """Extrait les informations de navigation depuis un bloc de connaissance."""
        if not ranked:
            return (None, None)
        for item in ranked:
            text = normalize_text(item['payload']['text'])
            path = extract_path_line(text)
            action = extract_action_line(text)
            if path:
                return (path, action)
        return (None, None)

    def _extractive_fallback(self, ranked: List[Dict[str, Any]]) -> str:
        """Produit une réponse courte directement depuis les passages trouvés."""
        if not ranked:
            return SYSTEM_FALLBACK
        chosen = normalize_text(ranked[0]['payload']['text'])
        direct_answer = extract_answer_line(chosen)
        if direct_answer:
            details = []
            steps_match = re.search('(?ims)^STEPS:\\s*(.+?)(?:\\n[A-Z_]+:|\\Z)', chosen)
            if steps_match:
                steps = normalize_text(steps_match.group(1))
                if steps:
                    details.append(steps)
            rules_match = re.search('(?ims)^RULES:\\s*(.+?)(?:\\n[A-Z_]+:|\\Z)', chosen)
            if rules_match:
                rules = normalize_text(rules_match.group(1))
                if rules:
                    details.append(rules)
            if details:
                return direct_answer + '\n\n' + '\n\n'.join(details)
            return direct_answer
        lines = [line.strip() for line in chosen.split('\n') if line.strip()]
        cleaned = []
        skip_headers = {'TYPE:', 'ID:', 'TITLE:', 'TRIGGERS:', 'SOURCE:', 'PATH:', 'ACTION:', 'TEXT:', 'NOTES:', 'RULES:', 'VALUES:', 'POINTS:', 'UI_ELEMENTS:', 'DETAILS:', 'LIMITS:', 'EXAMPLES:', 'EXTRA_INFO_BUTTONS:', 'ANSWER:'}
        in_triggers = False
        for line in lines:
            if line.startswith('TRIGGERS:'):
                in_triggers = True
                continue
            if any((line.startswith(h) for h in skip_headers)):
                in_triggers = False
                continue
            if in_triggers:
                continue
            cleaned.append(line)
        answer = '\n'.join(cleaned[:12]).strip()
        if answer:
            return answer
        sentences = re.split('(?<=[.!?])\\s+', chosen)
        answer = ' '.join(sentences[:3]).strip()
        return answer if answer else SYSTEM_FALLBACK

    def _is_explanation_question(self, question: str) -> bool:
        """Détermine si la question demande une explication générale."""
        q = normalize_text(question).lower().replace('’', "'").strip()
        markers = ["c'est quoi", 'c’est quoi', 'c quoi', 'quelle est la différence', 'quelle est la difference', 'différence entre', 'difference entre', 'pourquoi', 'explique', 'que veut dire', 'ça veut dire quoi', 'ca veut dire quoi']
        return any((marker in q for marker in markers))

    def _clean_answer(self, text: str) -> str:
        """
        Nettoyage post-LLM :
        - supprime les notes génériques
        - supprime les phrases de répétition
        - évite certains débuts de réponse inutiles
        """
        text = normalize_text(text)
        if not text:
            return ''
        skip_phrases = ['voici les étapes détaillées', 'voici les etapes detaillees', 'selon votre version', 'cela peut varier', 'il est important de noter', 'note :']
        lines = text.splitlines()
        cleaned = []
        for line in lines:
            stripped = line.strip()
            lower = stripped.lower()
            if any((phrase in lower for phrase in skip_phrases)):
                continue
            cleaned.append(line)
        cleaned_text = '\n'.join(cleaned).strip()
        cleaned_text = re.sub('\\n{3,}', '\n\n', cleaned_text)
        return cleaned_text.strip()

    def _sanitize_answer(self, answer: str) -> str:
        """Sécurise la réponse finale pour éviter les informations non souhaitées."""
        answer = normalize_text(answer)
        forbidden = ['\\[.*?\\]', '\\bsource\\b.*', '\\bcontexte\\b.*', '\\bmetadata\\b.*', '\\bchunk\\b.*', '\\bfichier\\b.*', '^,+']
        for pat in forbidden:
            answer = re.sub(pat, '', answer, flags=re.IGNORECASE | re.MULTILINE)
        answer = self._clean_answer(answer)
        answer = re.sub('\\n{3,}', '\n\n', answer)
        return answer.strip(' ,.-\n')

    def answer(self, question: str, profile: str='ALL') -> Dict[str, Any]:
        """Retourne la réponse finale accompagnée des sources et informations utiles."""
        routed = self._route_non_business(question)
        if routed:
            return {'answer': routed, 'evidence': [], 'rewritten_question': question}
        out_of_scope = self._route_out_of_scope_sensitive(question)
        if out_of_scope:
            return {'answer': out_of_scope, 'action': None, 'path': None, 'evidence': [], 'rewritten_question': question, 'mode': 'fallback_out_of_scope'}
        rewritten_question, ranked = self.retrieve(question)
        ranked = self._filter_by_profile(ranked, profile)
        ranked = self._validate_ranked_results(question, rewritten_question, ranked)
        if not ranked:
            return {'answer': SYSTEM_FALLBACK, 'action': None, 'path': None, 'evidence': [], 'rewritten_question': rewritten_question, 'mode': 'fallback_no_evidence'}
        path, action = self._extract_navigation_info(ranked)
        if is_navigation_question(question) and path and (not self._is_explanation_question(question)):
            text = f'Vous pouvez accéder à cette fonctionnalité depuis :\n\n{path}'
            if action:
                text += '\n\nVous pouvez cliquer sur le bouton ci-dessous pour ouvrir directement.'
            self.memory.add(question, text)
            return {'answer': text, 'action': action, 'path': path, 'evidence': ranked, 'rewritten_question': rewritten_question}
        context = self._build_context(ranked)
        prompt = self._prompt_answer(question, context)
        try:
            output = self.llm(prompt, max_tokens=420, stop=['<|eot_id|>', 'Question :', 'Vous :'])
            text = normalize_text(output['choices'][0]['text'])
        except Exception as e:
            log_error_event(component='rag_engine.llm', message=str(e), details={'question': question})
            text = self._extractive_fallback(ranked)
        if not text:
            text = self._extractive_fallback(ranked)
        text = self._sanitize_answer(text)
        if not text or len(text) < 10:
            text = self._extractive_fallback(ranked)
        text = self._clean_answer(text)
        is_fallback_answer = normalize_text(text).lower().startswith(normalize_text(SYSTEM_FALLBACK).lower().rstrip('.'))
        is_explanation = self._is_explanation_question(question)
        if is_fallback_answer:
            path = None
            action = None
        elif is_explanation:
            path = None
            action = None
        else:
            if path:
                if path.lower() not in text.lower():
                    text = f'{text}\n\nChemin : {path}'
            if action:
                text = f'{text}\n\nVous pouvez cliquer sur le bouton ci-dessous pour ouvrir directement.'
        self.memory.add(question, text)
        return {'answer': text, 'action': action, 'path': path, 'evidence': ranked, 'rewritten_question': rewritten_question}
