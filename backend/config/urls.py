from django.urls import path

from api import views

urlpatterns = [
    path("api/me", views.MeView.as_view()),
    path("api/health", views.HealthView.as_view()),
]
