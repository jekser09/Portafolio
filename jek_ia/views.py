"""
Vistas de transporte HTTP para la aplicación jek_ia (asistente de IA).

Responsabilidad exclusiva de validar la petición, invocar los servicios y
retornar respuestas JSON. Cero lógica de negocio y cero ORM directo.
"""

import json
from http import HTTPStatus

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .services import (
    ChatProviderUnavailableError,
    ChatRateLimitError,
    InvalidChatMessageError,
    clear_session_chat_history,
    get_session_chat_history,
    send_chat_message,
)


@require_GET
def chat_history_view(request: HttpRequest) -> JsonResponse:
    """Devuelve el historial de chat almacenado en la sesión del visitante."""
    return JsonResponse({"history": get_session_chat_history(request.session)})


@require_POST
def chat_message_view(request: HttpRequest) -> JsonResponse:
    """
    Procesa un mensaje del visitante y devuelve la respuesta del asistente.

    Espera un cuerpo JSON `{"message": "<texto>"}` y traduce los errores del
    servicio a códigos HTTP: 400 (entrada inválida), 429 (límite de tasa) y
    503 (proveedor de IA no disponible).
    """
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"error": "El cuerpo de la petición no es un JSON válido."},
            status=HTTPStatus.BAD_REQUEST,
        )

    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, str):
        return JsonResponse(
            {"error": "El campo 'message' es obligatorio y debe ser texto."},
            status=HTTPStatus.BAD_REQUEST,
        )

    try:
        result = send_chat_message(request.session, message)
    except InvalidChatMessageError as exc:
        return JsonResponse({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
    except ChatRateLimitError as exc:
        return JsonResponse({"error": str(exc)}, status=HTTPStatus.TOO_MANY_REQUESTS)
    except ChatProviderUnavailableError as exc:
        return JsonResponse(
            {"error": str(exc)},
            status=HTTPStatus.SERVICE_UNAVAILABLE,
        )

    return JsonResponse(result, status=HTTPStatus.OK)


@require_POST
def chat_reset_view(request: HttpRequest) -> JsonResponse:
    """Limpia el historial de chat de la sesión del visitante."""
    clear_session_chat_history(request.session)
    return JsonResponse({"status": "cleared", "history": []})
