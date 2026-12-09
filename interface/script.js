const API_BASE = "http://127.0.0.1:8000";
const API_URL = `${API_BASE}/ask`;
const CLEAR_URL = `${API_BASE}/clear`;
const HEALTH_URL = `${API_BASE}/health`;
const CHAT_PROFILE = "COLLABORATEUR";

const chatbotBox = document.getElementById("chatbotBox");
const chatbotToggle = document.getElementById("chatbotToggle");
const chatbotClose = document.getElementById("chatbotClose");
const input = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const messagesContainer = document.getElementById("chatbotMessages");
const quickActions = document.getElementById("quickActions");
const clearChatBtn = document.getElementById("clearChatBtn");
const newChatBtn = document.getElementById("newChatBtn");
const darkModeBtn = document.getElementById("darkModeBtn");
const micBtn = document.getElementById("micBtn");
const apiStatusDot = document.getElementById("apiStatusDot");
const apiStatusText = document.getElementById("apiStatusText");

let sessionId = localStorage.getItem("scmtools_session_id");
if (!sessionId) {
  sessionId = crypto.randomUUID();
  localStorage.setItem("scmtools_session_id", sessionId);
}

let selectedVoice = null;
let isSending = false;
let currentButton = null;
let isPaused = false;
let speechRecognition = null;

/**
 * Ouvre la fenêtre du chatbot et prépare le champ de saisie.
 */
function openChatbot() {
  chatbotBox.classList.add("chatbot-open", "is-open");
  chatbotBox.style.display = "flex";
  chatbotToggle.classList.add("is-hidden");
  chatbotToggle.style.display = "none";
  document.body.classList.add("chatbot-is-open");
  input.focus();
  checkApiStatus();
}

/**
 * Ferme la fenêtre du chatbot et arrête la lecture vocale si elle est active.
 */
function closeChatbot() {
  chatbotBox.classList.remove("chatbot-open", "is-open");
  chatbotBox.style.display = "none";
  chatbotToggle.classList.remove("is-hidden");
  chatbotToggle.style.display = "flex";
  document.body.classList.remove("chatbot-is-open");

  if ("speechSynthesis" in window) {
    speechSynthesis.cancel();
  }

  if (speechRecognition) {
    try {
      speechRecognition.abort();
    } catch (error) {
      console.warn("Impossible d'arrêter la reconnaissance vocale.", error);
    }
  }
}

closeChatbot();

/**
 * Affiche la page d’accueil avec les cartes principales.
 */
function goHome() {
  document.getElementById("mainContent").innerHTML = `
    <div class="header">
      <input type="text" placeholder="Chercher..." />
    </div>

    <div class="grid">
      <div class="card green">
        <h3>Production</h3>
        <button type="button" class="scm-action-link" scm-action="Collaborateur/MonPlanning" onclick="openPlanningPage()">Mon Planning</button>
      </div>

      <div class="card red">
        <h3>Absences</h3>

        <button
          type="button"
          class="scm-action-link"
          scm-action="Collaborateur/Me_AbsenceRequest"
          onclick="openAbsenceRequestPage()"
        >
          Demande d'absence
        </button>
      </div>

      <div class="card gray">
        <h3>Document et attestation</h3>
        <button type="button" class="scm-action-link" scm-action="Collaborateur/MesDocuments" onclick="openDocumentsPage()">Mes Documents</button>
      </div>

      <div class="card purple">
        <h3>Communications & News</h3>
        <button type="button" class="scm-action-link" scm-action="Collaborateur/Publications" onclick="openPublicationsPage()">Publications</button>
      </div>
    </div>
  `;
}

/**
 * Affiche la page de demande d’absence.
 */
