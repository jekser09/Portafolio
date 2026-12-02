"""
Capa de selectores (Consultas de Lectura) para la app jek_ia.

Reutiliza los selectores optimizados de `curriculum` y `proyectos` para reunir
el contexto público del portafolio que alimenta al asistente de IA, respetando
la frontera de privacidad (solo registros visibles, sin referencias de terceros).
"""

from typing import Any

from curriculum.selectors import (
    get_active_profile,
    list_education,
    list_skill_categories_with_skills,
    list_visible_experiences,
)
from proyectos.selectors import (
    list_active_project_categories,
    list_visible_projects,
)


def get_portfolio_ai_context() -> dict[str, Any]:
    """
    Reúne el contexto público del portafolio para el asistente de IA.

    Aplica únicamente selectores optimizados (sin consultas N+1) que ya filtran
    experiencias y proyectos ocultos. No incluye referencias laborales para
    evitar exponer datos personales de terceros a través del chat.

    Returns:
        Diccionario con perfil, categorías de habilidades, experiencias visibles,
        educación, categorías de proyectos activas y proyectos visibles.
    """
    return {
        "profile": get_active_profile(),
        "skill_categories": list(list_skill_categories_with_skills()),
        "experiences": list(list_visible_experiences()),
        "education": list(list_education()),
        "project_categories": list(list_active_project_categories()),
        "projects": list(list_visible_projects()),
    }
