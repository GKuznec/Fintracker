from django.http import HttpResponse
from django.urls import reverse
from django.shortcuts import render, redirect
import random
import json
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from .models import USER, TRANSACTION
from .forms import SignUpForm, SignInForm

@login_required
def first_page(request):
    if request.method == 'POST':
        print(request.POST.get('balance'))
        print(request.POST.get('expenses'))
        print(request.POST.get('incomes'))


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



def sign_in(request):
    return render(request, "signin.html")

def sign_up(request):
    return render(request, "signup.html")


def all_users(request):
    context = {
        "users": USER.objects.all(),
        "transactions": TRANSACTION.objects.all(),
    }

    return render(request, "allusers.html",context=context)


