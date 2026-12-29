import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .currency import Converter
from .models import ExchangeRate, Profile, Transaction

FRIDAY = date(2026, 12, 18)
SUNDAY = date(2026, 12, 20)


class FakeNBP:
    """Stands in for urlopen: answers range requests from a {(code, date): rate} dict."""

    def __init__(self):
        self.rates = {}
        self.calls = []
        self.error = None

    def __call__(self, url, timeout, context):
        self.calls.append(url)
        if self.error:
            raise self.error
        code, start, end = url.split("/A/")[1].split("/")[:3]
        rows = [
            {"effectiveDate": day.isoformat(), "mid": float(rate)}
            for (c, day), rate in sorted(self.rates.items())
            if c == code and start <= day.isoformat() <= end
        ]
        if (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 > 93:
            raise HTTPError(url, 400, "Bad Request - Limit exceeded", {}, None)
        if not rows:
            raise HTTPError(url, 404, "NotFound", {}, None)
        return BytesIO(json.dumps({"rates": rows}).encode())


class AppTestCase(TestCase):
    """A logged-in user and a fake NBP API, so no test touches the network."""

    def setUp(self):
        cache.clear()
        self.nbp = FakeNBP()
        patcher = patch("app1.currency.urlopen", self.nbp)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = User.objects.create_user("a@example.com", "a@example.com", "pass")
        self.client.force_login(self.user)
        self.index = reverse("app1:index")
        self.profile = reverse("app1:profile")

    def add(self, kind, amount, currency="PLN", day=None):
        return Transaction.objects.create(
            user=self.user, kind=kind, title="t", amount=Decimal(amount),
            currency=currency, date=day or timezone.localdate(),
        )

    def set_main(self, currency, **kwargs):
        return self.client.post(self.profile, {"nickname": "", "currency": currency}, **kwargs)


class DashboardTests(AppTestCase):
    def test_totals_are_all_time(self):
        self.add("income", "100", day=timezone.localdate() - timedelta(days=1000))
        self.add("expense", "30")
        response = self.client.get(self.index)
        self.assertEqual(response.context["totals"]["balance"], Decimal("70"))
        self.assertEqual(response.context["period_totals"]["income"], Decimal("0"))

    def test_chart_periods(self):
        self.add("income", "100")
        self.add("expense", "30")
        month = timezone.localdate().strftime("%Y-%m")
        for query in ({}, {"period": "30d"}, {"period": "12m"}, {"period": "month", "month": month}):
            with self.subTest(query=query):
                bars = self.client.get(self.index, query).context["svg"]["bars"]
                self.assertEqual([b["kind"] for b in bars], ["income", "expense"])

    def test_invalid_month_falls_back_to_current(self):
        current = timezone.localdate().strftime("%Y-%m")
        for month in ("", "abc", "2026-13", "9999-12"):
            with self.subTest(month=month):
                response = self.client.get(self.index, {"period": "month", "month": month})
                self.assertEqual(response.context["period"]["month_value"], current)

    def test_today_is_the_date_in_warsaw(self):
        with patch("django.utils.timezone.now", return_value=datetime(2026, 1, 1, 23, 30, tzinfo=UTC)):
            self.assertEqual(timezone.localdate(), date(2026, 1, 2))

    def test_list_shows_latest_50_or_the_whole_day(self):
        old = self.add("expense", "1", day=FRIDAY - timedelta(days=1))
        for _ in range(60):
            self.add("expense", "1", day=FRIDAY)
        response = self.client.get(self.index)
        self.assertEqual(len(response.context["listed"]), 50)
        self.assertNotIn(old, response.context["listed"])
        self.assertEqual(response.context["totals"]["expense"], Decimal("61"))
        self.assertContains(response, 'href="/app1/transactions/"')
        day = self.client.get(self.index, {"day": FRIDAY.isoformat()})
        self.assertEqual(len(day.context["listed"]), 60)
        self.assertContains(response, 'data-collapse="5"', count=1)

    def test_form_currency_defaults_to_main_but_can_differ(self):
        self.set_main("EUR")
        self.assertContains(self.client.get(self.index), '<option value="EUR" selected>')
        self.client.post(self.index, {
            "kind": "expense", "title": "x", "amount": "5", "currency": "UAH",
            "category": "other", "date": FRIDAY.isoformat(),
        })
        self.assertEqual(Transaction.objects.get().currency, "UAH")


class EditDeleteTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.transaction = self.add("expense", "10", day=FRIDAY)
        self.edit = reverse("app1:transaction_edit", args=[self.transaction.pk])
        self.delete = reverse("app1:transaction_delete", args=[self.transaction.pk])
        self.data = {
            "kind": "income", "title": "New title", "amount": "25.50", "currency": "PLN",
            "category": "salary", "date": SUNDAY.isoformat(),
        }

    def test_rows_have_buttons(self):
        for url in (self.index, reverse("app1:transactions")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, f'href="{self.edit}"')
                self.assertContains(response, f'href="{self.delete}"')

    def test_edit(self):
        response = self.client.get(self.edit)
        self.assertContains(response, 'value="10.00"')
        self.assertContains(response, f'value="{FRIDAY.isoformat()}"')
        response = self.client.post(self.edit, self.data, follow=True)
        self.assertRedirects(response, self.index)
        self.assertContains(response, "Transaction updated")
        saved = Transaction.objects.get()
        self.assertEqual(
            (saved.pk, saved.user, saved.kind, saved.title, saved.amount, saved.category, saved.date),
            (self.transaction.pk, self.user, "income", "New title", Decimal("25.50"), "salary", SUNDAY),
        )

    def test_invalid_edit_is_not_saved(self):
        response = self.client.post(self.edit, {**self.data, "amount": "0"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors["amount"])
        self.assertEqual(Transaction.objects.get().title, "t")

    def test_delete_needs_confirmation_by_post(self):
        self.assertContains(self.client.get(self.delete), "Delete this transaction?")
        self.assertTrue(Transaction.objects.exists())
        response = self.client.post(self.delete, follow=True)
        self.assertRedirects(response, self.index)
        self.assertContains(response, "Transaction deleted")
        self.assertFalse(Transaction.objects.exists())

    def test_other_users_transaction_is_404(self):
        self.client.force_login(User.objects.create_user("b@example.com", "b@example.com", "pass"))
        for url in (self.edit, self.delete):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, self.data).status_code, 404)
        self.assertEqual(Transaction.objects.get().title, "t")

    def test_login_is_required(self):
        self.client.logout()
        for url in (self.edit, self.delete, reverse("app1:transactions")):
            with self.subTest(url=url):
                self.assertRedirects(self.client.post(url, self.data), f"/app1/signin/?next={url}")
        self.assertEqual(Transaction.objects.get().title, "t")


class TransactionListTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("app1:transactions")

    def create(self, title, user=None, **kwargs):
        return Transaction.objects.create(user=user or self.user, title=title, amount=1, **kwargs)

    def titles(self, **query):
        return {t.title for t in self.client.get(self.url, query).context["listed"]}

    def test_pagination_keeps_filters(self):
        for n in range(45):
            self.create(f"food {n}")
        self.create("other")
        seen = []
        for page, size in ((1, 20), (2, 20), (3, 5)):
            response = self.client.get(self.url, {"q": "food", "page": page})
            self.assertEqual(len(response.context["listed"]), size)
            seen += [t.pk for t in response.context["listed"]]
        self.assertEqual(len(set(seen)), 45)
        self.assertContains(response, 'href="?q=food&amp;page=2"')
        self.assertEqual(self.client.get(self.url, {"page": "abc"}).context["page"].number, 1)
        self.assertEqual(self.client.get(self.url, {"page": "99"}).context["page"].number, 3)

    def test_filters(self):
        self.create("pay", kind="income", category="salary", currency="PLN", date=FRIDAY)
        self.create("trip", kind="expense", category="travel", currency="PLN", date=SUNDAY)
        self.create("shop", kind="expense", category="products", currency="PLN", date=SUNDAY + timedelta(days=1))
        Transaction.objects.filter(title="shop").update(currency="EUR")
        for query, expected in (
            ({}, {"pay", "trip", "shop"}),
            ({"kind": "income"}, {"pay"}),
            ({"category": "travel"}, {"trip"}),
            ({"currency": "EUR"}, {"shop"}),
            ({"date_from": SUNDAY.isoformat()}, {"trip", "shop"}),
            ({"date_to": SUNDAY.isoformat()}, {"pay", "trip"}),
            ({"date_from": SUNDAY.isoformat(), "date_to": SUNDAY.isoformat()}, {"trip"}),
            ({"kind": "expense", "currency": "PLN"}, {"trip"}),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.titles(**query), expected)

    def test_search_ignores_case_and_takes_text_literally(self):
        for title in ("Coffee", "Кава", "Żabka", "100% (a+b)"):
            self.create(title)
        for q, expected in (("coff", "Coffee"), ("кав", "Кава"), ("żab", "Żabka"), ("% (A+", "100% (a+b)")):
            with self.subTest(q=q):
                self.assertEqual(self.titles(q=q), {expected})
        self.assertEqual(self.titles(q=".*"), set())

    def test_invalid_filters_show_errors(self):
        self.create("t")
        for query in (
            {"kind": "x"}, {"date_from": "abc"},
            {"date_from": SUNDAY.isoformat(), "date_to": FRIDAY.isoformat()},
        ):
            with self.subTest(query=query):
                response = self.client.get(self.url, query)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "errorlist")

    def test_other_users_transactions_are_hidden(self):
        self.create("secret", user=User.objects.create_user("b@example.com"))
        self.assertEqual(self.titles(), set())

    def test_amounts_are_converted(self):
        self.nbp.rates = {("EUR", FRIDAY): "4.32"}
        self.add("expense", "20", "EUR", FRIDAY)
        self.assertContains(self.client.get(self.url), "(≈ 86.40 zł)")


