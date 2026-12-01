"""Idempotent demo setup: users from EVAL_* env vars, the shuttle, and sample history.

Safe to run any number of times:
- users are update_or_create'd by username (never duplicated),
- the shuttle is get_or_create'd,
- sample pallets are only created when the pallet table is empty, so real
  data is never touched.
"""

import os
import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from warehouse.layout import STORAGE_CODES
from warehouse.models import Pallet, Shuttle

DEMO_ACCOUNTS = [
    ("EVAL_ADMIN", User.Role.ADMIN),
    ("EVAL_AUDITOR", User.Role.AUDITOR),
    ("EVAL_TECHNICIAN", User.Role.TECHNICIAN),
]

PRODUCTS = [
    "Bottled Water 500ml",
    "Canned Tomatoes",
    "Rice 5kg Bags",
    "Paper Towels",
    "Laundry Detergent",
    "Olive Oil 1L",
    "Breakfast Cereal",
    "Dish Soap",
    "Coffee Beans 1kg",
    "Pasta 500g",
    "Toilet Paper 12-pack",
    "Orange Juice 1L",
]

SAMPLE_PALLETS = 22  # pallet records spread over the last 7 days
STAY_IN_STOCK = 10  # of those, how many are still on the floor now; the rest were unloaded


class Command(BaseCommand):
    help = "Create/update demo users from EVAL_* env vars, the shuttle, and sample history."

    def handle(self, *args, **options):
        self.check_env()
        with transaction.atomic():
            users = self.seed_users()
            self.seed_shuttle()
            created = self.seed_pallets(users)
        in_stock = Pallet.objects.filter(status=Pallet.Status.IN_STOCK).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"seed_demo: {len(users)} demo users ready, {User.objects.count()} users total, "
                f"{created} sample pallets created, {Pallet.objects.count()} pallet records "
                f"({in_stock} in stock), {Shuttle.objects.count()} shuttle(s)."
            )
        )

    def check_env(self) -> None:
        names = [f"{prefix}_{part}" for prefix, _ in DEMO_ACCOUNTS for part in ("USERNAME", "PASSWORD")]
        missing = [name for name in names if not os.getenv(name)]
        if missing:
            # Only names, never values.
            raise CommandError(f"Missing environment variables: {', '.join(missing)}")

    def seed_users(self) -> dict[str, User]:
        users = {}
        for prefix, role in DEMO_ACCOUNTS:
            user, _ = User.objects.update_or_create(
                username=os.environ[f"{prefix}_USERNAME"],
                defaults={"role": role, "is_active": True},
            )
            user.set_password(os.environ[f"{prefix}_PASSWORD"])
            user.save()
            users[role] = user
        return users

    def seed_shuttle(self) -> None:
        Shuttle.objects.get_or_create(identifier="SH-01", defaults={"status": "IDLE", "battery_percent": 87})

    def seed_pallets(self, users: dict[str, User]) -> int:
        if Pallet.objects.exists():
            return 0  # never touch real data

        rng = random.Random(2026)  # fixed seed -> same pattern relative to "now"
        now = timezone.now()
        operators = [users[User.Role.TECHNICIAN], users[User.Role.ADMIN]]
        # When each location next becomes free. Pallets are created in time
        # order, so a location is reused only after its previous pallet left.
        free_from = {code: now - timedelta(days=8) for code in STORAGE_CODES}

        loads = sorted(now - timedelta(minutes=rng.randint(30, 7 * 24 * 60)) for _ in range(SAMPLE_PALLETS))
        stays = set(rng.sample(range(SAMPLE_PALLETS), STAY_IN_STOCK))  # which pallets are still here
        created = 0
        for i, loaded_at in enumerate(loads):
            candidates = [code for code, t in free_from.items() if t <= loaded_at]
            location = rng.choice(candidates)
            unloaded_at = None
            if i not in stays:
                # Leave after 2-48 hours, but always before now.
                stay = timedelta(hours=rng.randint(2, 48))
                unloaded_at = min(loaded_at + stay, loaded_at + (now - loaded_at) * 0.9)
            free_from[location] = unloaded_at or now + timedelta(days=365)

            Pallet.objects.create(
                pallet_number=f"P-{1000 + i}",
                barcode=f"400{rng.randint(1000000000, 9999999999)}",
                product_name=rng.choice(PRODUCTS),
                quantity=rng.randint(10, 500),
                location=location,
                status=Pallet.Status.UNLOADED if unloaded_at else Pallet.Status.IN_STOCK,
                loaded_at=loaded_at,
                loaded_by=rng.choice(operators),
                unloaded_at=unloaded_at,
                unloaded_by=rng.choice(operators) if unloaded_at else None,
            )
            created += 1
        return created
