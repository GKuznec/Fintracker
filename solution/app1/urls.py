from django.urls import path

from . import views

app_name = 'app1'
urlpatterns = [
    path("", views.first_page,name="index"),
    path("users/",views.all_users, name="allusers"),
    path("signin/",views.sign_in, name="signin"),
    path("signup/", views.sign_up, name="signup"),
]