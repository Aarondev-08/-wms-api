"""Thin views: validate -> call services -> serialize."""

from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsDashboardViewer, IsStockOperator

from . import services
from .layout import ALL_CODES, TRANSFER_POINT, normalize_code
from .models import Pallet, Shuttle
from .serializers import LoadSerializer, PalletSerializer, ShuttleSerializer


def health(request):
    """Public readiness check: proves the app is up and the database answers."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


class MapView(APIView):
    def get(self, request):
        by_location = {p.location: p for p in services.in_stock().select_related("loaded_by")}
        cells = []
        for code in ALL_CODES:
            pallet = by_location.get(code)
            cells.append(
                {
                    "code": code,
                    "column": code[0],
                    "row": int(code[1:]),
                    "kind": "transfer" if code == TRANSFER_POINT else "storage",
                    "pallet": PalletSerializer(pallet).data if pallet else None,
                }
            )
        return Response(cells)


class PalletDetailView(APIView):
    def get(self, request, pk: int):
        pallet = get_object_or_404(Pallet.objects.select_related("loaded_by", "unloaded_by"), pk=pk)
        return Response(PalletSerializer(pallet).data)


class LoadView(APIView):
    permission_classes = [IsStockOperator]

    def post(self, request):
        serializer = LoadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pallet = services.load_pallet(request.user, serializer.validated_data)
        return Response(PalletSerializer(pallet).data, status=status.HTTP_201_CREATED)


class UnloadView(APIView):
    permission_classes = [IsStockOperator]

    def post(self, request, code: str):
        pallet = services.unload_location(request.user, normalize_code(code))
        return Response(PalletSerializer(pallet).data)


class DashboardView(APIView):
    permission_classes = [IsDashboardViewer]

    def get(self, request):
        stock = services.in_stock().select_related("loaded_by")
        activity = [
            {
                "type": e["type"],
                "at": e["at"],
                "user": e["user"],
                "pallet_number": e["pallet"].pallet_number,
                "location": e["pallet"].location,
                "product_name": e["pallet"].product_name,
            }
            for e in services.recent_activity()
        ]
        return Response(
            {
                **services.current_counts(),
                "history": services.occupancy_history(days=7),
                "in_stock": PalletSerializer(stock, many=True).data,
                "recent_activity": activity,
            }
        )


class ShuttleView(APIView):
    def get(self, request):
        shuttle = Shuttle.objects.order_by("id").first()
        if shuttle is None:
            return Response({"detail": "No shuttle configured. Run seed_demo."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ShuttleSerializer(shuttle).data)