function openAbsenceRequestPage() {
  document.getElementById("mainContent").innerHTML = `
    <div class="header">
      <input type="text" placeholder="Chercher..." />
    </div>

    <div class="absence-page">
      <h2>Demande & Déclaration d'absence</h2>

      <div class="form-box">
        <label>Type de demande</label>
        <select>
          <option>Congé Payé</option>
          <option>Télétravail</option>
          <option>Congé exceptionnel</option>
          <option>Congé sans solde</option>
          <option>Déplacement</option>
          <option>Formation</option>
          <option>Jour férié</option>
          <option>Repos compensateur</option>
        </select>

        <label>Date début</label>
        <input type="date" />

        <label>Date fin</label>
        <input type="date" />

        <label>Nombre de jours</label>
        <input type="number" min="0.5" step="0.5" placeholder="Exemple : 1" />

        <label>Shift</label>
        <select>
          <option>Journée Entière</option>
          <option>Début shift</option>
          <option>Fin shift</option>
        </select>

        <label>Commentaires</label>
        <textarea placeholder="Veuillez saisir un commentaire valide"></textarea>

        <div class="form-actions">
          <button class="back-btn" type="button" onclick="goHome()">Retour</button>
          <button class="save-btn" type="button">Enregistrer</button>
        </div>
      </div>
    </div>
  `;
}


/**
 * Génère une page simple avec un titre, une description et une liste.
 */
function renderSimplePage(title, subtitle, items = [], pathText = "") {
  const listItems = items.map(item => `<li>${item}</li>`).join("");

  document.getElementById("mainContent").innerHTML = `
    <div class="header">
      <input type="text" placeholder="Chercher..." />
    </div>

    <div class="absence-page">
      <h2>${title}</h2>
      <p style="margin-bottom: 18px; color: #4b5563; line-height: 1.6;">${subtitle}</p>

      ${pathText ? `<p style="margin-bottom: 18px;"><strong>Chemin :</strong> ${pathText}</p>` : ""}

      <div class="form-box">
        <ul style="padding-left: 20px; line-height: 1.9;">
          ${listItems}
        </ul>

        <div class="form-actions">
          <button class="back-btn" type="button" onclick="goHome()">Retour</button>
        </div>
      </div>
    </div>
  `;
}

/**
 * Affiche la page du planning collaborateur.
 */
function openPlanningPage() {
  renderSimplePage(
    "Mon Planning",
    "Cette page permet de consulter votre planning personnel, les vues semaine, équipe et client.",
    [
      "Vue Calendrier : horaires, jours OFF, repos hebdomadaire, télétravail et absences.",
      "Vue Semaines : planning hebdomadaire jour par jour.",
      "Vue Équipe : horaires des membres de la même équipe.",
      "Vue Client : planning organisé côté client."
    ],
    "Hub Collaboration (menu top) > Mon Planning"
  );
}

/**
 * Affiche la page de suivi des absences.
 */
function openMesAbsencesPage() {
  renderSimplePage(
    "Mes absences",
    "Cette page permet de consulter, suivre et gérer vos demandes d'absence.",
    [
      "Demandes en cours : demandes encore en traitement.",
      "Historique de mes demandes : anciennes demandes et statuts.",
      "Aperçu des soldes : droits, pris et solde restant.",
      "Aperçu des totaux : absences regroupées par mois, type et état.",
      "Suppression possible uniquement pour les demandes au statut Saisie."
    ],
    "Hub Collaboration (menu top) > Mes absences"
  );
}

/**
 * Affiche la page des documents collaborateur.
 */
function openDocumentsPage() {
  renderSimplePage(
    "Mes documents",
    "Cette page permet de demander un document ou une attestation, suivre les demandes et accéder aux fiches de paie.",
    [
      "Passer une nouvelle demande : choisir le type, la date et saisir un commentaire.",
      "Historique des demandes : consulter l'état et télécharger le document si disponible.",
      "Mes fiches de paie : télécharger les fiches disponibles.",
      "Le commentaire est obligatoire et doit contenir au minimum 15 caractères."
    ],
    "Hub Collaboration (menu top) > Mes documents"
  );
}

/**
 * Affiche la page des publications internes.
 */
function openPublicationsPage() {
  renderSimplePage(
    "Publications",
    "Cette page centralise les communications, règlements, opportunités, conventions et formations.",
    [
      "Réglementaires : règles et procédures officielles.",
      "Come & Coms : événements et annonces internes.",
      "Nos règles de vie : discipline et bonnes pratiques.",
      "Opportunités Internes : postes disponibles.",
      "Nos conventions : avantages et partenariats.",
      "Développement et formations : formations disponibles."
    ],
    "Hub Collaboration (menu top) > Publications"
  );
}

