import re

from rest_framework import serializers

from .layout import STORAGE_CODES, TRANSFER_POINT, normalize_code
from .models import Pallet, Shuttle

PALLET_NUMBER_RE = re.compile(r"^[A-Z0-9_-]{1,32}$")
BARCODE_RE = re.compile(r"^[A-Za-z0-9]{4,64}$")


class PalletSerializer(serializers.ModelSerializer):
    loaded_by = serializers.CharField(source="loaded_by.username", read_only=True)
    unloaded_by = serializers.CharField(source="unloaded_by.username", read_only=True, default=None)

    class Meta:
        model = Pallet
        fields = [
            "id",
            "pallet_number",
            "barcode",
            "product_name",
            "quantity",
            "location",
            "status",
            "loaded_at",
            "loaded_by",
            "unloaded_at",
            "unloaded_by",
        ]
        read_only_fields = fields


class LoadSerializer(serializers.Serializer):
    """Field rules from DESIGN.md section 6. Warehouse-state checks live in services.py."""

    pallet_number = serializers.CharField(max_length=32)
    barcode = serializers.CharField(min_length=4, max_length=64)
    product_name = serializers.CharField(max_length=100)
    quantity = serializers.IntegerField(min_value=1, max_value=100000)
    destination = serializers.CharField(max_length=10)

    def validate_pallet_number(self, value: str) -> str:
        value = value.strip().upper()
        if not PALLET_NUMBER_RE.match(value):
            raise serializers.ValidationError("Use 1-32 characters: letters, digits, '-' or '_'.")
        return value

    def validate_barcode(self, value: str) -> str:
        if not BARCODE_RE.match(value):
            raise serializers.ValidationError("Use 4-64 letters and digits only.")
        return value

    def validate_destination(self, value: str) -> str:
        code = normalize_code(value)
        if code == TRANSFER_POINT:
            raise serializers.ValidationError("A1 is the transfer point. Choose a storage location.")
        if code not in STORAGE_CODES:
            raise serializers.ValidationError(f"{code or value} is not a storage location.")
        return code


class ShuttleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shuttle
        fields = ["identifier", "status", "battery_percent", "updated_at"]
