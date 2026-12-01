import os
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from accounts.tests.helpers import RoleTestCase
from warehouse import services
from warehouse.models import Pallet, Shuttle


def pallet_data(**overrides) -> dict:
    data = {
        "pallet_number": "P-100",
        "barcode": "4001234567890",
        "product_name": "Test Widgets",
        "quantity": 10,
        "destination": "B2",
    }
    data.update(overrides)
    return data


class PermissionMatrixTests(RoleTestCase):
    """Every endpoint x every role: 401 without a token, 403 for denied roles."""

    def setUp(self):
        super().setUp()
        Shuttle.objects.create(identifier="SH-01", status="IDLE", battery_percent=87)
        self.pallet = Pallet.objects.create(
            pallet_number="P-1", barcode="AAAA1111", product_name="X", quantity=1,
            location="C3", loaded_at=timezone.now(), loaded_by=self.tech,
        )

    def test_health_is_public(self):
        res = self.client.get("/health/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_read_endpoints_open_to_every_role(self):
        for url in ("/api/warehouse/map/", "/api/shuttle/", f"/api/pallets/{self.pallet.pk}/"):
            self.assertEqual(self.client.get(url).status_code, 401, url)
            for user in (self.admin, self.auditor, self.tech):
                self.assertEqual(self.client_for(user).get(url).status_code, 200, (url, user.role))

    def test_dashboard_admin_and_auditor_only(self):
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 401)
        self.assertEqual(self.client_for(self.tech).get("/api/dashboard/").status_code, 403)
        self.assertEqual(self.client_for(self.admin).get("/api/dashboard/").status_code, 200)
        self.assertEqual(self.client_for(self.auditor).get("/api/dashboard/").status_code, 200)

    def test_load_admin_and_technician_only(self):
        self.assertEqual(self.client.post("/api/pallets/load/", pallet_data()).status_code, 401)
        self.assertEqual(self.client_for(self.auditor).post("/api/pallets/load/", pallet_data()).status_code, 403)
        self.assertEqual(self.client_for(self.tech).post("/api/pallets/load/", pallet_data()).status_code, 201)
        res = self.client_for(self.admin).post(
            "/api/pallets/load/", pallet_data(pallet_number="P-200", barcode="BBBB2222", destination="B3")
        )
        self.assertEqual(res.status_code, 201)

    def test_unload_admin_and_technician_only(self):
        self.assertEqual(self.client.post("/api/locations/C3/unload/").status_code, 401)
        self.assertEqual(self.client_for(self.auditor).post("/api/locations/C3/unload/").status_code, 403)
        self.assertEqual(self.client_for(self.tech).post("/api/locations/C3/unload/").status_code, 200)


class LoadTests(RoleTestCase):
    def setUp(self):
        super().setUp()
        self.api = self.client_for(self.tech)

    def test_load_success(self):
        res = self.api.post("/api/pallets/load/", pallet_data(pallet_number=" p-100 ", destination="b2"))
        self.assertEqual(res.status_code, 201)
        pallet = Pallet.objects.get()
        self.assertEqual((pallet.pallet_number, pallet.location, pallet.status), ("P-100", "B2", "IN_STOCK"))
        self.assertEqual(pallet.loaded_by, self.tech)

    def test_occupied_destination_409(self):
        self.api.post("/api/pallets/load/", pallet_data())
        res = self.api.post("/api/pallets/load/", pallet_data(pallet_number="P-101", barcode="99999999"))
        self.assertEqual(res.status_code, 409)
        self.assertIn("occupied", res.data["detail"])

    def test_duplicate_pallet_number_409(self):
        self.api.post("/api/pallets/load/", pallet_data())
        res = self.api.post("/api/pallets/load/", pallet_data(barcode="99999999", destination="C2"))
        self.assertEqual(res.status_code, 409)

    def test_duplicate_barcode_409(self):
        self.api.post("/api/pallets/load/", pallet_data())
        res = self.api.post("/api/pallets/load/", pallet_data(pallet_number="P-101", destination="C2"))
        self.assertEqual(res.status_code, 409)

    def test_a1_destination_400(self):
        res = self.api.post("/api/pallets/load/", pallet_data(destination="A1"))
        self.assertEqual(res.status_code, 400)
        self.assertIn("destination", res.data)

    def test_unknown_destination_400(self):
        res = self.api.post("/api/pallets/load/", pallet_data(destination="F9"))
        self.assertEqual(res.status_code, 400)

    def test_quantity_zero_400(self):
        res = self.api.post("/api/pallets/load/", pallet_data(quantity=0))
        self.assertEqual(res.status_code, 400)
        self.assertIn("quantity", res.data)

    def test_bad_pallet_number_and_barcode_400(self):
        res = self.api.post("/api/pallets/load/", pallet_data(pallet_number="P 1!", barcode="ab"))
        self.assertEqual(res.status_code, 400)
        self.assertIn("pallet_number", res.data)
        self.assertIn("barcode", res.data)

    def test_unloaded_pallet_number_can_be_reused(self):
        self.api.post("/api/pallets/load/", pallet_data())
        self.api.post("/api/locations/B2/unload/")
        res = self.api.post("/api/pallets/load/", pallet_data(destination="D4"))
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Pallet.objects.count(), 2)

    def test_db_constraint_blocks_race_and_becomes_409(self):
        """Simulate a racing request: the pre-check passes but the row already exists."""
        self.api.post("/api/pallets/load/", pallet_data())
        with mock.patch("warehouse.services.in_stock", return_value=Pallet.objects.none()):
            with self.assertRaises(services.ConflictError):
                services.load_pallet(self.tech, pallet_data(pallet_number="P-101", barcode="99999999"))
        self.assertEqual(Pallet.objects.filter(location="B2", status="IN_STOCK").count(), 1)


