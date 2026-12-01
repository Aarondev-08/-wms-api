from django.conf import settings
from django.db import models
from django.db.models import Q


class Pallet(models.Model):
    """One stay of one pallet in the warehouse. Unloading keeps the row (status UNLOADED)."""

    class Status(models.TextChoices):
        IN_STOCK = "IN_STOCK", "In stock"
        UNLOADED = "UNLOADED", "Unloaded"

    pallet_number = models.CharField(max_length=32)
    barcode = models.CharField(max_length=64)
    product_name = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField()
    location = models.CharField(max_length=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.IN_STOCK)
    loaded_at = models.DateTimeField()
    loaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pallets_loaded"
    )
    unloaded_at = models.DateTimeField(null=True, blank=True)
    unloaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pallets_unloaded",
    )

    class Meta:
        ordering = ["location"]
        # The database is the last line of defence: even two racing requests
        # cannot put two in-stock pallets on one location or duplicate an id.
        constraints = [
            models.UniqueConstraint(
                fields=["location"], condition=Q(status="IN_STOCK"), name="one_pallet_per_location"
            ),
            models.UniqueConstraint(
                fields=["pallet_number"], condition=Q(status="IN_STOCK"), name="unique_in_stock_pallet_number"
            ),
            models.UniqueConstraint(
                fields=["barcode"], condition=Q(status="IN_STOCK"), name="unique_in_stock_barcode"
            ),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="quantity_at_least_1"),
        ]

    def __str__(self) -> str:
        return f"{self.pallet_number} @ {self.location} ({self.status})"


class Shuttle(models.Model):
    identifier = models.CharField(max_length=16, unique=True)
    status = models.CharField(max_length=32)
    battery_percent = models.PositiveSmallIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(battery_percent__gte=0, battery_percent__lte=100), name="battery_0_to_100"
            ),
        ]

    def __str__(self) -> str:
        return self.identifier
