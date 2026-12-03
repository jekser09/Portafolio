# Feature: Fase Final — Correcciones, Pulido UX/UI y Preparación de Despliegue — OPEN

- **Locator:** `odd/tasks/final-polish-and-deploy.md`
- **Engram Topic Key:** `milestones/status-and-next-steps`
- **Branch:** `development`
- **TDD Mode:** `off` (source: `AGENTS.md` strict test pre-approval protocol — cualquier prueba nueva o modificada se propone en lista numerada de 4 puntos antes de escribirse)

## Objective & Scope

Consolidar todas las correcciones finales detectadas en las pruebas manuales de extremo a extremo (`/CV/`, `/prodep/`, widget `jek_ia`, Django Admin), resolver detalles técnicos pendientes y dejar el repositorio listo para despliegue en producción en VPS (Docker Compose + Granian + Traefik + PostgreSQL + WhiteNoise Brotli).

## Checklist

- [x] **Ruta raíz `/` (`portafolio/urls.py`):** Configurada redirección temporal (`302`) hacia `proyectos:catalog` (`/prodep/`) mediante `RedirectView` (`name="home"`).
- [x] **Limpieza técnica y linting global (`uv run ruff check --no-cache .`):** Eliminados imports boilerplate sin usar en `jek_ia/admin.py` y `jek_ia/models.py`, excluidas las migraciones auto-generadas en `pyproject.toml` y formateado todo el código Python con Ruff.
- [ ] **Correcciones UX/UI y funcionales (auditoría manual):** Registrar y resolver cada ajuste que surja al probar `/CV/`, `/prodep/`, PDF (`pdfmake`), Django Admin y el widget `jek_ia`.
- [ ] **Contenido de exhibición en Admin:** Cargar este mismo Portafolio como proyecto destacado en `/prodep/` (`is_featured=True`, `is_embeddable=False`, documentación Markdown de ADRs) para que también alimente al asistente IA.
- [ ] **Preparación de producción y despliegue VPS:** `Dockerfile`, `docker-compose.yml`, configuración Granian + Traefik (SSL), PostgreSQL, `collectstatic` (WhiteNoise Brotli/Gzip), estrategia de `/media/` en `DEPLOY=True` y actualización final de `README.md`.
