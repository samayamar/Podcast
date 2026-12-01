from django.urls import path

from . import views

app_name = "konten"
urlpatterns = [
    path("anmelden/", views.AnmeldenView.as_view(), name="anmelden"),
    path("abmelden/", views.abmelden, name="abmelden"),
    path("passwort/", views.passwort_aendern, name="passwort_aendern"),
    path("zwei-faktor/", views.zwei_faktor_pruefen, name="zwei_faktor_pruefen"),
    path("zwei-faktor/einrichten/", views.zwei_faktor_einrichten, name="zwei_faktor_einrichten"),
]