class UnloadTests(RoleTestCase):
    def setUp(self):
        super().setUp()
        self.api = self.client_for(self.tech)
        self.api.post("/api/pallets/load/", pallet_data())

    def test_unload_success_keeps_row(self):
        res = self.api.post("/api/locations/b2/unload/")
        self.assertEqual(res.status_code, 200)
        pallet = Pallet.objects.get()
        self.assertEqual(pallet.status, "UNLOADED")
        self.assertEqual(pallet.unloaded_by, self.tech)
        self.assertIsNotNone(pallet.unloaded_at)

    def test_already_empty_409(self):
        self.api.post("/api/locations/B2/unload/")
        self.assertEqual(self.api.post("/api/locations/B2/unload/").status_code, 409)

    def test_a1_400(self):
        self.assertEqual(self.api.post("/api/locations/A1/unload/").status_code, 400)

    def test_unknown_location_400(self):
        self.assertEqual(self.api.post("/api/locations/Z9/unload/").status_code, 400)


class MapAndDashboardTests(RoleTestCase):
    def test_map_has_25_cells_in_order(self):
        Pallet.objects.create(
            pallet_number="P-1", barcode="AAAA1111", product_name="X", quantity=1,
            location="B2", loaded_at=timezone.now(), loaded_by=self.tech,
        )
        cells = self.client_for(self.auditor).get("/api/warehouse/map/").data
        self.assertEqual(len(cells), 25)
        self.assertEqual([c["code"] for c in cells[:6]], ["A1", "B1", "C1", "D1", "E1", "A2"])
        self.assertEqual(cells[0]["kind"], "transfer")
        b2 = next(c for c in cells if c["code"] == "B2")
        self.assertEqual(b2["pallet"]["pallet_number"], "P-1")

    def test_dashboard_shape(self):
        data = self.client_for(self.auditor).get("/api/dashboard/").data
        for key in ("total", "occupied", "free", "occupancy_percent", "history", "in_stock", "recent_activity"):
            self.assertIn(key, data)
        self.assertEqual(data["total"], 24)
        self.assertEqual(len(data["history"]), 7)


class HistoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("h_tech", password="x" * 12, role=User.Role.TECHNICIAN)

    def make(self, location: str, loaded_at, unloaded_at=None) -> Pallet:
        return Pallet.objects.create(
            pallet_number=f"H-{location}", barcode=f"BC{location}00", product_name="X", quantity=1,
            location=location, loaded_at=loaded_at, loaded_by=self.user,
            status="UNLOADED" if unloaded_at else "IN_STOCK", unloaded_at=unloaded_at,
        )

    def test_today_equals_live_count(self):
        now = timezone.now()
        self.make("B2", now - timedelta(days=3))
        self.make("B3", now - timedelta(minutes=5))
        history = services.occupancy_history()
        self.assertEqual(history[-1]["occupied"], services.current_counts()["occupied"])
        self.assertEqual(history[-1]["occupied"], 2)

    def test_pallet_unloaded_yesterday_counts_on_earlier_days_only(self):
        now = timezone.now()
        self.make("C2", now - timedelta(days=4), unloaded_at=now - timedelta(days=1))
        history = services.occupancy_history()
        self.assertEqual(len(history), 7)
        self.assertEqual(history[-1]["occupied"], 0)  # today
        self.assertEqual(history[-2]["occupied"], 0)  # yesterday: gone by end of day
        self.assertEqual(history[-3]["occupied"], 1)  # two days ago: still there
        self.assertEqual(history[-1]["free"], 24)


SEED_ENV = {
    "EVAL_ADMIN_USERNAME": "s_admin",
    "EVAL_ADMIN_PASSWORD": "seed-admin-password-1",
    "EVAL_AUDITOR_USERNAME": "s_auditor",
    "EVAL_AUDITOR_PASSWORD": "seed-auditor-password-1",
    "EVAL_TECHNICIAN_USERNAME": "s_tech",
    "EVAL_TECHNICIAN_PASSWORD": "seed-tech-password-1",
}


class SeedDemoTests(TestCase):
    def run_seed(self):
        call_command("seed_demo", stdout=StringIO())

    @mock.patch.dict(os.environ, SEED_ENV)
    def test_seed_is_idempotent(self):
        self.run_seed()
        counts = (User.objects.count(), Pallet.objects.count(), Shuttle.objects.count())
        in_stock = Pallet.objects.filter(status="IN_STOCK").count()
        self.run_seed()
        self.assertEqual(counts, (User.objects.count(), Pallet.objects.count(), Shuttle.objects.count()))
        self.assertEqual(counts[0], 3)
        self.assertEqual(in_stock, 10)
        self.assertFalse(Pallet.objects.filter(location="A1").exists())
        self.assertTrue(User.objects.get(username="s_tech").check_password("seed-tech-password-1"))

    @mock.patch.dict(os.environ, SEED_ENV)
    def test_seed_updates_password_and_reactivates(self):
        self.run_seed()
        User.objects.filter(username="s_auditor").update(is_active=False)
        with mock.patch.dict(os.environ, {"EVAL_AUDITOR_PASSWORD": "changed-auditor-pass-2"}):
            self.run_seed()
        auditor = User.objects.get(username="s_auditor")
        self.assertTrue(auditor.is_active)
        self.assertTrue(auditor.check_password("changed-auditor-pass-2"))

    def test_missing_env_fails_with_names_only(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("EVAL_")}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(CommandError) as ctx:
                self.run_seed()
        self.assertIn("EVAL_ADMIN_PASSWORD", str(ctx.exception))
