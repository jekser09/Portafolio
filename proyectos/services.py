"""
Capa de servicios (Lógica de Negocio y Transformaciones) para la app Proyectos.

Concentra la resolución de etiquetas CTA según el tipo de entregable,
el ensamblado del payload JSON seguro del catálogo de proyectos y el filtrado
interactivo por categoría funcional, tipo de proyecto o tecnología/texto.
"""

import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any

from .models import Project, ProjectType
from .selectors import (
    list_active_project_categories,
    list_used_project_skills,
    list_visible_projects,
)

PROJECT_CTA_LABELS: dict[str, str] = {
    ProjectType.WEB: "Abrir Aplicación",
    ProjectType.API: "Ver Endpoint / Demo",
    ProjectType.DESKTOP: "Ver Release / Descargar",
}

_PROBE_USER_AGENT = "Portafolio-IframeProbe/1.0"
_HEAD_FALLBACK_STATUS_CODES = frozenset({405, 501})


def _normalize_origin(url: str) -> str | None:
    """Normaliza una URL http/https a su origen canónico `scheme://host[:port]`."""
    cleaned = url.strip()
    if not cleaned:
        return None
    try:
        parsed = urllib.parse.urlsplit(cleaned)
        port = parsed.port
    except ValueError:
        return None

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        return None

    hostname = parsed.hostname.lower()
    host_display = f"[{hostname}]" if ":" in hostname else hostname
    default_port = 443 if scheme == "https" else 80
    if port is None or port == default_port:
        return f"{scheme}://{host_display}"
    return f"{scheme}://{host_display}:{port}"


def _is_safe_public_url(url: str) -> bool:
    """Verifica que la URL use http/https y no resuelva a direcciones privadas o locales."""
    cleaned = url.strip()
    if not cleaned:
        return False
    try:
        parsed = urllib.parse.urlsplit(cleaned)
        port = parsed.port
    except ValueError:
        return False

    scheme = parsed.scheme.lower()
    hostname = parsed.hostname
    if scheme not in {"http", "https"} or not hostname:
        return False

    target_port = port if port is not None else (443 if scheme == "https" else 80)
    try:
        addr_infos = socket.getaddrinfo(
            hostname,
            target_port,
            type=socket.SOCK_STREAM,
        )
    except OSError:
        return False

    if not addr_infos:
        return False

    for info in addr_infos:
        raw_ip = str(info[4][0]).split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError:
            return False
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False

    return True


def _extract_header_values(headers: Mapping[str, Any], header_name: str) -> list[str]:
    """Extrae todos los valores de una cabecera HTTP de forma insensible a mayúsculas."""
    get_all = getattr(headers, "get_all", None)
    if callable(get_all):
        values = get_all(header_name)
        return [str(value) for value in values] if values else []

    target_lower = header_name.lower()
    return [
        str(value)
        for key, value in headers.items()
        if str(key).lower() == target_lower
    ]


def _csp_source_allows_origin(
    source: str,
    target_origin: str | None,
    viewer_origin: str | None,
) -> bool:
    """Evalúa si una expresión fuente de CSP `frame-ancestors` autoriza al visor."""
    normalized = source.strip().lower()
    if not normalized or normalized == "'none'":
        return False
    if normalized == "*":
        return True
    if normalized == "'self'":
        return bool(
            viewer_origin and target_origin and viewer_origin == target_origin
        )

    if not viewer_origin:
        return False

    viewer_parsed = urllib.parse.urlsplit(viewer_origin)
    viewer_scheme = viewer_parsed.scheme.lower()
    if normalized in {"http:", "https:"}:
        return f"{viewer_scheme}:" == normalized

    viewer_host = (viewer_parsed.hostname or "").lower()
    viewer_port = viewer_parsed.port or (443 if viewer_scheme == "https" else 80)

    rest = normalized
    if "://" in rest:
        source_scheme, rest = rest.split("://", 1)
        if source_scheme != viewer_scheme:
            return False

    rest = rest.split("/", 1)[0]
    source_port: int | None = None
    wildcard_port = False
    if ":" in rest and not rest.startswith("["):
        source_host, port_part = rest.rsplit(":", 1)
        if port_part == "*":
            wildcard_port = True
        else:
            try:
                source_port = int(port_part)
            except ValueError:
                return False
    else:
        source_host = rest

    source_host = source_host.strip("[]")
    if source_host.startswith("*."):
        suffix = source_host[1:]
        host_matches = viewer_host.endswith(suffix) and len(viewer_host) > len(suffix)
    else:
        host_matches = viewer_host == source_host

    if not host_matches:
        return False
    if wildcard_port or source_port is None:
        return True
    return viewer_port == source_port


