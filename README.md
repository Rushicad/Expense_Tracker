# ExpenseIQ — Smart Expense Tracker & Analyzer

ExpenseIQ is a full-stack personal finance management and analytics application built with **Python, Django, MongoDB, and JavaScript**. It helps users record income and expenses, organize transactions, set budgets, track savings goals, understand spending patterns, and export financial reports.

> **Project status:** This repository contains a working project codebase and automated tests. Individual features and browser workflows should be verified in the local environment before production use.

---

## Table of Contents

- [Features](#features)
- [Technology Stack](#technology-stack)
- [How Data Is Stored](#how-data-is-stored)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Installation and Setup](#installation-and-setup)
- [Environment Configuration](#environment-configuration)
- [Initialize the Database](#initialize-the-database)
- [Run the Application](#run-the-application)
- [Demo Data](#demo-data)
- [Run Tests](#run-tests)
- [Troubleshooting](#troubleshooting)
- [Security Notes](#security-notes)
- [Contributing](#contributing)
- [License](#license)

---

## Features

### User Accounts and Security
- User registration and login using email or username.
- Password hashing using Django password hashers.
- Forgot-password and password-reset flow.
- User profile and currency preferences.
- User and administrator role separation.
- MongoDB-backed sessions and user-specific data isolation.

### Personal Finance Dashboard
- Income, expenses, balance, savings, and budget overview.
- Spending summaries for different time periods.
- Interactive Chart.js cashflow trend chart.
- Category-wise spending chart.
- Monthly burn-rate and budget-pace visualization.
- Daily, weekly, monthly, and yearly chart periods.

### Transactions, Categories, Budgets, and Goals
- Add, view, update, and delete income and expense transactions.
- Filter and search transactions.
- Built-in and custom categories.
- Monthly overall and category budgets.
- Budget alert thresholds and previous-month rollover.
- Savings goals with contribution and completion tracking.

### Analytics and Reports
- Compare current and previous month spending.
- Review category-wise spending differences.
- Analyze spending by weekday and payment method.
- Export financial information to CSV, Excel, and PDF.

### Theme and Notifications
- Light and dark themes.
- User theme preference synchronization.
- In-app notifications.

### Administrator Dashboard
- Administrator overview and financial statistics.
- User management and account status actions.
- Global income and expense analytics.
- Audit and activity logs.
- Administrative report exports.
- System settings.

---

## Technology Stack

| Area | Technology |
|---|---|
| Programming language | Python |
| Backend framework | Django |
| API support | Django REST Framework |
| Main application database | MongoDB |
| MongoDB driver | PyMongo |
| Frontend | HTML, CSS, JavaScript |
| UI framework | Bootstrap 5 |
| Icons | Bootstrap Icons |
| Charts | Chart.js |
| Data processing | Pandas |
| Excel exports | OpenPyXL |
| PDF exports | ReportLab |
| Environment variables | python-dotenv |
| Automated tests | pytest, pytest-django |

---

## How Data Is Stored

ExpenseIQ uses **MongoDB as its primary application database**. The application connects through PyMongo and uses collections such as:

- `users`
- `categories`
- `transactions`
- `budgets`
- `savings_goals`
- `user_settings`
- `notifications`
- `activity_logs`
- `audit_logs`
- `sessions`
- `password_resets`

The project configures MongoDB schema validation and indexes in its database initialization command.

Django also has a small SQLite configuration for framework internals. It is not the primary store for ExpenseIQ financial records.

---

## Project Structure

```text
Expannce_tracker/
│
├── apps/
│   ├── accounts/          # Registration, login, profile and account services
│   ├── finance/           # Transactions, budgets, categories and analytics
│   ├── reports/           # Financial report generation and exports
│   └── admin_panel/       # Administrator dashboard and management
│
├── core/
│   ├── management/
│   │   └── commands/      # init_db and seed_data commands
│   ├── db.py              # MongoDB connection, validators and indexes
│   ├── middleware.py      # Application middleware
│   ├── permissions.py     # Authentication and access permissions
│   └── session_backend.py # MongoDB-backed session support
│
├── expenseiq/
│   ├── settings.py        # Django and MongoDB configuration
│   ├── urls.py            # Root URL configuration
│   ├── asgi.py
│   └── wsgi.py
│
├── static/
│   ├── css/               # Application styles
│   └── js/                # Dashboard, analytics, theme and app scripts
│
├── templates/             # Django HTML templates
├── tests/                 # Automated test suite
├── .env.example           # Sample local environment configuration
├── manage.py
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## Requirements

Install these before setting up the project:

1. **Python 3.12** (recommended for this project).
2. **Git**.
3. **MongoDB Community Server** running locally, or access to a MongoDB instance.
4. A terminal such as PowerShell (Windows), Terminal (macOS), or a Linux shell.
5. Internet access to install Python packages.

Optional: MongoDB Compass can be used to view the database and collections through a graphical interface.

Useful official websites:

- Python: https://www.python.org/downloads/
- Git: https://git-scm.com/downloads
- MongoDB Community Server: https://www.mongodb.com/try/download/community
- MongoDB Compass: https://www.mongodb.com/try/download/compass

---

## Installation and Setup

The following commands use **Windows PowerShell**. If you use macOS or Linux, see the alternative activation command below.

### 1. Clone the repository

Open PowerShell and move to the folder where you want to keep the project. Then run:

```powershell
git clone https://github.com/Rushicad/Expense_Tracker.git
cd Expense_Tracker
```

If the repository's default branch or folder name differs, use the branch and folder shown by GitHub.

### 2. Create a virtual environment

```powershell
py -3.12 -m venv .venv
```

A virtual environment keeps this project's Python packages separate from other Python projects on your computer.

### 3. Activate the virtual environment

```powershell
.\.venv\Scripts\Activate.ps1
```

When activation succeeds, `(.venv)` should appear at the beginning of the PowerShell prompt.

If PowerShell blocks activation, you can use the following command for the current terminal session and then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux activation:**

```bash
source .venv/bin/activate
```

### 4. Upgrade pip and install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Create your local environment file

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Open `.env` in a text editor and review the values. Follow the [Environment Configuration](#environment-configuration) section below.

Do not upload your real `.env` file to GitHub.

### 6. Start MongoDB

Make sure your MongoDB Community Server is running and accessible at the URI configured in `.env`.

The default local URI used by the example configuration is:

```text
mongodb://localhost:27017
```

If you installed MongoDB as a Windows service, it may start automatically. Otherwise, start the MongoDB service using the method configured during installation.

You can optionally open MongoDB Compass and connect using the same URI to confirm that the server is reachable.

---

## Environment Configuration

The `.env.example` file contains the configuration keys used by the project. The local `.env` file should be created from that example.

Example development configuration:

```dotenv
DJANGO_SECRET_KEY=replace-this-with-a-new-local-secret-key
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost

MONGO_URI=mongodb://localhost:27017
MONGO_DB_NAME=expenseiq

APP_TIMEZONE=Asia/Kolkata

EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=noreply@expenseiq.local
EMAIL_HOST=
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=True
```

### Configuration reference

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Secret key used by Django. Use a unique private value. |
| `DJANGO_DEBUG` | Enables or disables Django debug mode. Keep `True` only for local development. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames allowed by Django. |
| `MONGO_URI` | MongoDB connection URI. |
| `MONGO_DB_NAME` | Main application database name. |
| `APP_TIMEZONE` | Application timezone. |
| `EMAIL_BACKEND` | Email backend. The console backend prints emails in the terminal during development. |
| `DEFAULT_FROM_EMAIL` | Default sender address. |
| `EMAIL_HOST`, `EMAIL_PORT` | SMTP server settings, if SMTP is configured. |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP credentials, if required. |
| `EMAIL_USE_TLS` | Enables SMTP TLS when using an SMTP backend. |

For local development, the console email backend is the default. Password-reset emails are therefore printed in the server terminal rather than sent to a real inbox.

For a public deployment, set a strong private Django secret key, set `DJANGO_DEBUG=False`, configure the correct allowed hosts, and use secure email credentials. Never commit secrets to source control.

---

## Initialize the Database

With the virtual environment activated and MongoDB running, execute:

```powershell
python manage.py check
python manage.py init_db
```

The `init_db` management command initializes the application's MongoDB collections, schema validators, indexes, and default categories.

If the command reports a MongoDB connection error, confirm that MongoDB is running and that `MONGO_URI` in `.env` is correct.

---

## Run the Application

Start the Django development server:

```powershell
python manage.py runserver
```

Open the following address in your browser:

```text
http://127.0.0.1:8000/
```

To stop the development server, press `Ctrl + C` in the terminal.

---

## Demo Data

To create sample users and sample financial records, run:

```powershell
python manage.py seed_data
```

The seed command in this project defines the following local demo accounts:

| Role | Email | Password |
|---|---|---|
| Standard user | `alex@expenseiq.local` | `User@12345` |
| Second user | `priya@expenseiq.local` | `User@12345` |
| Administrator | `admin@expenseiq.local` | `Admin@12345` |

These credentials are for local demonstration only. Do not use them in a public or production deployment. Change or remove demo accounts before exposing an instance to other users.

---

## Run Tests

Make sure MongoDB is running, dependencies are installed, and the virtual environment is activated.

Run the automated test suite:

```powershell
pytest
```

The project configures tests to use a separate MongoDB database named `expenseiq_test` by default, so test data is isolated from the normal `expenseiq` database.

Do not manually point the test database setting at a database containing important personal data.

---

## Troubleshooting

### `python` or `py` is not recognized

Install Python and enable the option to add Python to PATH during installation. Reopen PowerShell and check:

```powershell
py --version
python --version
```

### `No module named ...`

Activate the virtual environment and install the requirements again:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### MongoDB connection refused

- Confirm that MongoDB Community Server is installed and running.
- Check the `MONGO_URI` value in `.env`.
- Confirm that the MongoDB server is listening on the configured port.
- If using a remote database, verify its network and authentication settings.

### Environment values do not seem to load

- Confirm that the file is named `.env`, not `.env.txt`.
- Keep `.env` in the same directory as `manage.py`.
- Compare variable names with `.env.example`.
- Restart the Django server after changing environment values.

### Port 8000 is already in use

Run the development server on another port:

```powershell
python manage.py runserver 8001
```

Then open `http://127.0.0.1:8001/`.

### Static files or styles look outdated

Hard-refresh the browser using `Ctrl + Shift + R`. Also confirm that the Django server is running and that the browser console does not show missing static-file errors.

---

## Security Notes

- Never commit `.env`, database credentials, API keys, private keys, or real user data.
- Keep `.env.example` free of real credentials.
- Do not use the demo passwords outside local development.
- Use `DJANGO_DEBUG=False` and a strong secret key for deployment.
- Configure allowed hosts and email credentials for the environment where the application is deployed.
- Do not expose a development server directly to the public internet.

---

## Contributing

Contributions and suggestions are welcome.

1. Fork the repository.
2. Create a branch for your change.
3. Make and test your changes.
4. Commit your work with a clear message.
5. Open a pull request describing the change.

Please avoid committing environment files, local databases, virtual environments, or generated cache files.

---

## License

No license file is currently specified in this repository. Unless a license is added by the repository owner, the project should be treated as having **all rights reserved**. Contact the repository owner before redistributing or reusing the code.

---

**Built with Python, Django, MongoDB, and a focus on practical personal finance management.**
