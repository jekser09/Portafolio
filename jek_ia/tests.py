"""
Pruebas de la aplicación jek_ia (asistente de IA del portafolio).

Verifica la frontera de privacidad del contexto, la construcción de la
instrucción de sistema y, en lotes posteriores, el servicio de chat y la API.
"""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from curriculum.models import (
    Education,
    Experience,
    ExperienceHighlight,
    Profile,
    Reference,
    Skill,
    SkillCategory,
)
from proyectos.models import Project, ProjectCategory, ProjectType

from .selectors import get_portfolio_ai_context
from .services import (
    CHAT_HISTORY_SESSION_KEY,
    MAX_HISTORY_MESSAGES,
    MAX_USER_MESSAGE_CHARS,
    RATE_LIMIT_MAX_REQUESTS,
    ChatProviderUnavailableError,
    ChatRateLimitError,
    InvalidChatMessageError,
    build_system_instruction,
    send_chat_message,
)


class JekIaSelectorsTests(TestCase):
    """Pruebas del selector de contexto público para el asistente de IA."""

    def test_get_portfolio_ai_context_respects_visibility_and_query_budget(
        self,
    ) -> None:
        """Verifica exclusión de datos ocultos y ausencia de N+1 al iterar relaciones."""
        Profile.objects.create(
            full_name="Johand Castro",
            headline="Desarrollador Full Stack",
            bio="Bio pública.",
            email="johand@example.com",
            phone="3000000000",
        )
        skill_category = SkillCategory.objects.create(name="Backend", order=1)
        skill = Skill.objects.create(category=skill_category, name="Python", order=1)

        visible_exp = Experience.objects.create(
            company="PACOS",
            role="Desarrollador",
            start_date=date(2025, 1, 1),
            is_visible=True,
        )
        ExperienceHighlight.objects.create(
            experience=visible_exp,
            description="Logro público.",
            order=1,
        )
        Experience.objects.create(
            company="EMPRESA OCULTA",
            role="Rol Oculto",
            start_date=date(2020, 1, 1),
            is_visible=False,
        )
        Education.objects.create(
            institution="Universidad Central",
            degree="Ingeniería de Sistemas",
            year_completed=2025,
        )
        Reference.objects.create(
            name="Referencia Privada",
            role="Gerente",
            phone="3111111111",
            is_visible_on_web=False,
        )

        project_category = ProjectCategory.objects.create(name="RAG", order=1)
        visible_project = Project.objects.create(
            title="Proyecto Visible",
            category=project_category,
            short_description="Resumen visible.",
            is_visible=True,
        )
        visible_project.skills.add(skill)
        Project.objects.create(
            title="Proyecto Oculto",
            category=project_category,
            short_description="No debe aparecer.",
            is_visible=False,
        )

        context = get_portfolio_ai_context()

        self.assertEqual([exp.company for exp in context["experiences"]], ["PACOS"])
        self.assertEqual(
            [project.title for project in context["projects"]],
            ["Proyecto Visible"],
        )
        self.assertNotIn("references", context)

        with self.assertNumQueries(0):
            for category in context["skill_categories"]:
                list(category.skills.all())
            for exp in context["experiences"]:
                list(exp.highlights.all())
            for project in context["projects"]:
                list(project.skills.all())


