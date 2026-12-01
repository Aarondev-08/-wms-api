"""Warehouse business rules. Views validate input, call these, and serialize the result."""

from datetime import datetime, time, timedelta, timezone as dt_timezone

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError

from accounts.models import User

from .layout import STORAGE_CODES, TOTAL_STORAGE, TRANSFER_POINT
from .models import Pallet


class ConflictError(APIException):
    """The request is valid but the warehouse state doesn't allow it (HTTP 409)."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Conflict with the current warehouse state."
    default_code = "conflict"


def in_stock() -> QuerySet[Pallet]:
    return Pallet.objects.filter(status=Pallet.Status.IN_STOCK)


def load_pallet(user: User, data: dict) -> Pallet:
    """Palletize at A1 and move to `destination`. `data` is already field-validated."""
    destination = data["destination"]

    # Friendly pre-checks so the common conflicts get a specific message.
    current = in_stock()
    if current.filter(location=destination).exists():
        raise ConflictError(f"Location {destination} is already occupied.")
    if current.filter(pallet_number=data["pallet_number"]).exists():
        raise ConflictError(f"Pallet {data['pallet_number']} is already in stock.")
    if current.filter(barcode=data["barcode"]).exists():
        raise ConflictError(f"Barcode {data['barcode']} is already in stock.")

    # A concurrent request can still slip in between the checks and the insert.
    # The partial unique constraints catch that; we report it as the same 409.
    try:
        with transaction.atomic():
            return Pallet.objects.create(
                pallet_number=data["pallet_number"],
                barcode=data["barcode"],
                product_name=data["product_name"],
                quantity=data["quantity"],
                location=destination,
                loaded_at=timezone.now(),
                loaded_by=user,
            )
    except IntegrityError:
        raise ConflictError("That location, pallet number or barcode was just taken by another operation.")


def unload_location(user: User, code: str) -> Pallet:
    """Return the pallet at `code` to A1 and remove it from stock."""
    if code == TRANSFER_POINT:
        raise ValidationError({"location": ["A1 is the transfer point and never holds a pallet."]})
    if code not in STORAGE_CODES:
        raise ValidationError({"location": [f"{code} is not a storage location."]})

    # Conditional UPDATE ... WHERE status='IN_STOCK' is atomic on SQLite and
    # Postgres: if two technicians race, exactly one changes a row.
    pallet = in_stock().filter(location=code).first()
    if pallet is None:
        raise ConflictError(f"Location {code} is already empty.")
    changed = Pallet.objects.filter(pk=pallet.pk, status=Pallet.Status.IN_STOCK).update(
        status=Pallet.Status.UNLOADED, unloaded_at=timezone.now(), unloaded_by=user
    )
    if changed == 0:
        raise ConflictError(f"Location {code} is already empty.")
    pallet.refresh_from_db()
    return pallet


def current_counts() -> dict:
    occupied = in_stock().count()
    return {
        "total": TOTAL_STORAGE,
        "occupied": occupied,
        "free": TOTAL_STORAGE - occupied,
        "occupancy_percent": round(occupied * 100 / TOTAL_STORAGE, 1),
    }


def occupied_at(moment: datetime) -> int:
    """How many pallets were on the floor at `moment`, derived from timestamps."""
    return Pallet.objects.filter(
        Q(loaded_at__lte=moment) & (Q(unloaded_at__isnull=True) | Q(unloaded_at__gt=moment))
    ).count()


def occupancy_history(days: int = 7) -> list[dict]:
    """End-of-day stock level for each of the last `days` UTC days; today uses now.

    Nothing is stored: every value comes from loaded_at/unloaded_at, so today's
    bar always equals the live map.
    """
    now = timezone.now()
    today = now.astimezone(dt_timezone.utc).date()
    history = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        if day == today:
            cutoff = now
        else:
            cutoff = datetime.combine(day, time.max, tzinfo=dt_timezone.utc)
        occupied = occupied_at(cutoff)
        history.append({"date": day.isoformat(), "occupied": occupied, "free": TOTAL_STORAGE - occupied})
    return history


def recent_activity(limit: int = 20) -> list[dict]:
    """The latest load and unload events, newest first."""
    # Take the newest `limit` of each kind, merge, and keep the newest `limit` overall.
    pallets = Pallet.objects.select_related("loaded_by", "unloaded_by").order_by("-loaded_at")[:limit]
    unloads = (
        Pallet.objects.filter(unloaded_at__isnull=False)
        .select_related("loaded_by", "unloaded_by")
        .order_by("-unloaded_at")[:limit]
    )
    events = [
        {"type": "LOAD", "at": p.loaded_at, "user": p.loaded_by.username, "pallet": p} for p in pallets
    ]
    events += [
        {"type": "UNLOAD", "at": p.unloaded_at, "user": p.unloaded_by.username if p.unloaded_by else None, "pallet": p}
        for p in unloads
    ]
    events.sort(key=lambda e: e["at"], reverse=True)
    return events[:limit]
