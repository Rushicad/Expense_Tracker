# ExpenseIQ – Smart Expense Tracker & Analyzer

A full-stack personal finance management and analytics platform built with **Python 3**, **Django**, **Django REST Framework**, **MongoDB (PyMongo)**, **Bootstrap 5**, **Chart.js**, **Pandas**, **OpenPyXL**, and **ReportLab**.

---

## Key Features

- **Authentication & Role-Based Security**:
  - Registration, Login (by email or username), CSRF-protected Logout
  - Secure password hashing (`Argon2` / `PBKDF2`)
  - Single-use SHA-256 token Forgot Password & Password Reset flow (30-min TTL)
  - Profile management, currency preference (`USD`, `INR`, `EUR`, `GBP`), password change, and active MongoDB session revocation
  - Strict User vs Admin role separation (`@login_required_mongo`, `@admin_required`, DRF `IsAuthenticatedMongo`)
  - Complete multi-tenant data isolation: every transaction, category, budget, savings goal, chart, and report is strictly scoped to the authenticated user's `ObjectId`
- **Financial Dashboard**:
  - 6 Core KPI Cards: **Total Income**, **Total Expenses**, **Current Balance**, **Monthly Savings**, **Monthly Budget**, **Remaining Budget**
  - 4 Spending Period Cards: **Today's Spending**, **This Week's Spending**, **This Month's Spending**, **Last Month's Spending** (with MoM % delta)
  - Interactive **Chart.js** visualizations: Cashflow Trend with live Daily/Weekly/Monthly/Yearly switcher, Highest Spending Categories Doughnut, and Monthly Burn Rate vs Budget Pace
- **Transactions, Categories, Budgets & Savings**:
  - Full Transaction CRUD + bulk delete + multi-criteria filtering (Type, Category, Payment Method, Quick Range, Date Range, Amount Range, Search, Sort, Pagination)
  - Built-in System Categories + user Custom Categories
  - Monthly Overall & Category Budgets with alert thresholds and 1-click previous-month rollover
  - Savings Goals tracker with live contributions and completion status
- **Spending Pattern Analyzer**:
  - Current vs Previous Month comparisons, category-by-category variance, day-of-week spending habits, and payment channel breakdown
- **Reports & Exports**:
  - Pandas-aggregated previews in-app
  - Styled multi-sheet **Excel (`.xlsx`)** export via **OpenPyXL**
  - Formatted **PDF (`.pdf`)** statement via **ReportLab**
  - **CSV** export via **Pandas**
- **Light Mode & Deep-Navy Dark Mode**:
  - Instant topbar theme toggle (Sun/Moon icons) across all User, Auth, and Admin pages
  - Zero-flash initial theme rendering, `localStorage` persistence, MongoDB `user_settings` synchronization on login/toggle, and live Chart.js palette re-rendering
  - In-app notifications bell backed by MongoDB `notifications` collection
- **SaaS Admin Control Center (`/admin-dashboard/`)**:
  - Role-protected Admin Overview with 8 real-time MongoDB KPI cards, 7 interactive charts, and date-range filters (`Today`, `Last 7 Days`, `Last 30 Days`, `Current Month`, `Previous Month`, `Current Year`, `Custom`)
  - Users Management with search, registration date & status filters, sorting, pagination, activate/suspend/role actions, and user financial summaries
  - Audit-logged Individual User Financial Analytics (`/admin-dashboard/users/<id>/analytics/`) with 5 charts and date filters
  - Global Expense Analytics (including Top 10 Users by Spending) & Global Income Analytics
  - Read-only Admin Transactions Overview with restricted, audit-logged correction notice workflow
  - 7 Admin Report types (`All Users`, `Monthly Expenses`, `Monthly Income`, `Category Expenses`, `User Summary`, `Registrations`, `Transactions`) exportable in **PDF**, **Excel**, and **CSV**
  - Activity Logs (`activity_logs`), active sessions monitor, and System Settings (`user_settings`)

---

## MongoDB Collections & Compass Compatibility

Database: `expenseiq` (configured via `MONGO_DB_NAME` in `.env`)

Collections with strict `$jsonSchema` validation and indexes:
- `users`
- `categories`
- `transactions`
- `budgets`
- `savings_goals`
- `user_settings`
- `notifications`
- `activity_logs` (and mirrored `audit_logs`)
- `sessions` (with TTL index on `expire_date`)
- `password_resets` (with TTL index on `expires_at`)

---

## Quick Start (Django Commands)

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
2. **Ensure MongoDB is running** on `mongodb://localhost:27017` (configured in `.env`).
3. **Initialize MongoDB schema validators, indexes, and default categories**:
   ```bash
   python manage.py init_db
   ```
4. **Seed demo accounts and sample financial records**:
   ```bash
   python manage.py seed_data
   ```
5. **Run the Django development server**:
   ```bash
   python manage.py runserver
   ```
6. Open `http://127.0.0.1:8000` in your browser.

### Demo Credentials (created by `seed_data`)
- **Standard User**: `alex@expenseiq.local` / `User@12345`
- **Second User (INR)**: `priya@expenseiq.local` / `User@12345`
- **Administrator**: `admin@expenseiq.local` / `Admin@12345`

---

## Running Automated Tests

```bash
pytest
```
Tests automatically target the isolated `expenseiq_test` MongoDB database so your live `expenseiq` database stays untouched.