class JekIaServicesTests(TestCase):
    """Pruebas de la construcción de la instrucción de sistema del asistente."""

    def test_build_system_instruction_includes_public_data_and_omits_private_repos(
        self,
    ) -> None:
        """Valida inclusión de datos públicos y omisión de ocultos y repos privados."""
        Profile.objects.create(
            full_name="Johand Castro",
            headline="Desarrollador Full Stack",
            bio="Bio pública.",
            email="johand@example.com",
            phone="3000000000",
        )
        skill_category = SkillCategory.objects.create(name="Backend", order=1)
        skill = Skill.objects.create(category=skill_category, name="Python", order=1)

        experience = Experience.objects.create(
            company="PACOS",
            role="Desarrollador",
            start_date=date(2025, 1, 1),
            is_visible=True,
        )
        ExperienceHighlight.objects.create(
            experience=experience,
            description="Desarrollo de ERP con Django.",
            order=1,
        )
        Experience.objects.create(
            company="EMPRESA OCULTA",
            role="Rol Oculto",
            start_date=date(2020, 1, 1),
            is_visible=False,
        )
        Education.objects.create(
            institution="Universidad Central",
            degree="Ingeniería de Sistemas",
            year_completed=2025,
        )

        category = ProjectCategory.objects.create(name="RAG", order=1)
        public_repo_project = Project.objects.create(
            title="Proyecto Repo Publico",
            category=category,
            project_type=ProjectType.API,
            short_description="Resumen con repo público.",
            repo_url="https://github.com/johandcastro/proyecto-publico",
        )
        public_repo_project.skills.add(skill)
        Project.objects.create(
            title="Proyecto Repo Privado",
            category=category,
            short_description="Resumen con repo privado.",
            repo_url="",
        )
        Project.objects.create(
            title="Proyecto Oculto",
            category=category,
            short_description="No debe aparecer.",
            is_visible=False,
            repo_url="https://github.com/johandcastro/oculto-secreto",
        )

        instruction = build_system_instruction()

        self.assertIn("Johand Castro", instruction)
        self.assertIn("Python", instruction)
        self.assertIn("Desarrollo de ERP con Django.", instruction)
        self.assertIn("Ingeniería de Sistemas", instruction)
        self.assertIn("Proyecto Repo Publico", instruction)
        self.assertIn("https://github.com/johandcastro/proyecto-publico", instruction)
        self.assertIn("Proyecto Repo Privado", instruction)
        self.assertEqual(instruction.count("Repositorio:"), 1)
        self.assertNotIn("Proyecto Oculto", instruction)
        self.assertNotIn("oculto-secreto", instruction)
        self.assertNotIn("EMPRESA OCULTA", instruction)

    def test_build_system_instruction_handles_empty_database_gracefully(self) -> None:
        """Garantiza una instrucción válida sin bloque de conocimiento si no hay datos."""
        instruction = build_system_instruction()

        self.assertTrue(instruction.strip())
        self.assertNotIn("# Bloque de conocimiento del portafolio", instruction)


class JekIaChatServiceTests(TestCase):
    """Pruebas del servicio de chat con Gemini mockeado."""

    def test_send_chat_message_persists_and_truncates_session_history(self) -> None:
        """Verifica que el historial se guarde y se recorte al máximo de turnos."""
        session: dict[str, object] = {
            CHAT_HISTORY_SESSION_KEY: [
                {"role": "user" if i % 2 == 0 else "model", "text": f"turno {i}"}
                for i in range(MAX_HISTORY_MESSAGES)
            ]
        }

        with patch("jek_ia.services._generate_gemini_reply", return_value="Hola"):
            result = send_chat_message(session, "¿Quién eres?")

        history = result["history"]
        self.assertEqual(len(history), MAX_HISTORY_MESSAGES)
        self.assertEqual(history[-1], {"role": "model", "text": "Hola"})
        self.assertNotIn({"role": "user", "text": "turno 0"}, history)
        self.assertEqual(session[CHAT_HISTORY_SESSION_KEY], history)

    def test_send_chat_message_validates_empty_and_oversized_input(self) -> None:
        """Garantiza el rechazo de mensajes vacíos o demasiado largos sin llamar a Gemini."""
        session: dict[str, object] = {}

        with patch("jek_ia.services._generate_gemini_reply") as mock_generate:
            with self.assertRaises(InvalidChatMessageError):
                send_chat_message(session, "   ")
            with self.assertRaises(InvalidChatMessageError):
                send_chat_message(session, "a" * (MAX_USER_MESSAGE_CHARS + 1))

            mock_generate.assert_not_called()

        self.assertNotIn(CHAT_HISTORY_SESSION_KEY, session)

    def test_send_chat_message_enforces_session_rate_limit(self) -> None:
        """Comprueba que el mensaje posterior al límite por ventana sea rechazado."""
        session: dict[str, object] = {}

        with patch("jek_ia.services._generate_gemini_reply", return_value="ok"):
            for _ in range(RATE_LIMIT_MAX_REQUESTS):
                send_chat_message(session, "Hola")

            with self.assertRaises(ChatRateLimitError):
                send_chat_message(session, "Hola")

    def test_send_chat_message_raises_provider_unavailable_without_api_key_or_on_error(
        self,
    ) -> None:
        """Valida el error controlado sin API key y ante fallos del cliente de Gemini."""
        session: dict[str, object] = {}

        with (
            override_settings(GEMINI_API_KEY=""),
            self.assertRaises(ChatProviderUnavailableError),
        ):
            send_chat_message(session, "Hola")

        failing_client = MagicMock()
        failing_client.models.generate_content.side_effect = RuntimeError("boom")
        with (
            override_settings(GEMINI_API_KEY="fake-key"),
            patch("jek_ia.services.genai.Client", return_value=failing_client),
            self.assertRaises(ChatProviderUnavailableError),
        ):
            send_chat_message(session, "Hola")

        self.assertNotIn(CHAT_HISTORY_SESSION_KEY, session)