def evaluate_iframe_headers(
    headers: Mapping[str, Any],
    target_url: str,
    *,
    viewer_origin: str | None = None,
) -> bool:
    """
    Evalúa si las cabeceras HTTP permiten embeber `target_url` dentro de un iframe.

    Respeta la precedencia W3C CSP3: si existe al menos una directiva
    `frame-ancestors` en `Content-Security-Policy`, todas deben autorizar el origen
    del visor y se ignora `X-Frame-Options`. En ausencia de `frame-ancestors`,
    evalúa `X-Frame-Options` (`DENY`, `SAMEORIGIN`, `ALLOW-FROM`).

    Args:
        headers: Mapa de cabeceras HTTP de la respuesta.
        target_url: URL final inspeccionada (tras redirecciones, si las hubo).
        viewer_origin: Origen del sitio que alojará el iframe (opcional).

    Returns:
        True si el recurso permite ser embebido en iframe; False en caso contrario.
    """
    normalized_target = _normalize_origin(target_url)
    normalized_viewer = _normalize_origin(viewer_origin) if viewer_origin else None

    csp_headers = _extract_header_values(headers, "Content-Security-Policy")
    frame_ancestor_policies: list[list[str]] = []
    for header_val in csp_headers:
        for policy in header_val.split(","):
            for directive in policy.split(";"):
                tokens = directive.strip().split()
                if tokens and tokens[0].lower() == "frame-ancestors":
                    frame_ancestor_policies.append(tokens[1:])

    if frame_ancestor_policies:
        for sources in frame_ancestor_policies:
            if not sources:
                return False
            if not any(
                _csp_source_allows_origin(src, normalized_target, normalized_viewer)
                for src in sources
            ):
                return False
        return True

    xfo_headers = _extract_header_values(headers, "X-Frame-Options")
    for header_val in xfo_headers:
        for raw_directive in header_val.split(","):
            directive = raw_directive.strip().upper()
            if not directive:
                continue
            if directive == "DENY":
                return False
            if directive == "SAMEORIGIN":
                if not (
                    normalized_viewer
                    and normalized_target
                    and normalized_viewer == normalized_target
                ):
                    return False
            elif directive.startswith("ALLOW-FROM "):
                allowed_uri = directive[len("ALLOW-FROM ") :].strip()
                allowed_origin = _normalize_origin(allowed_uri)
                if not (
                    normalized_viewer
                    and allowed_origin
                    and normalized_viewer == allowed_origin
                ):
                    return False

    return True


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Manejador de redirecciones que bloquea saltos hacia redes internas o privadas."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Mapping[str, Any],
        newurl: str,
    ) -> urllib.request.Request | None:
        if not _is_safe_public_url(newurl):
            raise urllib.error.URLError("Unsafe redirect target")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url_iframe_embeddable(
    url: str,
    *,
    viewer_origin: str | None = None,
    timeout: float = 4.0,
) -> bool:
    """
    Consulta por HTTP si una URL pública permite ser embebida en un iframe.

    Realiza primero una petición `HEAD` (con fallback automático a `GET` ante
    códigos 405 o 501) protegiendo contra SSRF. Ante errores de red, timeouts
    o estados HTTP de error, falla de manera segura retornando `False`.

    Args:
        url: URL pública a inspeccionar.
        viewer_origin: Origen del portafolio que embeberá el iframe.
        timeout: Tiempo máximo de espera por petición en segundos.

    Returns:
        True si la URL responde con éxito y sus cabeceras permiten iframe.
    """
    cleaned_url = url.strip()
    if not cleaned_url or not _is_safe_public_url(cleaned_url):
        return False

    opener = urllib.request.build_opener(_SafeRedirectHandler)

    def _probe(method: str) -> bool:
        request = urllib.request.Request(
            cleaned_url,
            method=method,
            headers={"User-Agent": _PROBE_USER_AGENT},
        )
        with opener.open(request, timeout=timeout) as response:
            return evaluate_iframe_headers(
                response.headers,
                response.geturl(),
                viewer_origin=viewer_origin,
            )

    try:
        return _probe("HEAD")
    except urllib.error.HTTPError as err:
        if err.code in _HEAD_FALLBACK_STATUS_CODES:
            try:
                return _probe("GET")
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                return False
        return False
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def resolve_project_cta_label(project: Project) -> str:
    """
    Determina la etiqueta principal del botón de acción según el tipo de proyecto.

    Args:
        project: Instancia del modelo Project.

    Returns:
        Texto del CTA adaptado a proyecto WEB, API o DESKTOP.
    """
    return PROJECT_CTA_LABELS.get(project.project_type, "Ver Proyecto")


