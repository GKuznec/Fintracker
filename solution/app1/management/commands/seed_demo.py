"""Create a demo account with realistic transactions for the last few months.

Usage:
    python manage.py seed_demo
    python manage.py seed_demo --months 6
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction as db_transaction
from django.utils import timezone

from app1.models import Currency, Profile, Transaction

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo12345"

Kind = Transaction.Kind
Category = Transaction.Category

# (title, category, min amount, max amount, times per month)
EVERYDAY_EXPENSES = [
    ("Grocery store", Category.PRODUCTS, 40, 180, 6),
    ("Supermarket", Category.PRODUCTS, 30, 150, 4),
    ("Cinema", Category.ENTERTAINMENT, 30, 60, 1),
    ("Restaurant", Category.ENTERTAINMENT, 60, 220, 2),
    ("Taxi", Category.OTHER, 15, 45, 3),
]

# (title, category, amount, day of month)
MONTHLY_BILLS = [
    ("Rent", Category.HOUSING, Decimal("2800.00"), 5),
    ("Electricity", Category.HOUSING, Decimal("210.00"), 12),
    ("Internet", Category.SUBSCRIPTIONS, Decimal("60.00"), 15),
]


class Command(BaseCommand):
    help = "Create (or recreate) the demo account demo@demo.com with sample transactions."

    def add_arguments(self, parser):
        parser.add_argument("--months", type=int, default=12, help="How many months of history to create.")

    @db_transaction.atomic
    def handle(self, *args, **options):
        months = options["months"]
        rng = random.Random(42)
        today = timezone.localdate()
        start = today - timedelta(days=months * 30)

        User.objects.filter(username=DEMO_EMAIL).delete()
        user = User.objects.create_user(username=DEMO_EMAIL, email=DEMO_EMAIL, password=DEMO_PASSWORD)
        Profile.objects.create(user=user, nickname="Demo", currency=Currency.PLN)

        rows = []

        def add(kind, title, category, amount, day, currency=Currency.PLN):
            if start <= day <= today:
                rows.append(Transaction(
                    user=user, kind=kind, title=title, category=category,
                    amount=Decimal(amount).quantize(Decimal("0.01")), currency=currency, date=day,
                ))

        month_start = start.replace(day=1)
        while month_start <= today:
            def on(day_of_month):
                return month_start.replace(day=min(day_of_month, 28))

            add(Kind.INCOME, "Salary", Category.SALARY, Decimal("8500.00"), on(10))
            if rng.random() < 0.5:
                add(Kind.INCOME, "Freelance project", Category.SALARY, rng.randint(150, 400), on(20), Currency.USD)

            for title, category, amount, day in MONTHLY_BILLS:
                add(Kind.EXPENSE, title, category, amount, on(day))
            add(Kind.EXPENSE, "Video streaming", Category.SUBSCRIPTIONS, Decimal("15.99"), on(18), Currency.EUR)
            add(Kind.EXPENSE, "Music streaming", Category.SUBSCRIPTIONS, Decimal("23.99"), on(22))

            for title, category, low, high, times in EVERYDAY_EXPENSES:
                for _ in range(times):
                    add(Kind.EXPENSE, title, category, rng.randint(low, high) + rng.choice([0, 0.49, 0.99]),
                        on(rng.randint(1, 28)))

            month_start = (month_start + timedelta(days=32)).replace(day=1)

        trip = today - timedelta(days=60)
        add(Kind.EXPENSE, "Hotel Berlin", Category.TRAVEL, Decimal("240.00"), trip, Currency.EUR)
        add(Kind.EXPENSE, "Train to Berlin", Category.TRAVEL, Decimal("39.90"), trip - timedelta(days=1), Currency.EUR)
        add(Kind.EXPENSE, "Museum tickets", Category.TRAVEL, Decimal("24.00"), trip + timedelta(days=1), Currency.EUR)
        add(Kind.EXPENSE, "New headphones", Category.ELECTRONICS, Decimal("129.00"), today - timedelta(days=25), Currency.USD)

        Transaction.objects.bulk_create(rows)

        self.stdout.write(self.style.SUCCESS(
            f"Created {len(rows)} transactions for {DEMO_EMAIL} (password: {DEMO_PASSWORD})"
        ))