from django.http import HttpResponse
from django.urls import reverse
from django.shortcuts import render
import random
import json
from django.contrib.auth import authenticate, login

from .models import USER, TRANSACTION
def first_page(request):
    if request.method == 'POST':
        print(request.POST.get('balance'))
        print(request.POST.get('expenses'))
        print(request.POST.get('incomes'))


    return render(request, "index.html")



def my_view(request):
    email = request.POST["email"]
    password = request.POST["password"]
    user = authenticate(request, email=email, password=password)
    if user is not None:
        login(request, user)
        # Redirect to a success page.
        ...
    else:
        # Return an 'invalid login' error message.
        ...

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


