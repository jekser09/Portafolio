"""
Configuración del Django Admin para la aplicación de Proyectos.

Permite administrar categorías funcionales (RAG, POS, ETL, etc.) y proyectos
técnicos con selector horizontal de stack tecnológico, búsqueda y control de
visibilidad/prioridad.
"""

from typing import Any, ClassVar

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from .models import Project, ProjectCategory, ProjectType
from .services import check_url_iframe_embeddable


@admin.register(ProjectCategory)
class ProjectCategoryAdmin(admin.ModelAdmin):
    """Administración de categorías funcionales de proyectos."""

    list_display = ("name", "slug", "order", "total_projects", "updated_at")
    list_editable = ("order",)
    search_fields = ("name", "description")
    prepopulated_fields: ClassVar[dict[str, tuple[str, ...]]] = {"slug": ("name",)}

    @admin.display(description="Total de Proyectos")
    def total_projects(self, obj: ProjectCategory) -> int:
        """Retorna la cantidad de proyectos asociados a la categoría."""
        return obj.projects.count()


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    """Administración de proyectos técnicos y casos de estudio."""

    list_display = (
        "title",
        "project_type",
        "category",
        "is_featured",
        "is_visible",
        "has_live_preview",
        "has_docs",
        "has_repo",
        "order",
        "updated_at",
    )
    list_filter = ("project_type", "category", "is_featured", "is_visible", "skills")
    list_editable = ("is_featured", "is_visible", "order")
    search_fields = (
        "title",
        "short_description",
        "detailed_description",
        "skills__name",
        "category__name",
    )
    prepopulated_fields: ClassVar[dict[str, tuple[str, ...]]] = {"slug": ("title",)}
    filter_horizontal = ("skills",)
    actions = ("recheck_iframe_embeddability",)
    fieldsets = (
        (
            "Identidad y Clasificación Funcional",
            {
                "fields": ("title", "slug", "project_type", "category"),
            },
        ),
        (
            "Descripción, Documentación (Markdown / PDF) y Stack",
            {
                "fields": (
                    "short_description",
                    "detailed_description",
                    "documentation_pdf",
                    "skills",
                ),
            },
        ),
        (
            "Despliegue, Vista Previa y Repositorio",
            {
                "fields": ("live_url", "is_embeddable", "preview_image", "repo_url"),
            },
        ),
        (
            "Visibilidad y Prioridad",
            {
                "fields": ("is_featured", "is_visible", "order"),
            },
        ),
    )

    def save_model(
        self,
        request: HttpRequest,
        obj: Project,
        form: Any,
        change: bool,
    ) -> None:
        """Verifica automáticamente si la URL web permite iframe cuando no se fuerza manualmente."""
        changed_fields = set(getattr(form, "changed_data", ()))
        should_probe = (
            obj.project_type == ProjectType.WEB
            and bool(obj.live_url and obj.live_url.strip())
            and (
                not change
                or "live_url" in changed_fields
                or "project_type" in changed_fields
            )
            and "is_embeddable" not in changed_fields
        )
        if should_probe:
            viewer_origin = f"{request.scheme}://{request.get_host()}"
            obj.is_embeddable = check_url_iframe_embeddable(
                obj.live_url,
                viewer_origin=viewer_origin,
            )
            if obj.is_embeddable:
                self.message_user(
                    request,
                    f"Vista previa en iframe verificada y habilitada para «{obj.title}».",
                    level=messages.INFO,
                )
            else:
                self.message_user(
                    request,
                    (
                        f"La URL de «{obj.title}» bloquea embebido en iframe "
                        "(X-Frame-Options/CSP) o no respondió; se mostrará la portada "
                        "editorial salvo que subas una imagen previa."
                    ),
                    level=messages.WARNING,
                )
        super().save_model(request, obj, form, change)

    @admin.action(description="Re-verificar soporte de iframe (X-Frame-Options / CSP)")
    def recheck_iframe_embeddability(
        self,
        request: HttpRequest,
        queryset: QuerySet[Project],
    ) -> None:
        """Re-evalúa las cabeceras HTTP de los proyectos WEB seleccionados."""
        viewer_origin = f"{request.scheme}://{request.get_host()}"
        checked_count = 0
        embeddable_count = 0

        for project in queryset:
            if project.project_type != ProjectType.WEB or not project.live_url.strip():
                continue
            project.is_embeddable = check_url_iframe_embeddable(
                project.live_url,
                viewer_origin=viewer_origin,
            )
            project.save(update_fields=["is_embeddable", "updated_at"])
            checked_count += 1
            if project.is_embeddable:
                embeddable_count += 1

        blocked_count = checked_count - embeddable_count
        self.message_user(
            request,
            (
                f"Verificados {checked_count} proyectos WEB: "
                f"{embeddable_count} permiten iframe, {blocked_count} bloqueados o inaccesibles."
            ),
            level=messages.INFO,
        )

    @admin.display(boolean=True, description="Preview Iframe")
    def has_live_preview(self, obj: Project) -> bool:
        """Indica en el listado si el proyecto web tiene URL desplegada para iframe."""
        return obj.can_embed_preview

    @admin.display(boolean=True, description="Doc Técnica")
    def has_docs(self, obj: Project) -> bool:
        """Indica en el listado si el proyecto posee documentación Markdown o PDF."""
        return obj.has_technical_docs

    @admin.display(boolean=True, description="Repo Público")
    def has_repo(self, obj: Project) -> bool:
        """Indica en el listado si el proyecto cuenta con repositorio público."""
        return obj.has_public_repo
