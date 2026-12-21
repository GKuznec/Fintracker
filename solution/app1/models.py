from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator
from decimal import Decimal
from django.utils import timezone


class Transaction(models.Model):
    class Kind(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    class Category(models.TextChoices):
        SALARY = "salary", "Salary"
        PRODUCTS = "products", "Products"
        HOUSING = "housing", "Housing costs"
        TRAVEL = "travel", "Travel"
        ENTERTAINMENT = "entertainment", "Entertainment"
        ELECTRONICS = "electronics", "Electronics"
        SUBSCRIPTIONS = "subscriptions", "Subscriptions"
        OTHER = "other", "Other"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.EXPENSE)
    title = models.CharField(max_length=200)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"{self.date} {self.title} {self.signed_amount}"

    @property
    def is_income(self):
        return self.kind == self.Kind.INCOME

    @property
    def signed_amount(self):
        return self.amount if self.is_income else -self.amount