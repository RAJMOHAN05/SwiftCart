# SwiftCart Phase 2 — Smart Django E-Commerce

SwiftCart is a placement-ready Django e-commerce platform with a polished,
responsive storefront, explainable recommendations, operational analytics,
customer support, PWA installation and a one-file Render deployment.

## Phase 2 features

- **AI product recommendations** — a local hybrid scoring engine combines
  browsing history, wishlist categories, order history, ratings, sales
  popularity, freshness and featured-product signals. Each recommendation
  includes an explanation; no paid external AI API is required.
- **Admin analytics dashboard** — modern SwiftCart-branded Django admin plus
  date filtering, revenue trend, order-status chart, category revenue, top
  products, average order value, customer count and low-stock alerts.
- **Sales and revenue reports** — staff-only order ledger, UPI UTR/reference
  visibility, totals and filtered CSV export.
- **PDF invoice download** — branded, access-controlled invoice generated with
  ReportLab for each order.
- **Email order confirmation** — HTML and plain-text email after a successful
  checkout, plus status-update emails.
- **Wishlist animations** — AJAX add/remove, heart animation, toast feedback
  and live wishlist count without a page reload.
- **Ratings and reviews** — one review per user, averaged product rating and a
  server-enforced delivered-purchase requirement. The review form unlocks only
  after the customer's matching order reaches `Delivered`.
- **Advanced search and filters** — keyword/category search, minimum and
  maximum price, rating, stock availability, six sorting options and
  pagination.
- **Order tracking timeline** — generated tracking ID, estimated delivery,
  persisted status events, locations and live customer notifications.
- **Live chat support** — session-backed guest/customer chat, immediate
  assistant responses, four-second update polling and a staff support inbox.
- **Real-time notifications** — 15-second notification polling, unread badge,
  order updates and support-reply alerts.
- **PWA** — root service worker, offline screen, install prompt, app manifest,
  maskable icon and shortcuts.
- **Cloud deployment** — Supabase PostgreSQL with the app hosted on Render,
  configured by `render.yaml`.
- **GitHub Actions CI** — PostgreSQL tests, migration validation and static
  build.

## Technology

- Python 3.13 and Django 6
- SQLite locally; Supabase PostgreSQL in production
- ReportLab for invoices
- Bootstrap, custom responsive CSS, vanilla JavaScript and Chart.js
- Gunicorn, WhiteNoise, Render and GitHub Actions

## Clean local setup

### Fastest start on macOS/Linux

```bash
chmod +x start_local.sh
./start_local.sh
```

The launcher creates `.venv` when needed, installs dependencies, applies
migrations, loads demo products and starts the local server.

### Manual setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_store
python manage.py createsuperuser
python manage.py runserver
```

Open:

- Store: `http://127.0.0.1:8000/`
- Admin: `http://127.0.0.1:8000/admin/`
- Customer dashboard: `http://127.0.0.1:8000/accounts/dashboard/`
- Staff analytics: `http://127.0.0.1:8000/accounts/seller/`
- Sales report: `http://127.0.0.1:8000/accounts/seller/reports/`
- Support inbox: `http://127.0.0.1:8000/support/inbox/`
- Health check: `http://127.0.0.1:8000/health/`

Demo coupon: `RAJ10`

The seed command is idempotent and can safely be run again.

See `VERIFICATION.md` for the feature-by-feature test matrix and latest results.

### If an older design is still visible

Version 6 automatically replaces old SwiftCart service-worker caches and uses
versioned CSS/JavaScript URLs. Open the site once and refresh after the automatic
reload. If Chrome still shows an old tab, close that tab and reopen
`http://127.0.0.1:8000/`.

## Email setup

Local development uses Django's console email backend, so confirmation emails
appear in the terminal. To send real emails, copy `.env.example` to `.env`,
replace the SMTP values, then load them before starting Django:

```bash
set -a
source .env
set +a
python manage.py runserver
```

Never commit real credentials.

For Gmail, an app password is required when two-factor authentication is
enabled. A normal account password should not be used.

## Login with Google

The login and register pages show a "Continue with Google" button once Google
OAuth credentials are set (via django-allauth).

1. In [Google Cloud Console](https://console.cloud.google.com/), configure the
   OAuth consent screen, then create an **OAuth client ID** of type
   **Web application**.
2. Add this **Authorized redirect URI**:
   `http://127.0.0.1:8000/accounts/google/login/callback/`
   (add your production domain's equivalent when deploying).
3. Put the credentials in `.env` (Django reads this file automatically on
   startup; real environment variables take priority):

```bash
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
```

A first Google login creates a SwiftCart user with the Google account's email.
Open the site at `127.0.0.1` (not `localhost`) so the redirect URI matches.

## Tests and release checks

```bash
python manage.py makemigrations --check --dry-run
python manage.py check
python manage.py test
python manage.py collectstatic --noinput
```

The included suite covers catalogue filters, recommendations, AJAX wishlist,
cart/coupon behaviour, checkout email, tracking events, private PDF invoices,
real-time order notifications, admin reporting and customer support chat.

## Deploy with Supabase and Render

Supabase hosts the PostgreSQL database and Render runs the Django app.

1. Create a [Supabase](https://supabase.com/) project in the Southeast Asia
   (Singapore) region. Click **Connect** and copy the **Session pooler** string.
   The direct connection is IPv6-only by default, so use the pooler.
2. On [Render](https://render.com/), choose **New > Blueprint** and select this
   repository. Render reads `render.yaml` and asks for `DATABASE_URL`, plus the
   optional Google login credentials. Each deploy runs `build.sh`, which applies
   migrations.
3. In Render's **Environment** tab, add `DJANGO_SUPERUSER_EMAIL` and
   `DJANGO_SUPERUSER_PASSWORD`. On deploy, `build.sh` runs
   `prepare_live_site`, which loads the demo store when the database is empty
   and creates that admin once. Nothing needs to run on your computer, and later
   deploys never overwrite products you edit in the admin.
4. For Google login, add
   `https://YOUR-SITE.onrender.com/accounts/google/login/callback/` as an
   authorized redirect URI.

On Render's free plan the site sleeps after 15 minutes without traffic and the
next visit takes about a minute. It also blocks SMTP ports, so emails need a
paid plan or an email service with an HTTP API. No secret or account credential
is included in this repository.

## Important payment note

The checkout contains Cash on Delivery and a demo UPI workflow. A real payment
gateway requires a merchant account, server-side signature verification and
webhooks before it can be used for production payments. Never treat a
client-entered UPI reference as verified payment.
