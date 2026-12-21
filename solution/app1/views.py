from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.shortcuts import redirect, render
from .forms import SignInForm, SignUpForm, TransactionForm
from .models import Transaction

@login_required
def first_page(request):
    form = TransactionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        transaction = form.save(commit=False)
        transaction.user = request.user
        transaction.save()
        messages.success(request, "Transaction added")
        return redirect("app1:index")

    transactions = request.user.transactions.all()
    totals = transactions.aggregate(
        income=Sum("amount", filter=Q(kind=Transaction.Kind.INCOME), default=Decimal("0")),
        expense=Sum("amount", filter=Q(kind=Transaction.Kind.EXPENSE), default=Decimal("0")),
    )

    context = {
        "form": form,
        "income": totals["income"],
        "expense": totals["expense"],
        "balance": totals["income"] - totals["expense"],
        "recent": transactions[:10],
    }
    return render(request, "index.html", context)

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