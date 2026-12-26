from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health, name="health"),
    path("api/plan", views.plan, name="plan"),
    path("api/replan", views.replan, name="replan"),
    path("", views.index, name="index"),
]
