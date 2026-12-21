from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import SignInForm, SignUpForm


@login_required
def first_page(request):
    return render(request, "index.html")


def sign_in(request):
    if request.user.is_authenticated:
        return redirect("app1:index")
    form = SignInForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("app1:index")
    return render(request, "signin.html", {"form": form})


def sign_up(request):
    if request.user.is_authenticated:
        return redirect("app1:index")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("app1:index")
    return render(request, "signup.html", {"form": form})


@login_required
def profile(request):
    return render(request, "profile.html")