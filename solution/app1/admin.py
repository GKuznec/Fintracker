from django.contrib import admin
from .models import Transaction


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "title", "kind", "category", "amount", "user")
    list_filter = ("kind", "category", "date")
    search_fields = ("title", "user__email")