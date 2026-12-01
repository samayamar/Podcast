from django.urls import include, path

urlpatterns = [
    path("", include("kern.urls")),
    path("konto/", include("konten.urls")),
    path("verwaltung/", include("konten.verwaltung_urls")),
]
