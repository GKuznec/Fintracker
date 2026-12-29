"""Exchange rates from the National Bank of Poland (NBP) and currency conversion."""
import json
import ssl
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from django.core.cache import cache
from django.utils import timezone

from .models import Currency, ExchangeRate

API_URL = "https://api.nbp.pl/api/exchangerates/rates/A/{code}/{start}/{end}/?format=json"
TIMEOUT = 5
MAX_STEP_BACK = 7
MAX_RANGE = 367
FIRST_DATE = date(2002, 1, 2)
API_DOWN_KEY = "nbp-api-down"
API_DOWN_PAUSE = 60
NO_RATE_PAUSE = 30 * 60

SYSTEM_CA_FILE = Path("/etc/ssl/cert.pem")

CENT = Decimal("0.01")


class RatesUnavailable(Exception):
    pass


def ssl_context():
    context = ssl.create_default_context()
    default_paths = ssl.get_default_verify_paths()
    if not (default_paths.cafile or default_paths.capath) and SYSTEM_CA_FILE.exists():
        context.load_verify_locations(SYSTEM_CA_FILE)
    return context


def fetch_rates(code, start, end):
    url = API_URL.format(code=code, start=start.isoformat(), end=end.isoformat())
    try:
        with urlopen(url, timeout=TIMEOUT, context=ssl_context()) as response:
            data = json.load(response, parse_float=Decimal, parse_int=Decimal)
        return {date.fromisoformat(row["effectiveDate"]): row["mid"] for row in data["rates"]}
    except HTTPError as error:
        if error.code == 404:
            return {}
        raise RatesUnavailable(str(error)) from error
    except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
        raise RatesUnavailable(str(error)) from error


def rate_date(day):
    return min(day, timezone.localdate())


def no_rate_key(code, day):
    return f"nbp-no-rate-{code}-{day.isoformat()}"


def split_into_ranges(days):
    groups = []
    for day in sorted(days):
        if groups and (day - groups[-1][0]).days + MAX_STEP_BACK < MAX_RANGE:
            groups[-1].append(day)
        else:
            groups.append([day])
    return groups


def fetch_and_store(code, days):
    start = max(days[0] - timedelta(days=MAX_STEP_BACK), FIRST_DATE)
    published = fetch_rates(code, start, days[-1])
    to_store = dict(published)
    today = timezone.localdate()

    for day in days:
        if day in published:
            continue
        candidates = (day - timedelta(days=n) for n in range(1, MAX_STEP_BACK + 1))
        previous = next((d for d in candidates if d in published), None)
        if previous and day < today:
            to_store[day] = published[previous]
        else:
            cache.set(no_rate_key(code, day), True, NO_RATE_PAUSE)

    ExchangeRate.objects.bulk_create(
        [ExchangeRate(currency=code, date=d, rate_to_pln=rate) for d, rate in to_store.items()],
        ignore_conflicts=True,
    )


class Converter:
    """Converts amounts using stored rates, after fetching the missing ones once."""

    def __init__(self, needed):
        """needed: iterable of (currency code, date) pairs."""
        self.needed = {(code, rate_date(day)) for code, day in needed if code != Currency.PLN}
        self.stored = {}
        if self.needed:
            self._load()
            if self._fetch_missing():
                self._load()

    @classmethod
    def for_transactions(cls, transactions, main):
        return cls(
            (code, t.date)
            for t in transactions if t.currency != main
            for code in (t.currency, main)
        )

    def _load(self):
        self.stored = defaultdict(list)
        rows = ExchangeRate.objects.filter(currency__in={code for code, _ in self.needed})
        for code, day, rate in rows.order_by("date").values_list("currency", "date", "rate_to_pln"):
            self.stored[code].append((day, rate))

    def _fetch_missing(self):
        """Return True if the API was called successfully at least once."""
        have = {(code, day) for code, rows in self.stored.items() for day, _ in rows}
        missing = defaultdict(list)
        for code, day in self.needed - have:
            if day >= FIRST_DATE and not cache.get(no_rate_key(code, day)):
                missing[code].append(day)

        fetched = False
        if not missing or cache.get(API_DOWN_KEY):
            return fetched
        try:
            for code, days in missing.items():
                for group in split_into_ranges(days):
                    fetch_and_store(code, group)
                    fetched = True
        except RatesUnavailable:
            cache.set(API_DOWN_KEY, True, API_DOWN_PAUSE)
        return fetched

    def rate(self, code, day):
        """PLN per unit on that day, else the latest stored earlier rate, else None."""
        if code == Currency.PLN:
            return Decimal("1")
        rows = self.stored.get(code, [])
        index = bisect_right(rows, rate_date(day), key=lambda row: row[0])
        return rows[index - 1][1] if index else None

    def convert(self, amount, source, target, day):
        """Return the amount in the target currency, rounded to 0.01, or None without a rate."""
        if source == target:
            return amount
        source_rate, target_rate = self.rate(source, day), self.rate(target, day)
        if source_rate is None or target_rate is None:
            return None
        return (amount * source_rate / target_rate).quantize(CENT, rounding=ROUND_HALF_UP)


def add_converted_amounts(transactions, main):
    """Set `converted` on each transaction: its amount in the main currency, or None."""
    converter = Converter.for_transactions(transactions, main)
    for t in transactions:
        t.converted = converter.convert(t.amount, t.currency, main, t.date)
