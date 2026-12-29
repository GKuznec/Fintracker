from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "app1"
urlpatterns = [
    path("", views.first_page, name="index"),
    path("signin/", views.sign_in, name="signin"),
    path("signup/", views.sign_up, name="signup"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("profile/", views.profile, name="profile"),
    path("transactions/", views.transaction_list, name="transactions"),
    path("transactions/<int:pk>/edit/", views.transaction_edit, name="transaction_edit"),
    path("transactions/<int:pk>/delete/", views.transaction_delete, name="transaction_delete"),
]
