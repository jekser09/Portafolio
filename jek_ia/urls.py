from django.urls import path

from . import views

app_name = "jek_ia"

urlpatterns = [
    path("history/", views.chat_history_view, name="history"),
    path("message/", views.chat_message_view, name="message"),
    path("reset/", views.chat_reset_view, name="reset"),
]
