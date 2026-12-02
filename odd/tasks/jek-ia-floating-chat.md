# Feature: App `jek_ia` — Asistente IA Flotante Persistente (Gemini / Google AI Studio) — COMPLETED

- **Locator:** `odd/tasks/jek-ia-floating-chat.md`
- **Engram Topic Key:** `architecture/jek-ia-floating-chat-gemini`
- **Branch:** `development`
- **TDD Mode:** `off` (source: `AGENTS.md` strict test pre-approval protocol — cada lote de pruebas se presenta en formato numerado de 4 puntos y requiere aprobación explícita del usuario antes de editar `jek_ia/tests.py`)

## Objective & Scope

Construir el asistente conversacional `jek_ia` integrado con **Gemini (Google AI Studio)** como un **widget de chat flotante persistente en todas las páginas** del portafolio (no como una vista independiente), respetando la arquitectura en capas (`selectors.py`, `services.py`, `views.py` delgadas) y la estética Editorial Técnico (Swiss Grid / Modo Claro y Oscuro):

1. **Presencia Global Persistente (`templates/base.html`):**
   - Widget flotante accesible desde cualquier ruta (`/CV/`, `/prodep/`, etc.) mediante botón lanzador inferior derecho y panel desplegable/colapsable.
   - Reemplazar o adaptar el enlace `"Asistente IA"` de la barra superior en `templates/base.html` para abrir/enfocar el widget flotante en lugar de navegar a una página `/chat/` separada.
2. **Integración Gemini (Google AI Studio):**
   - Configuración mediante `GEMINI_API_KEY` y `GEMINI_MODEL` (por defecto `gemini-2.5-flash`) en `.env` / `.env.template` y `portafolio/settings.py` (cero secretos en código).
   - Cliente desacoplado en `jek_ia/services.py` con timeout configurable y manejo seguro de errores / cuota sin exponer detalles internos ni la API key al cliente.
3. **Grounding Dinámico desde ORM y Frontera de Privacidad:**
   - Reutilización de selectores optimizados de `curriculum` y `proyectos` (cero consultas N+1) para construir el contexto vivo del portafolio:
     - Presentación profesional (`Profile`: nombre, titular, bio, ubicación, canales públicos).
     - Tecnologías y conocimientos (`SkillCategory` + `Skill`, destacando `is_highlighted`).
     - Experiencia laboral (`Experience` con `is_visible=True` + `ExperienceHighlight`).
     - Formación académica (`Education`).
     - Proyectos públicos (`Project` con `is_visible=True`: título, categoría funcional, tipo, stack, resumen ejecutivo, documentación técnica y `live_url`; omitiendo `repo_url` privado).
   - **Privacidad estricta:** excluir proyectos ocultos (`is_visible=False`), experiencias ocultas (`is_visible=False`) y referencias privadas (`Reference` con `is_visible_on_web=False`).
4. **Sesiones Nativas de Django y Seguridad:**
   - Historial anónimo persistido en `request.session` (`HttpOnly`, `SameSite=Lax`, CSRF; sin JWT ni `localStorage` para estado sensible) con ventana acotada de turnos para controlar tokens y tamaño de sesión.
   - Validación de longitud máxima de mensaje y *rate limiting* por sesión.
5. **Frontend Modular (`defer`) y UI Editorial Técnico:**
   - Partial reutilizable `jek_ia/templates/jek_ia/partials/chat_widget.html` + controlador `jek_ia/static/jek_ia/js/chat_widget.js` (`defer`, cero JS inline, escape XSS-safe).
   - Chips de preguntas rápidas sugeridas (ej: *"¿Quién eres?"*, *"¿Qué tecnologías manejas?"*, *"Cuéntame sobre tus proyectos"*, *"¿Cuál es tu experiencia laboral?"*).

## Checklist