def build_projects_catalog_payload() -> dict[str, Any]:
    """
    Construye el payload del catálogo de proyectos serializado en tipos primitivos.

    Este payload se inyecta de forma segura mediante json_script para alimentar
    el filtrado en el cliente, la carga diferida de iframes y el visor de
    documentación técnica Markdown/PDF sin round-trips adicionales.

    Returns:
        Diccionario serializable a JSON con categorías, stack usado y proyectos.
    """
    categories = list_active_project_categories()
    skills = list_used_project_skills()
    projects = list_visible_projects()

    categories_data = [
        {
            "id": category.id,
            "name": category.name,
            "slug": category.slug,
            "description": category.description,
            "order": category.order,
        }
        for category in categories
    ]

    skills_data = [
        {
            "id": skill.id,
            "name": skill.name,
            "category": skill.category.name,
        }
        for skill in skills
    ]

    projects_data: list[dict[str, Any]] = []
    for project in projects:
        project_skills = [
            {
                "id": skill.id,
                "name": skill.name,
                "category": skill.category.name,
            }
            for skill in project.skills.all()
        ]
        skill_names = [skill["name"] for skill in project_skills]
        search_parts = [
            project.title,
            project.category.name,
            project.get_project_type_display(),
            project.short_description,
            *skill_names,
        ]
        search_index = " ".join(
            part.strip().lower() for part in search_parts if part and part.strip()
        )

        projects_data.append(
            {
                "id": project.id,
                "title": project.title,
                "slug": project.slug,
                "project_type": project.project_type,
                "project_type_label": project.get_project_type_display(),
                "category": {
                    "id": project.category.id,
                    "name": project.category.name,
                    "slug": project.category.slug,
                },
                "short_description": project.short_description,
                "detailed_description": project.detailed_description,
                "documentation_pdf_url": (
                    project.documentation_pdf.url if project.documentation_pdf else None
                ),
                "live_url": project.live_url.strip(),
                "is_embeddable": project.is_embeddable,
                "preview_image_url": (
                    project.preview_image.url
                    if project.has_available_preview_image
                    else None
                ),
                "repo_url": project.repo_url.strip()
                if project.has_public_repo
                else None,
                "has_public_repo": project.has_public_repo,
                "can_embed_preview": project.can_embed_preview,
                "has_technical_docs": project.has_technical_docs,
                "cta_label": resolve_project_cta_label(project),
                "is_featured": project.is_featured,
                "skills": project_skills,
                "search_index": search_index,
            }
        )

    return {
        "categories": categories_data,
        "skills": skills_data,
        "projects": projects_data,
    }


def filter_projects_payload(
    catalog_payload: dict[str, Any],
    *,
    category_slug: str | None = None,
    tech_or_query: str | None = None,
    project_type: str | None = None,
) -> list[dict[str, Any]]:
    """
    Filtra el catálogo serializado por categoría, tecnología/búsqueda y tipo.

    Args:
        catalog_payload: Diccionario generado por build_projects_catalog_payload.
        category_slug: Slug de la categoría funcional (opcional).
        tech_or_query: Término de tecnología o búsqueda libre (ej: "PYTHON").
        project_type: Tipo de proyecto ("WEB", "API", "DESKTOP", opcional).

    Returns:
        Lista de proyectos que cumplen todos los criterios activos.
    """
    normalized_category = (
        category_slug.strip().lower()
        if category_slug and category_slug.strip()
        else None
    )
    normalized_type = (
        project_type.strip().upper() if project_type and project_type.strip() else None
    )
    normalized_query = (
        tech_or_query.strip().lower()
        if tech_or_query and tech_or_query.strip()
        else None
    )

    filtered: list[dict[str, Any]] = []
    for project in catalog_payload.get("projects", []):
        if (
            normalized_category
            and project.get("category", {}).get("slug", "").lower()
            != normalized_category
        ):
            continue

        if (
            normalized_type
            and project.get("project_type", "").upper() != normalized_type
        ):
            continue

        if normalized_query:
            skill_match = any(
                normalized_query in skill.get("name", "").lower()
                for skill in project.get("skills", [])
            )
            index_match = normalized_query in project.get("search_index", "")
            if not skill_match and not index_match:
                continue

        filtered.append(project)

    return filtered