class ProfileTests(AppTestCase):
    def test_header_shows_nickname_or_email(self):
        header = '<a class="muted" href="/app1/profile/">{}</a>'
        self.assertContains(self.client.get(self.profile), header.format("a@example.com"), html=True)
        for nickname, shown in (("Neo", "Neo"), ("", "a@example.com")):
            response = self.client.post(self.profile, {"nickname": nickname, "currency": "EUR"}, follow=True)
            self.assertContains(response, header.format(shown), html=True)

    def test_saving_redirects_to_dashboard_in_new_currency(self):
        self.client.get(self.index)
        response = self.set_main("USD", follow=True)
        self.assertRedirects(response, self.index)
        self.assertContains(response, "Profile updated")
        self.assertContains(response, '<div class="stat-value">0.00 $</div>', html=True)

    def test_invalid_currency_is_rejected(self):
        self.assertEqual(self.set_main("GBP").status_code, 200)
        self.assertFalse(Profile.objects.exists())

    def test_pages_are_not_cached(self):
        for url in (self.index, self.profile):
            with self.subTest(url=url):
                header = self.client.get(url)["Cache-Control"]
                self.assertIn("no-cache", header)
                self.assertIn("no-store", header)

    def test_back_link_is_on_profile_only(self):
        link = '<a class="back-link" href="/app1/">← Back to dashboard</a>'
        self.assertContains(self.client.get(self.profile), link, html=True)
        self.assertNotContains(self.client.get(self.index), "Back to dashboard")

    def test_anonymous_pages(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("app1:signin")).status_code, 200)
        self.assertRedirects(self.client.get(self.profile), "/app1/signin/?next=/app1/profile/")


