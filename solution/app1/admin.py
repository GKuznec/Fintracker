from django.contrib import admin
from .models import ExchangeRate, Profile, Transaction


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "title", "kind", "category", "amount", "currency", "user")
    list_filter = ("kind", "currency", "category", "date")
    search_fields = ("title", "user__email")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "nickname", "currency")
    list_filter = ("currency",)
    search_fields = ("nickname", "user__email")


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = ("date", "currency", "rate_to_pln")
    list_filter = ("currency", "date")
