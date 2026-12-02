/**
 * Widget flotante del asistente de IA (jek_ia), persistente en todas las páginas.
 * Consume los endpoints JSON de /chat/ con sesión nativa de Django y CSRF.
 * Cargado con atributo 'defer' — se ejecuta directamente tras el parseo del DOM.
 */

const OPEN_STATE_STORAGE_KEY = "jek_ia_widget_open";

const widgetEl = document.getElementById("jek-ia-chat-widget");
const panelEl = document.getElementById("jek-ia-chat-panel");
const toggleBtn = document.getElementById("jek-ia-toggle-btn");
const closeBtn = document.getElementById("jek-ia-close-btn");
const resetBtn = document.getElementById("jek-ia-reset-btn");
const messagesEl = document.getElementById("jek-ia-messages");
const welcomeEl = document.getElementById("jek-ia-welcome");
const errorEl = document.getElementById("jek-ia-chat-error");
const formEl = document.getElementById("jek-ia-chat-form");
const inputEl = document.getElementById("jek-ia-chat-input");
const sendBtn = document.getElementById("jek-ia-send-btn");
const quickPromptBtns = Array.from(document.querySelectorAll("[data-quick-prompt]"));

const USER_BUBBLE_CLASS =
  "ml-auto max-w-[85%] px-3 py-2 rounded-xl rounded-br-sm bg-[#22A6BF] text-white whitespace-pre-wrap break-words";
const MODEL_BUBBLE_CLASS =
  "mr-auto max-w-[92%] px-3 py-2 rounded-xl rounded-bl-sm border border-slate-200 dark:border-[#1E2D3D] bg-slate-50 dark:bg-[#0B1118] text-slate-700 dark:text-slate-300 break-words";

let historyLoaded = false;
let isSending = false;
let loadingEl = null;

/**
 * Escapa caracteres HTML especiales para prevenir inyección XSS.
 * @param {string} rawText
 * @returns {string}
 */