class CurrencyTests(AppTestCase):
    def test_transactions_keep_currency_when_main_changes(self):
        self.nbp.rates = {("EUR", FRIDAY): "4.32", ("USD", FRIDAY): "4.00"}
        self.add("expense", "20", "EUR", FRIDAY)
        self.add("income", "100", "PLN", FRIDAY)
        self.assertContains(self.client.get(self.index), "(≈ 86.40 zł)")
        response = self.set_main("USD", follow=True)
        self.assertEqual(set(Transaction.objects.values_list("currency", flat=True)), {"EUR", "PLN"})
        self.assertContains(response, "20.00 €")
        self.assertContains(response, "(≈ 21.60 $)")
        self.assertContains(response, "100.00 zł")
        self.assertContains(response, "(≈ 25.00 $)")

    def test_all_totals_are_converted(self):
        self.nbp.rates = {("USD", FRIDAY): "4.00"}
        self.add("income", "100", "PLN", FRIDAY)
        self.add("income", "10", "USD", FRIDAY)
        context = self.client.get(self.index, {
            "period": "month", "month": "2026-12", "day": FRIDAY.isoformat(),
        }).context
        for name in ("totals", "period_totals", "day_totals"):
            self.assertEqual(context[name]["income"], Decimal("140.00"))
        self.assertIn("140.00 zł", context["svg"]["bars"][0]["title"])
        self.set_main("USD")
        self.assertEqual(self.client.get(self.index).context["totals"]["income"], Decimal("35.00"))

    def test_weekend_uses_previous_business_day_and_is_stored(self):
        self.nbp.rates = {("USD", FRIDAY): "4.10", ("USD", FRIDAY - timedelta(days=1)): "3.00"}
        self.assertEqual(Converter([("USD", SUNDAY)]).rate("USD", SUNDAY), Decimal("4.10"))
        self.assertEqual(ExchangeRate.objects.get(currency="USD", date=SUNDAY).rate_to_pln, Decimal("4.10"))
        Converter([("USD", SUNDAY)])
        self.assertEqual(len(self.nbp.calls), 1)

    def test_stored_rate_is_reused(self):
        ExchangeRate.objects.create(currency="USD", date=FRIDAY, rate_to_pln="4.00")
        self.add("income", "10", "USD", FRIDAY)
        self.assertEqual(self.client.get(self.index).context["totals"]["income"], Decimal("40.00"))
        self.assertEqual(self.nbp.calls, [])

    def test_many_dates_are_split_into_93_day_requests(self):
        days = [FRIDAY - timedelta(days=n) for n in range(300)]
        published = [FRIDAY - timedelta(days=n) for n in range(307)]
        self.nbp.rates = {("USD", d): "4.00" for d in published if d.weekday() < 5}
        for day in days:
            self.add("income", "1", "USD", day)
        self.client.get(self.index)
        self.client.get(self.index)
        # 300 days need 4 requests of at most 93 days; the second page load uses stored rates.
        self.assertEqual(len(self.nbp.calls), 4)
        response = self.client.get(self.index)
        self.assertEqual(response.context["missing_rates"], 0)

    def test_api_down_uses_latest_earlier_rate(self):
        self.nbp.error = URLError("down")
        for day, rate in ((date(2026, 1, 5), "3.50"), (date(2026, 6, 1), "3.80"), (date(2026, 12, 28), "9")):
            ExchangeRate.objects.create(currency="USD", date=day, rate_to_pln=rate)
        self.add("income", "10", "USD", FRIDAY)
        response = self.client.get(self.index)
        self.assertEqual(response.context["totals"]["income"], Decimal("38.00"))
        self.assertNotContains(response, "Totals may be incomplete")
        self.assertFalse(ExchangeRate.objects.filter(date=FRIDAY).exists())

    def test_api_down_without_any_rate(self):
        for error in (URLError("down"), TimeoutError(), HTTPError("u", 500, "x", {}, None)):
            with self.subTest(error=error):
                cache.clear()
                self.nbp.calls.clear()
                self.nbp.error = error
                Transaction.objects.all().delete()
                self.add("income", "10", "USD", FRIDAY)
                self.add("income", "100")
                response = self.client.get(self.index)
                self.assertContains(response, "Totals may be incomplete")
                self.assertContains(response, "10.00 $")
                self.assertEqual(response.context["totals"]["income"], Decimal("100"))
                self.client.get(self.index)
                self.assertEqual(len(self.nbp.calls), 1)  # no repeated waiting

    def test_todays_missing_rate_is_not_stored_as_final(self):
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        self.nbp.rates = {("USD", yesterday): "4.00"}
        self.assertEqual(Converter([("USD", today)]).rate("USD", today), Decimal("4"))
        self.assertFalse(ExchangeRate.objects.filter(date=today).exists())
        cache.clear()
        self.nbp.rates["USD", today] = "4.20"
        future = today + timedelta(days=10)
        self.assertEqual(Converter([("USD", future)]).rate("USD", future), Decimal("4.20"))


class CurrencyMigrationTests(TransactionTestCase):
    def test_existing_transactions_get_pln(self):
        def migrate(name):
            executor = MigrationExecutor(connection)
            executor.migrate([("app1", name)])
            return MigrationExecutor(connection).loader.project_state([("app1", name)]).apps

        latest = MigrationExecutor(connection).loader.graph.leaf_nodes("app1")[0][1]
        self.addCleanup(migrate, latest)
        old = migrate("0002_profile")
        user = old.get_model("auth", "User").objects.create(username="old")
        old.get_model("app1", "Profile").objects.create(user=user, currency="USD")
        old.get_model("app1", "Transaction").objects.create(user=user, title="t", amount=1)
        new = migrate(latest)
        self.assertEqual(new.get_model("app1", "Transaction").objects.get().currency, "PLN")
