"""Initialize MongoDB collections, $jsonSchema validators, indexes, and default categories."""
from django.core.management.base import BaseCommand

from core.db import ensure_db_schema_and_indexes, get_client
from core.seed import ensure_default_categories
from django.conf import settings


class Command(BaseCommand):
    help = "Initialize ExpenseIQ MongoDB collections, schema validators, indexes, and default categories."

    def handle(self, *args, **options):
        db = get_client()[settings.MONGO_DB_NAME]
        ensure_db_schema_and_indexes(db)
        inserted = ensure_default_categories(db)
        self.stdout.write(
            self.style.SUCCESS(
                f"MongoDB '{settings.MONGO_DB_NAME}' initialized with schema validation, "
                f"indexes, and {inserted} newly seeded default categories."
            )
        )
