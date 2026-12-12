from django.urls import include, path

from oidc import views

urlpatterns = [
    path(".well-known/openid-configuration", views.discovery),
    path("oauth2/default/.well-known/openid-configuration", views.discovery),
    path("oauth2/default/v1/", include("oidc.urls")),
]