class JekIaViewsTests(TestCase):
    """Pruebas de integración de los endpoints JSON del asistente (/chat/)."""

    def test_chat_history_and_reset_endpoints_manage_session_state(self) -> None:
        """Verifica lectura del historial de sesión y su limpieza por HTTP."""
        turns = [
            {"role": "user", "text": "Hola"},
            {"role": "model", "text": "¡Hola! ¿En qué te ayudo?"},
        ]
        session = self.client.session
        session[CHAT_HISTORY_SESSION_KEY] = turns
        session.save()

        history_response = self.client.get("/chat/history/")
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(history_response.json(), {"history": turns})

        reset_response = self.client.post("/chat/reset/")
        self.assertEqual(reset_response.status_code, 200)
        self.assertEqual(reset_response.json(), {"status": "cleared", "history": []})

        after_response = self.client.get("/chat/history/")
        self.assertEqual(after_response.json(), {"history": []})

    def test_chat_message_endpoint_returns_reply_and_maps_error_statuses(self) -> None:
        """Valida respuesta 200 y el mapeo de errores del servicio a 400/429/503."""
        payload = {"message": "¿Quién eres?"}
        success = {
            "reply": "Hola",
            "history": [{"role": "model", "text": "Hola"}],
        }

        with patch("jek_ia.views.send_chat_message", return_value=success):
            response = self.client.post(
                "/chat/message/",
                data=payload,
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "Hola")
        self.assertEqual(response.json()["history"], success["history"])

        error_cases = (
            (InvalidChatMessageError("mensaje inválido"), 400),
            (ChatRateLimitError("límite superado"), 429),
            (ChatProviderUnavailableError("sin servicio"), 503),
        )
        for error, expected_status in error_cases:
            with patch("jek_ia.views.send_chat_message", side_effect=error):
                response = self.client.post(
                    "/chat/message/",
                    data=payload,
                    content_type="application/json",
                )
            self.assertEqual(response.status_code, expected_status)
            self.assertIn("error", response.json())

    def test_chat_message_endpoint_rejects_invalid_json_and_wrong_method(self) -> None:
        """Garantiza 400 ante cuerpos inválidos y 405 ante métodos no permitidos."""
        with patch("jek_ia.views.send_chat_message") as mock_send:
            invalid_json = self.client.post(
                "/chat/message/",
                data="no-json",
                content_type="application/json",
            )
            wrong_type = self.client.post(
                "/chat/message/",
                data={"message": 123},
                content_type="application/json",
            )
            mock_send.assert_not_called()

        self.assertEqual(invalid_json.status_code, 400)
        self.assertEqual(wrong_type.status_code, 400)
        self.assertEqual(self.client.get("/chat/message/").status_code, 405)
