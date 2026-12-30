"""Seed realistic demo Admin/User accounts, transactions, budgets, and savings goals."""
from django.core.management.base import BaseCommand

from core.seed import seed_demo_data


class Command(BaseCommand):
    help = "Seed demo users, admin account, sample transactions, budgets, and savings goals."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Reset demo user transactions, budgets, and goals before re-seeding.",
        )

    def handle(self, *args, **options):
        stats = seed_demo_data(force_transactions=options["reset"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: admins_created={stats['admin_created']}, "
                f"users_created={stats['users_created']}, "
                f"transactions_created={stats['transactions_created']}."
            )
        )
        self.stdout.write("Demo Login -> User: alex@expenseiq.local / User@12345")
        self.stdout.write("Demo Login -> Admin: admin@expenseiq.local / Admin@12345")