/**
 * Affiche la page annuaire des utilisateurs.
 */
function openAnnuairePage() {
  renderSimplePage(
    "Annuaire collaborateurs",
    "Cette page permet de rechercher des collaborateurs et consulter leurs informations professionnelles visibles.",
    [
      "Recherche par nom ou information associée.",
      "Carte collaborateur : photo, nom, anniversaire, fonction, département, téléphone et email.",
      "Icône téléphone : numéro professionnel si disponible.",
      "Icône email : adresse professionnelle si disponible."
    ],
    "Bas gauche > Icône Utilisateurs"
  );
}

/**
 * Affiche la page du profil utilisateur.
 */
function openProfilePage() {
  renderSimplePage(
    "Profil et éléments de paie",
    "Cette page regroupe les informations personnelles, le compte utilisateur et certains éléments de paie.",
    [
      "Informations sur le profil : prénom, nom, trigramme, matricule, login, expiration du compte, département et jours OFF.",
      "Changer le mot de passe : accès à la modification du mot de passe.",
      "Informations sur les éléments de paie : soldes enregistrés et dernières fiches de paie.",
      "Les jours OFF affichés sont consultatifs et en lecture seule."
    ],
    "Bas gauche > Icône Paramètre"
  );
}

/**
 * Affiche la page du mode opératoire.
 */
function openModeOperatoirePage() {
  renderSimplePage(
    "Mode opératoire",
    "Cette option ouvre le guide PDF officiel de la plateforme SCMTools.",
    [
      "Connexion et authentification.",
      "Mot de passe oublié.",
      "Planning, notifications, absences et fiches de paie.",
      "Navigation, zoom, téléchargement et impression selon le lecteur PDF."
    ],
    "Icône photo profil (top right) > Mode opératoire"
  );
}

/**
 * Redirige l’utilisateur vers la page correspondant à une action SCMTools.
 */
function triggerScmAction(action) {
  const actionHandlers = {
    "Collaborateur/Home": goHome,
    "Collaborateur/MonPlanning": openPlanningPage,
    "Collaborateur/Me_AbsenceRequest": openAbsenceRequestPage,
    "Collaborateur/MesAbsences": openMesAbsencesPage,
    "Collaborateur/MesDocuments": openDocumentsPage,
    "Collaborateur/Publications": openPublicationsPage,
    "Collaborateur/Annuaire": openAnnuairePage,
    "Collaborateur/Profil": openProfilePage,
    "Collaborateur/MenuProfil": openProfilePage,
    "Collaborateur/ModeOperatoire": openModeOperatoirePage,
    "Collaborateur/Logout": () => alert("Déconnexion simulée dans cette maquette.")
  };

  if (actionHandlers[action]) {
    actionHandlers[action]();
    return;
  }

  const element = document.querySelector(`[scm-action="${action}"]`);

  if (element) {
    element.click();
  } else {
    console.warn("Action non trouvée :", action);
    alert("Action non trouvée : " + action);
  }
}

/**
 * Place automatiquement la conversation sur le dernier message.
 */
