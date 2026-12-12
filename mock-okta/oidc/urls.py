from django.urls import path

from . import views

urlpatterns = [
    path("authorize", views.authorize),
    path("token", views.token),
    path("userinfo", views.userinfo),
    path("keys", views.keys),
    path("logout", views.logout),
    path("revoke", views.revoke),
    path("introspect", views.introspect),
]