function escapeHtml(rawText) {
  return String(rawText)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/**
 * Convierte la respuesta del modelo en HTML seguro (negritas, viñetas y saltos).
 * @param {string} text
 * @returns {string}
 */
function formatModelText(text) {
  const lines = escapeHtml(text).split(/\r?\n/);
  const parts = [];
  let inList = false;

  const closeList = () => {
    if (inList) {
      parts.push("</ul>");
      inList = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    const bolded = line.replace(
      /\*\*([^*]+)\*\*/g,
      '<strong class="font-semibold text-slate-900 dark:text-[#F1F5F9]">$1</strong>'
    );

    if (!line) {
      closeList();
      continue;
    }

    if (/^[-*]\s+/.test(line)) {
      if (!inList) {
        parts.push('<ul class="list-disc pl-5 space-y-1">');
        inList = true;
      }
      parts.push(`<li>${bolded.replace(/^[-*]\s+/, "")}</li>`);
      continue;
    }

    closeList();
    parts.push(`<p>${bolded}</p>`);
  }

  closeList();
  return parts.join("");
}

/**
 * Obtiene el token CSRF desde el formulario o, en su defecto, desde la cookie.
 * @returns {string}
 */
function getCsrfToken() {
  const tokenInput = formEl?.querySelector('input[name="csrfmiddlewaretoken"]');
  if (tokenInput?.value) {
    return tokenInput.value;
  }
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

/**
 * Muestra u oculta el mensaje de error del widget.
 * @param {string} message - Texto de error; vacío para ocultarlo.
 */
function setError(message) {
  if (!errorEl) {
    return;
  }
  errorEl.textContent = message || "";
  errorEl.classList.toggle("hidden", !message);
}

/**
 * Desplaza el registro de mensajes hasta el último elemento.
 */
function scrollMessagesToBottom() {
  if (messagesEl) {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }
}

/**
 * Agrega una burbuja de mensaje al registro de conversación.
 * @param {"user"|"model"} role
 * @param {string} text
 */
function appendMessage(role, text) {
  if (!messagesEl) {
    return;
  }
  welcomeEl?.classList.add("hidden");

  const bubble = document.createElement("div");
  if (role === "user") {
    bubble.className = USER_BUBBLE_CLASS;
    bubble.textContent = text;
  } else {
    bubble.className = `${MODEL_BUBBLE_CLASS} space-y-2`;
    bubble.innerHTML = formatModelText(text);
  }
  messagesEl.appendChild(bubble);
  scrollMessagesToBottom();
}

/**
 * Muestra u oculta el indicador de que el asistente está escribiendo.
 * @param {boolean} visible
 */
function setLoadingIndicator(visible) {
  if (!messagesEl) {
    return;
  }
  if (!visible) {
    loadingEl?.remove();
    loadingEl = null;
    return;
  }
  loadingEl = document.createElement("div");
  loadingEl.className = `${MODEL_BUBBLE_CLASS} font-mono text-[11px] text-slate-500 dark:text-[#94A3B8]`;
  loadingEl.textContent = "Escribiendo...";
  messagesEl.appendChild(loadingEl);
  scrollMessagesToBottom();
}

/**
 * Restablece el registro visual dejando solo el mensaje de bienvenida.
 */
function resetMessagesView() {
  if (!messagesEl) {
    return;
  }
  for (const child of Array.from(messagesEl.children)) {
    if (child !== welcomeEl) {
      child.remove();
    }
  }
  welcomeEl?.classList.remove("hidden");
}

/**
 * Carga el historial de la sesión una única vez al abrir el widget.
 */
async function loadHistory() {
  if (historyLoaded || !widgetEl) {
    return;
  }
  historyLoaded = true;
  try {
    const response = await fetch(widgetEl.dataset.historyUrl, {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    });
    if (!response.ok) {
      return;
    }
    const data = await response.json();
    for (const turn of data.history || []) {
      appendMessage(turn.role === "user" ? "user" : "model", turn.text);
    }
  } catch (error) {
    console.error("No se pudo cargar el historial del asistente:", error);
  }
}

/**
 * Abre o cierra el panel del asistente y persiste el estado entre páginas.
 * @param {boolean} open
 */
function setPanelOpen(open) {
  if (!panelEl) {
    return;
  }
  panelEl.classList.toggle("hidden", !open);
  panelEl.classList.toggle("flex", open);
  toggleBtn?.setAttribute("aria-expanded", String(open));
  sessionStorage.setItem(OPEN_STATE_STORAGE_KEY, String(open));

  if (open) {
    loadHistory();
    inputEl?.focus();
    scrollMessagesToBottom();
  }
}

/**
 * Habilita o deshabilita los controles de envío mientras se espera respuesta.
 * @param {boolean} sending
 */
function setSendingState(sending) {
  isSending = sending;
  if (inputEl) {
    inputEl.disabled = sending;
  }
  if (sendBtn) {
    sendBtn.disabled = sending;
  }
}

/**
 * Envía un mensaje al asistente y renderiza la respuesta.
 * @param {string} rawMessage
 */
async function sendMessage(rawMessage) {
  const message = rawMessage.trim();
  if (!message || isSending || !widgetEl) {
    return;
  }

  setError("");
  appendMessage("user", message);
  if (inputEl) {
    inputEl.value = "";
  }
  setSendingState(true);
  setLoadingIndicator(true);

  try {
    const response = await fetch(widgetEl.dataset.messageUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        "X-CSRFToken": getCsrfToken(),
      },
      body: JSON.stringify({ message }),
    });

    const data = await response.json().catch(() => ({}));
    setLoadingIndicator(false);

    if (!response.ok) {
      setError(data.error || "No se pudo obtener respuesta. Inténtalo nuevamente.");
      return;
    }
    appendMessage("model", data.reply || "");
  } catch (error) {
    console.error("Error al contactar al asistente:", error);
    setLoadingIndicator(false);
    setError("Sin conexión con el asistente. Inténtalo nuevamente.");
  } finally {
    setSendingState(false);
    inputEl?.focus();
  }
}

/**
 * Reinicia la conversación en el servidor y en la vista.
 */
async function resetConversation() {
  if (!widgetEl) {
    return;
  }
  setError("");
  try {
    const response = await fetch(widgetEl.dataset.resetUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { Accept: "application/json", "X-CSRFToken": getCsrfToken() },
    });
    if (response.ok) {
      resetMessagesView();
    }
  } catch (error) {
    console.error("No se pudo reiniciar la conversación:", error);
    setError("No se pudo reiniciar la conversación.");
  }
}

toggleBtn?.addEventListener("click", () => {
  setPanelOpen(panelEl?.classList.contains("hidden"));
});
closeBtn?.addEventListener("click", () => setPanelOpen(false));
resetBtn?.addEventListener("click", resetConversation);

formEl?.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(inputEl?.value || "");
});

for (const chip of quickPromptBtns) {
  chip.addEventListener("click", () => {
    sendMessage(chip.dataset.quickPrompt || "");
  });
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && panelEl && !panelEl.classList.contains("hidden")) {
    setPanelOpen(false);
  }
});

if (sessionStorage.getItem(OPEN_STATE_STORAGE_KEY) === "true") {
  setPanelOpen(true);
}