function scrollToBottom() {
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

/**
 * Active ou désactive l’état de chargement pendant l’envoi.
 */
function setLoadingState(isLoading) {
  input.disabled = isLoading;
  sendBtn.disabled = isLoading;
  if (micBtn) micBtn.disabled = isLoading;
  sendBtn.classList.toggle("disabled", isLoading);
}

/**
 * Protège le texte avant son insertion dans le HTML.
 */
function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

/**
 * Retourne le libellé du bouton d’action principal.
 */
function getActionLabel() {
  return "Cliquer ici";
}

/**
 * Ajoute les boutons de retour utilisateur sur une réponse.
 */
function addFeedback(wrapper) {
  const row = document.createElement("div");
  row.className = "feedback-row";

  const up = document.createElement("button");
  up.type = "button";
  up.innerHTML = `<i class="fas fa-thumbs-up"></i> Utile`;

  const down = document.createElement("button");
  down.type = "button";
  down.innerHTML = `<i class="fas fa-thumbs-down"></i> Pas utile`;

  up.addEventListener("click", () => {
    up.classList.add("selected");
    down.classList.remove("selected");
  });

  down.addEventListener("click", () => {
    down.classList.add("selected");
    up.classList.remove("selected");
  });

  row.appendChild(up);
  row.appendChild(down);
  wrapper.appendChild(row);
}

/**
 * Formate la réponse du chatbot pour un affichage plus lisible.
 */
function formatBotAnswer(rawText) {
  const text = String(rawText || "").trim();
  if (!text) return "Réponse vide.";

  const lines = text.split("\n").map(line => line.trim()).filter(Boolean);
  const steps = [];
  const normalLines = [];

  for (const line of lines) {
    const cleanLine = line.replace(/\*\*/g, "").trim();
    const stepMatch = cleanLine.match(/^(\d+)[\.)]\s*(.+)$/);

    if (stepMatch) {
      steps.push(stepMatch[2].trim());
    } else {
      normalLines.push(cleanLine);
    }
  }

  const normalText = normalLines.join("\n").trim();
  const hasRealSteps = steps.length >= 2;
  let resultHtml = "";

  if (normalText) {
    resultHtml += `
      <div class="bot-answer-block compact-answer">
        <div class="bot-answer-text">${escapeHtml(normalText).replaceAll("\n", "<br>")}</div>
      </div>
    `;
  }

  if (hasRealSteps) {
    resultHtml += `
      <div class="bot-answer-block compact-steps">
        <div class="bot-block-title">
          <i class="fas fa-list-check"></i>
          <span>Étapes</span>
        </div>
        <ol class="bot-steps-list">
          ${steps.map(step => `<li>${escapeHtml(step)}</li>`).join("")}
        </ol>
      </div>
    `;
  } else if (steps.length === 1) {
    resultHtml += `
      <div class="bot-answer-block compact-answer">
        <div class="bot-answer-text">${escapeHtml(steps[0])}</div>
      </div>
    `;
  }

  return resultHtml || escapeHtml(text);
}

/**
 * Vérifie si l’API locale est disponible.
 */
async function checkApiStatus() {
  try {
    const response = await fetch(HEALTH_URL);
    const data = await response.json();

    if (data.engine_loaded) {
      apiStatusDot.className = "api-dot online";
      apiStatusText.textContent = "Bot actif";
    } else {
      apiStatusDot.className = "api-dot offline";
      apiStatusText.textContent = "Bot en préparation";
    }
  } catch (e) {
    apiStatusDot.className = "api-dot offline";
    apiStatusText.textContent = "Bot indisponible";
  }
}

/**
 * Applique le thème sombre ou clair selon le choix utilisateur.
 */
function applyDarkMode(value) {
  document.body.classList.toggle("chat-dark-mode", value);
  localStorage.setItem("scmtools_dark_mode", value ? "1" : "0");

  if (darkModeBtn) {
    darkModeBtn.innerHTML = value
      ? `<i class="fas fa-sun"></i>`
      : `<i class="fas fa-moon"></i>`;
    darkModeBtn.title = value ? "Mode clair" : "Mode sombre";
  }
}

/**
 * Inverse le mode d’affichage sombre/clair.
 */
function toggleDarkMode() {
  applyDarkMode(!document.body.classList.contains("chat-dark-mode"));
}

/**
 * Ajoute le message utilisateur dans la conversation.
 */
function addUserMessage(text) {
  const msg = document.createElement("div");
  msg.className = "user-message-wrapper";
  msg.innerHTML = `<div class="user-message"></div>`;
  msg.querySelector(".user-message").textContent = text;
  messagesContainer.appendChild(msg);
  scrollToBottom();
}

/**
 * Ajoute une réponse du chatbot dans la conversation.
 */
