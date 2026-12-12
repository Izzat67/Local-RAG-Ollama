from django.urls import path

from api import views

urlpatterns = [
    path("api/me", views.MeView.as_view()),
    path("api/health", views.HealthView.as_view()),
    path("api/documents", views.DocumentListView.as_view()),
    path("api/documents/<uuid:document_id>", views.DocumentDetailView.as_view()),
    path("api/chat", views.ChatView.as_view()),
]
