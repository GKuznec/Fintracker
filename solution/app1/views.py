import re
from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .currency import add_converted_amounts
from .forms import ProfileForm, SignInForm, SignUpForm, TransactionFilterForm, TransactionForm
from .models import Currency, Profile, Transaction

DASHBOARD_LIMIT = 50
PAGE_SIZE = 20


def month_start(day):
    return day.replace(day=1)


def next_month(day):
    return month_start(month_start(day) + timedelta(days=32))


def get_period(request):
    today = timezone.localdate()
    period = request.GET.get("period")

    if period == "month":
        try:
            year, month = map(int, request.GET.get("month", "").split("-"))
            start = date(year, month, 1)
            end = next_month(start) - timedelta(days=1)
        except (ValueError, OverflowError):
            start = month_start(today)
            end = next_month(start) - timedelta(days=1)
        return {"name": "month", "start": start, "end": end, "by_month": False,
                "title": start.strftime("%B %Y"), "month_value": start.strftime("%Y-%m")}

    if period == "12m":
        start = month_start(today)
        for _ in range(11):
            start = month_start(start - timedelta(days=1))
        return {"name": "12m", "start": start, "end": today, "by_month": True,
                "title": "Last 12 months", "month_value": today.strftime("%Y-%m")}

    return {"name": "30d", "start": today - timedelta(days=29), "end": today, "by_month": False,
            "title": "Last 30 days", "month_value": today.strftime("%Y-%m")}


def get_day(request):
    try:
        return date.fromisoformat(request.GET.get("day", ""))
    except ValueError:
        return None


def get_totals(transactions):
    """Totals in the main currency. Transactions without an exchange rate are left out."""
    totals = {"income": Decimal("0"), "expense": Decimal("0")}
    for t in transactions:
        if t.converted is not None:
            totals[t.kind] += t.converted
    totals["balance"] = totals["income"] - totals["expense"]
    return totals


def build_chart(transactions, period):
    start, end = period["start"], period["end"]

    if period["by_month"]:
        buckets = []
        current = start
        while current <= end:
            buckets.append(current)
            current = next_month(current)
        label_format = "%b"
    else:
        buckets = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        label_format = "%d.%m"

    sums = {kind: dict.fromkeys(buckets, Decimal("0")) for kind in Transaction.Kind.values}
    for t in transactions:
        if t.converted is not None:
            bucket = month_start(t.date) if period["by_month"] else t.date
            sums[t.kind][bucket] += t.converted

    return {
        "labels": [b.strftime(label_format) for b in buckets],
        "income": [float(value) for value in sums[Transaction.Kind.INCOME].values()],
        "expense": [float(value) for value in sums[Transaction.Kind.EXPENSE].values()],
    }


def format_axis(value):
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 10_000:
        return f"{value / 1_000:.1f}k"
    if 0 < value < 10:
        return f"{value:.2f}"
    return f"{value:.0f}"


def build_svg(chart, currency, width=600, height=340):
    pad_left, pad_right, pad_top, pad_bottom = 65, 10, 10, 25
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom
    bottom = pad_top + plot_h

    top_value = max(chart["income"] + chart["expense"], default=0) or 1
    n = len(chart["labels"])
    step = plot_w / n
    bar_w = step * 0.35
    label_every = 1 if n <= 12 else 5

    bars, labels, grid = [], [], []
    for i, (label, income, expense) in enumerate(zip(chart["labels"], chart["income"], chart["expense"])):
        x = pad_left + i * step + step * 0.15
        for value, kind, offset in ((income, "income", 0), (expense, "expense", bar_w)):
            if value <= 0:
                continue
            h = value / top_value * plot_h
            bars.append({
                "x": f"{x + offset:.1f}", "y": f"{bottom - h:.1f}",
                "w": f"{bar_w - 1:.1f}", "h": f"{h:.1f}",
                "kind": kind, "title": f"{label} {kind}: {value:.2f} {currency}",
            })
        if i % label_every == 0:
            labels.append({"x": f"{x + bar_w:.1f}", "text": label})

    for fraction in (0, 0.5, 1):
        y = bottom - fraction * plot_h
        grid.append({"y": f"{y:.1f}", "text": f"{format_axis(top_value * fraction)} {currency}"})

    return {
        "width": width, "height": height,
        "left": pad_left, "right": width - pad_right,
        "label_y": height - 6, "text_x": pad_left - 8,
        "bars": bars, "labels": labels, "grid": grid,
    }