function addBotMessage(text = "", action = null, options = {}) {
  const msg = document.createElement("div");
  msg.className = "bot-message";

  msg.innerHTML = `
    <div class="message-avatar">
      <i class="fas fa-robot"></i>
    </div>

    <div class="message-content-wrapper">
      <div class="message-content"></div>

      <div class="message-footer">
        <button class="speak-btn" type="button" title="Lire le message">
          <i class="fas fa-volume-high"></i>
        </button>

        ${
          action
            ? `<button class="action-open-btn" type="button" data-action="${action}">
                 <i class="fas fa-up-right-from-square"></i> ${getActionLabel(action)}
               </button>`
            : ""
        }
      </div>
    </div>
  `;

  const contentEl = msg.querySelector(".message-content");
  if (options.raw) {
    contentEl.textContent = text;
  } else {
    contentEl.innerHTML = formatBotAnswer(text);
  }

  if (action) {
    const actionBtn = msg.querySelector(".action-open-btn");
    actionBtn.addEventListener("click", () => triggerScmAction(action));
  }

  if (!options.noFeedback) {
    addFeedback(msg.querySelector(".message-content-wrapper"));
  }

  messagesContainer.appendChild(msg);
  scrollToBottom();
  return msg;
}

/**
 * Affiche un message temporaire pendant la génération de la réponse.
 */
function addTypingMessage() {
  const msg = document.createElement("div");
  msg.className = "bot-message typing-message";
  msg.innerHTML = `
    <div class="message-avatar">
      <i class="fas fa-robot"></i>
    </div>

    <div class="message-content-wrapper">
      <div class="typing-bubble">
        <span></span><span></span><span></span>
      </div>
    </div>
  `;

  messagesContainer.appendChild(msg);
  scrollToBottom();
  return msg;
}

/**
 * Sélectionne la meilleure voix française disponible dans le navigateur.
 */
function loadBestVoice() {
  if (!("speechSynthesis" in window)) return;
  const voices = speechSynthesis.getVoices();
  selectedVoice =
    voices.find(v => v.lang.toLowerCase().startsWith("fr-fr")) ||
    voices.find(v => v.lang.toLowerCase().startsWith("fr")) ||
    voices[0] ||
    null;
}

/**
 * Réinitialise l’état visuel du bouton de lecture vocale.
 */
function resetSpeakButton(btn) {
  if (!btn) return;
  btn.innerHTML = `<i class="fas fa-volume-high"></i>`;
  btn.classList.remove("speaking");
}

/**
 * Lit un texte à voix haute avec la synthèse vocale du navigateur.
 */
function speakText(text, btn) {
  if (!("speechSynthesis" in window)) return;
  if (!text || text.trim() === "" || text.trim() === "...") return;

  const synth = speechSynthesis;

  if (currentButton === btn && isPaused) {
    synth.resume();
    isPaused = false;
    btn.innerHTML = `<i class="fas fa-volume-xmark"></i>`;
    btn.classList.add("speaking");
    return;
  }

  if (currentButton === btn && synth.speaking && !synth.paused) {
    synth.pause();
    isPaused = true;
    btn.innerHTML = `<i class="fas fa-volume-high"></i>`;
    btn.classList.remove("speaking");
    return;
  }

  synth.cancel();
  resetSpeakButton(currentButton);

  currentButton = btn;
  isPaused = false;

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "fr-FR";
  utterance.rate = 1;
  utterance.pitch = 1;
  utterance.volume = 1;

  if (selectedVoice) utterance.voice = selectedVoice;

  utterance.onstart = () => {
    btn.innerHTML = `<i class="fas fa-volume-xmark"></i>`;
    btn.classList.add("speaking");
  };

  utterance.onend = () => {
    resetSpeakButton(btn);
    currentButton = null;
    isPaused = false;
  };

  utterance.onerror = () => {
    resetSpeakButton(btn);
    currentButton = null;
    isPaused = false;
  };

  synth.speak(utterance);
}

/**
 * Envoie la question à l’API et retourne la réponse reçue.
 */
async function askApi(question) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 60000);

  try {
    const response = await fetch(API_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json"
      },
      body: JSON.stringify({
        question,
        profile: CHAT_PROFILE,
        session_id: sessionId
      }),
      signal: controller.signal
    });

    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Erreur serveur");

    return {
      answer: data.answer || "Réponse vide.",
      action: data.action || null,
      path: data.path || null
    };
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * Gère l’envoi d’un message depuis le champ ou les actions rapides.
 */
