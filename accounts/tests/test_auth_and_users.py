from rest_framework.authtoken.models import Token

from accounts.models import User

from .helpers import TEST_PASSWORD, RoleTestCase


class LoginTests(RoleTestCase):
    def test_login_returns_token_and_user(self):
        res = self.client.post("/api/auth/login/", {"username": "t_tech", "password": TEST_PASSWORD})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["user"]["role"], "TECHNICIAN")
        self.assertTrue(Token.objects.filter(key=res.data["token"]).exists())

    def test_wrong_password_and_unknown_user_get_same_message(self):
        wrong_pw = self.client.post("/api/auth/login/", {"username": "t_tech", "password": "nope-nope-nope"})
        unknown = self.client.post("/api/auth/login/", {"username": "ghost", "password": "nope-nope-nope"})
        self.assertEqual(wrong_pw.status_code, 400)
        self.assertEqual(wrong_pw.data, unknown.data)

    def test_inactive_user_cannot_log_in(self):
        self.tech.is_active = False
        self.tech.save()
        res = self.client.post("/api/auth/login/", {"username": "t_tech", "password": TEST_PASSWORD})
        self.assertEqual(res.status_code, 400)

    def test_logout_deletes_token(self):
        client = self.client_for(self.tech)
        self.assertEqual(client.post("/api/auth/logout/").status_code, 204)
        self.assertFalse(Token.objects.filter(user=self.tech).exists())
        self.assertEqual(client.get("/api/auth/me/").status_code, 401)

    def test_me_requires_auth(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        res = self.client_for(self.auditor).get("/api/auth/me/")
        self.assertEqual(res.data["username"], "t_auditor")


class UserAdminPermissionTests(RoleTestCase):
    def test_unauthenticated_gets_401(self):
        self.assertEqual(self.client.get("/api/users/").status_code, 401)
        self.assertEqual(self.client.patch(f"/api/users/{self.tech.pk}/", {}).status_code, 401)
        self.assertEqual(self.client.post(f"/api/users/{self.tech.pk}/set-password/", {}).status_code, 401)

    def test_auditor_and_technician_get_403(self):
        for user in (self.auditor, self.tech):
            client = self.client_for(user)
            self.assertEqual(client.get("/api/users/").status_code, 403)
            self.assertEqual(
                client.post("/api/users/", {"username": "x", "password": "x", "role": "AUDITOR"}).status_code, 403
            )
            self.assertEqual(client.patch(f"/api/users/{self.tech.pk}/", {"is_active": False}).status_code, 403)
            self.assertEqual(
                client.post(f"/api/users/{self.tech.pk}/set-password/", {"password": "x"}).status_code, 403
            )

    def test_admin_can_list_users(self):
        res = self.client_for(self.admin).get("/api/users/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 3)


class UserAdminRuleTests(RoleTestCase):
    def setUp(self):
        super().setUp()
        self.api = self.client_for(self.admin)

    def test_admin_creates_technician(self):
        res = self.api.post(
            "/api/users/", {"username": "new_tech", "password": "another-long-pass-9", "role": "TECHNICIAN"}
        )
        self.assertEqual(res.status_code, 201)
        self.assertTrue(User.objects.get(username="new_tech").check_password("another-long-pass-9"))

    def test_admin_cannot_create_admin(self):
        res = self.api.post("/api/users/", {"username": "boss", "password": "another-long-pass-9", "role": "ADMIN"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("role", res.data)

    def test_short_password_rejected(self):
        res = self.api.post("/api/users/", {"username": "shorty", "password": "short1", "role": "AUDITOR"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data)

    def test_duplicate_username_rejected(self):
        res = self.api.post("/api/users/", {"username": "T_TECH", "password": "another-long-pass-9", "role": "AUDITOR"})
        self.assertEqual(res.status_code, 400)

    def test_admin_changes_role(self):
        res = self.api.patch(f"/api/users/{self.tech.pk}/", {"role": "AUDITOR"})
        self.assertEqual(res.status_code, 200)
        self.tech.refresh_from_db()
        self.assertEqual(self.tech.role, "AUDITOR")

    def test_admin_cannot_deactivate_or_demote_self(self):
        self.assertEqual(self.api.patch(f"/api/users/{self.admin.pk}/", {"is_active": False}).status_code, 400)
        self.assertEqual(self.api.patch(f"/api/users/{self.admin.pk}/", {"role": "AUDITOR"}).status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_admin_cannot_promote_to_admin(self):
        res = self.api.patch(f"/api/users/{self.tech.pk}/", {"role": "ADMIN"})
        self.assertEqual(res.status_code, 400)

    def test_deactivated_user_is_logged_out_and_cannot_log_in(self):
        tech_client = self.client_for(self.tech)
        self.assertEqual(self.api.patch(f"/api/users/{self.tech.pk}/", {"is_active": False}).status_code, 200)
        self.assertEqual(tech_client.get("/api/auth/me/").status_code, 401)
        res = self.client.post("/api/auth/login/", {"username": "t_tech", "password": TEST_PASSWORD})
        self.assertEqual(res.status_code, 400)

    def test_reactivate(self):
        self.tech.is_active = False
        self.tech.save()
        self.assertEqual(self.api.patch(f"/api/users/{self.tech.pk}/", {"is_active": True}).status_code, 200)
        res = self.client.post("/api/auth/login/", {"username": "t_tech", "password": TEST_PASSWORD})
        self.assertEqual(res.status_code, 200)

    def test_set_password_revokes_token(self):
        tech_client = self.client_for(self.tech)
        res = self.api.post(f"/api/users/{self.tech.pk}/set-password/", {"password": "brand-new-password-7"})
        self.assertEqual(res.status_code, 204)
        self.assertEqual(tech_client.get("/api/auth/me/").status_code, 401)
        self.tech.refresh_from_db()
        self.assertTrue(self.tech.check_password("brand-new-password-7"))