@never_cache
@login_required
def first_page(request):
    main_currency = Profile.for_user(request.user).currency
    form = TransactionForm(request.POST or None, initial={"currency": main_currency})
    if request.method == "POST" and form.is_valid():
        transaction = form.save(commit=False)
        transaction.user = request.user
        transaction.save()
        messages.success(request, "Transaction added")
        return redirect("app1:index")

    transactions = list(request.user.transactions.all())
    add_converted_amounts(transactions, main_currency)

    period = get_period(request)
    in_period = [t for t in transactions if period["start"] <= t.date <= period["end"]]
    day = get_day(request)
    listed = [t for t in transactions if t.date == day] if day else transactions[:DASHBOARD_LIMIT]
    context = {
        "form": form,
        "totals": get_totals(transactions),
        "period_totals": get_totals(in_period),
        "period": period,
        "svg": build_svg(build_chart(in_period, period), Currency(main_currency).symbol),
        "listed": listed,
        "day": day,
        "day_totals": get_totals(listed) if day else None,
        "main_currency": main_currency,
        "missing_rates": sum(t.converted is None for t in transactions),
    }
    return render(request, "index.html", context)


def filter_transactions(transactions, filters):
    """Apply the filled-in filters from TransactionFilterForm.cleaned_data."""
    for field in ("kind", "category", "currency"):
        if filters.get(field):
            transactions = transactions.filter(**{field: filters[field]})
    if filters.get("date_from"):
        transactions = transactions.filter(date__gte=filters["date_from"])
    if filters.get("date_to"):
        transactions = transactions.filter(date__lte=filters["date_to"])
    if filters.get("q"):
        # On SQLite, icontains ignores case only for ASCII letters; iregex handles all of them.
        transactions = transactions.filter(title__iregex=re.escape(filters["q"]))
    return transactions


@never_cache
@login_required
def transaction_list(request):
    form = TransactionFilterForm(request.GET)
    form.is_valid()  # invalid filters show an error and are not applied
    found = filter_transactions(request.user.transactions.all(), form.cleaned_data)
    # pk makes the order unambiguous, so rows cannot repeat or vanish between pages.
    page = Paginator(found.order_by("-date", "-created_at", "-pk"), PAGE_SIZE).get_page(request.GET.get("page"))

    main_currency = Profile.for_user(request.user).currency
    listed = list(page.object_list)
    add_converted_amounts(listed, main_currency)
    return render(request, "transactions.html", {
        "form": form,
        "page": page,
        "listed": listed,
        "main_currency": main_currency,
    })


@never_cache
@login_required
def transaction_edit(request, pk):
    transaction = get_object_or_404(request.user.transactions, pk=pk)
    form = TransactionForm(request.POST or None, instance=transaction)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Transaction updated")
        return redirect("app1:index")
    return render(request, "transaction_edit.html", {"form": form})


@never_cache
@login_required
def transaction_delete(request, pk):
    """GET shows the confirmation page, only POST deletes."""
    transaction = get_object_or_404(request.user.transactions, pk=pk)
    if request.method == "POST":
        transaction.delete()
        messages.success(request, "Transaction deleted")
        return redirect("app1:index")
    return render(request, "transaction_delete.html", {"transaction": transaction})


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


@never_cache
@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=Profile.for_user(request.user))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated")
        return redirect("app1:index")
    return render(request, "profile.html", {"form": form})