async function sendMessage(customQuestion = null) {
  if (isSending) return;

  const question = (customQuestion ?? input.value).trim();
  if (!question) return;

  isSending = true;
  addUserMessage(question);
  input.value = "";
  setLoadingState(true);

  const typingMsg = addTypingMessage();

  try {
    const data = await askApi(question);
    typingMsg.remove();

    const botMsg = addBotMessage(data.answer, data.action);
    const btn = botMsg.querySelector(".speak-btn");
    btn.addEventListener("click", () => speakText(data.answer, btn));
  } catch (error) {
    typingMsg.remove();
    const errorText = error.name === "AbortError"
      ? "La réponse a pris trop de temps."
      : "Impossible de contacter l'API.";

    const botMsg = addBotMessage(errorText, null);
    const btn = botMsg.querySelector(".speak-btn");
    btn.addEventListener("click", () => speakText(errorText, btn));
  } finally {
    isSending = false;
    setLoadingState(false);
    input.focus();
    scrollToBottom();
  }
}

/**
 * Vide la conversation côté interface et côté API.
 */
async function clearChat() {
  if ("speechSynthesis" in window) speechSynthesis.cancel();

  currentButton = null;
  isPaused = false;

  const oldSessionId = sessionId;
  sessionId = crypto.randomUUID();
  localStorage.setItem("scmtools_session_id", sessionId);

  messagesContainer.innerHTML = "";
  input.value = "";
  isSending = false;
  setLoadingState(false);

  try {
    await fetch(CLEAR_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: oldSessionId })
    });
  } catch (e) {
    console.log("Clear backend indisponible");
  }

  const introText = "Bonjour. Comment puis-je vous aider sur SCMTools ?";
  const botMsg = addBotMessage(introText, null, { noFeedback: true });
  const btn = botMsg.querySelector(".speak-btn");
  btn.addEventListener("click", () => speakText(introText, btn));

  input.focus();
}

/**
 * Configure la reconnaissance vocale si le navigateur la supporte.
 */
function setupMicrophone() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRecognition || !micBtn) {
    if (micBtn) {
      micBtn.disabled = true;
      micBtn.title = "Micro non supporté par ce navigateur";
    }
    return;
  }

  speechRecognition = new SpeechRecognition();
  speechRecognition.lang = "fr-FR";
  speechRecognition.continuous = false;
  speechRecognition.interimResults = true;

  let finalText = "";

  micBtn.addEventListener("click", () => {
    if (isSending) return;
    finalText = "";
    micBtn.classList.add("mic-active");
    speechRecognition.start();
  });

  speechRecognition.onresult = (event) => {
    let interim = "";

    for (let i = event.resultIndex; i < event.results.length; i++) {
      const transcript = event.results[i][0].transcript;
      if (event.results[i].isFinal) finalText += transcript;
      else interim += transcript;
    }

    input.value = (finalText + interim).trim();
  };

  speechRecognition.onerror = () => {
    micBtn.classList.remove("mic-active");
  };

  speechRecognition.onend = () => {
    micBtn.classList.remove("mic-active");
  };
}

sendBtn.addEventListener("click", () => sendMessage());

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendMessage();
});

quickActions.querySelectorAll("button").forEach(btn => {
  btn.addEventListener("click", () => sendMessage(btn.dataset.question || btn.textContent));
});

clearChatBtn.addEventListener("click", clearChat);
if (newChatBtn) newChatBtn.addEventListener("click", clearChat);
if (darkModeBtn) darkModeBtn.addEventListener("click", toggleDarkMode);

document.querySelectorAll(".speak-btn").forEach(btn => {
  const wrapper = btn.closest(".message-content-wrapper");
  const content = wrapper.querySelector(".message-content");
  btn.addEventListener("click", () => speakText(content.textContent, btn));
});

applyDarkMode(localStorage.getItem("scmtools_dark_mode") === "1");
setupMicrophone();
chatbotToggle.addEventListener("click", openChatbot);
chatbotClose.addEventListener("click", closeChatbot);

if ("speechSynthesis" in window) {
  speechSynthesis.onvoiceschanged = loadBestVoice;
  loadBestVoice();
}