- [x] **Fase 0 — Preparación y Configuración (`.env.template`, `portafolio/settings.py`, `pyproject.toml`):**
  - Definir `GEMINI_API_KEY` y `GEMINI_MODEL` en `.env.template` y cargarlas en `portafolio/settings.py`.
  - Instalar el SDK oficial de Gemini (`uv add google-genai`) y verificar `uv run python manage.py check`.
- [x] **Fase 1 — Selectores y Construcción de Contexto (`jek_ia/selectors.py`, `jek_ia/services.py`):**
  - Implementar `get_portfolio_ai_context()` reutilizando selectores optimizados de `curriculum` y `proyectos` sin consultas N+1.
  - Implementar `build_system_instruction(context)` para presentar al titular, responder sobre tecnologías, experiencia laboral, conocimientos/formación y proyectos visibles, respetando la frontera de privacidad.
- [x] **Fase 1B — Pruebas de Selectores y Contexto (`jek_ia/tests.py`):**
  - Proponer lista numerada de 4 puntos al usuario, esperar aprobación e implementar pruebas de aislamiento de privacidad y ausencia de N+1.
- [x] **Fase 2 — Cliente Gemini, Historial en Sesión y Rate Limiting (`jek_ia/services.py`):**
  - Implementar gestión de historial en sesión (`get_session_chat_history`, `clear_session_chat_history`) con límite de turnos.
  - Implementar `send_chat_message()` con validación de entrada, *rate limiting* por sesión, llamada a Gemini con `system_instruction` e historial, y fallback elegante ante falta de `GEMINI_API_KEY` o fallo de API.
- [x] **Fase 2B — Pruebas Unitarias de Servicios (`jek_ia/tests.py`):**
  - Proponer lista numerada de 4 puntos al usuario, esperar aprobación e implementar pruebas con cliente Gemini mockeado (respuesta normal, persistencia/recorte de historial, rate limit excedido, error de API / API key ausente).
- [x] **Fase 3 — Endpoints HTTP Delgados (`jek_ia/views.py`, `jek_ia/urls.py`):**
  - Exponer endpoints JSON delgados sin ORM directo bajo `/chat/`: `GET /chat/history/`, `POST /chat/message/`, `POST /chat/reset/` con validación CSRF y códigos HTTP claros (`200`, `400`, `429`, `503`).
- [x] **Fase 3B — Pruebas de Integración HTTP (`jek_ia/tests.py`):**
  - Proponer lista numerada de 4 puntos al usuario, esperar aprobación e implementar pruebas de integración de los endpoints del widget.
- [x] **Fase 4 — Widget Flotante Global, JS (`defer`) y Tailwind CSS (`templates/base.html`, `jek_ia/templates/jek_ia/partials/chat_widget.html`, `jek_ia/static/jek_ia/js/chat_widget.js`, `static/css/output.css`):**
  - Integrar el partial del widget flotante en `templates/base.html` para que sea visible y persistente en todas las páginas, y ajustar el enlace de navegación `"Asistente IA"` para abrir el widget.
  - Implementar `chat_widget.js` con `defer` (sin `DOMContentLoaded`), estado abierto/cerrado, carga de historial de sesión, envío vía `fetch` con token `X-CSRFToken`, renderizado XSS-safe y chips de prompts rápidos.
  - Recompilar `static/css/output.css` con Tailwind `--minify`, validar `node --check`, `uv run ruff check --no-cache`, `uv run python manage.py check` y la suite completa `uv run python manage.py test`.

## Verification Evidence

- `node --check jek_ia/static/jek_ia/js/chat_widget.js` → Exit `0`.
- `uv run python manage.py check` → `System check identified no issues (0 silenced).`
- `uv run python manage.py test` → `Ran 48 tests` (`OK`).
- `uv run ruff check --no-cache jek_ia/selectors.py jek_ia/services.py jek_ia/views.py jek_ia/urls.py jek_ia/tests.py` → `All checks passed!`.
- Smoke test real contra Gemini (`send_chat_message`) → presentación del titular + stack real y rechazo cortés ante tema fuera de alcance.
