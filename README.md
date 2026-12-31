# Finance Tracker

A personal finance tracker built with Django. Track income and expenses in several currencies — totals and charts are converted into your main currency using official exchange rates from the National Bank of Poland.



https://github.com/user-attachments/assets/1c2f654a-ac86-4cba-86b7-222826973c8e



## Features

- **Dashboard** — balance, income and expenses, a chart for the last 30 days, 12 months or any chosen month
- **Multi-currency** — each transaction keeps its own currency (PLN, USD, EUR, UAH); totals are converted into the user's main currency
- **Exchange rates from the NBP API** — rate on the transaction date, previous business day on weekends and holidays, rates cached in the database, graceful fallback when the API is unavailable
- **Transactions** — add, edit and delete; filter by day on the dashboard
- **All transactions page** — pagination, filters by type, category, currency and date range, search by title
- **Profile** — nickname and main currency
- **Authentication** — sign up and sign in by email; users only see their own data
- **Server-side SVG chart** — no JavaScript chart libraries
- **Tests** — the NBP API is mocked, so tests never make real network calls

## Screenshots

**Dashboard** — totals, chart for the last 12 months and the add-transaction form

![Dashboard](docs/screenshots/dashboard.png)

| All transactions with filters | Each transaction keeps its own currency |
|---|---|
| ![All transactions](docs/screenshots/transactions.png) | ![Multi-currency transactions](docs/screenshots/currency.png) |

| Choosing the main currency | Totals and the 12-month chart converted into euros |
|---|---|
| ![Profile](docs/screenshots/profile.png) | ![Dashboard in EUR](docs/screenshots/dashboard-eur.png) |

| Edit transaction | Sign in | Sign up |
|---|---|---|
| ![Edit transaction](docs/screenshots/edit.png) | ![Sign in](docs/screenshots/signin.png) | ![Sign up](docs/screenshots/signup.png) |

## Tech stack

Python 3.12+, Django 6.1, SQLite, HTML, CSS, a little vanilla JavaScript, NBP Web API

## Run locally

```bash
git clone https://github.com/GKuznec/Fintracker.git
cd Fintracker
python3 -m venv .venv
source .venv/bin/activate
pip install -r solution/requirements.txt

cd solution
cp .env.example .env          # then set DJANGO_SECRET_KEY in .env
python manage.py migrate
python manage.py seed_demo    # optional: demo account with sample data
python manage.py runserver
```

Open http://127.0.0.1:8000/app1/ and sign in with **demo@example.com / demo12345**.

To generate a secret key:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

## Run tests

```bash
cd solution
python manage.py test app1
```

## What I learned

- Storing money in `Decimal`, not `float`, to avoid rounding errors
- Converting each transaction at the exchange rate for its own date before adding up totals
- Working with an external API: timeouts, caching results, handling errors and the API's limits (max 93 days per request)
- Mocking an external API in tests
- Drawing a chart as SVG on the server by calculating coordinates myself
- Keeping secrets out of the code with environment variables
