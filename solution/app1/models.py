from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator
from decimal import Decimal
from django.utils import timezone


class Currency(models.TextChoices):
    PLN = "PLN", "PLN (zł)"
    USD = "USD", "USD ($)"
    EUR = "EUR", "EUR (€)"
    UAH = "UAH", "UAH (₴)"

    @property
    def symbol(self):
        return {"PLN": "zł", "USD": "$", "EUR": "€", "UAH": "₴"}[self.value]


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
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.PLN)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"{self.date} {self.title} {self.signed_amount} {self.currency}"

    @property
    def is_income(self):
        return self.kind == self.Kind.INCOME

    @property
    def signed_amount(self):
        return self.amount if self.is_income else -self.amount

    @property
    def currency_symbol(self):
        return Currency(self.currency).symbol


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    nickname = models.CharField(max_length=50, blank=True)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.PLN)

    def __str__(self):
        return self.display_name

    @classmethod
    def for_user(cls, user):
        """Return the user's profile, or an unsaved one with defaults if there is none yet."""
        try:
            return user.profile
        except cls.DoesNotExist:
            return cls(user=user)

    @property
    def display_name(self):
        return self.nickname or self.user.email or self.user.get_username()

    @property
    def currency_symbol(self):
        return Currency(self.currency).symbol


class ExchangeRate(models.Model):
    """How many PLN one unit of `currency` was worth on `date`.

    Weekends and holidays get their own row, holding the previous business day's rate.
    """

    currency = models.CharField(max_length=3, choices=Currency.choices)
    date = models.DateField()
    rate_to_pln = models.DecimalField(max_digits=12, decimal_places=6)

    class Meta:
        ordering = ["-date", "currency"]
        constraints = [
            models.UniqueConstraint(fields=["currency", "date"], name="unique_rate_per_currency_and_date"),
        ]

    def __str__(self):
        return f"{self.date} {self.currency} {self.rate_to_pln}"
