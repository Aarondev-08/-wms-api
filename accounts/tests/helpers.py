"""Shared test setup: one user per role and a way to act as each of them."""

from django.core.cache import cache
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from accounts.models import User

TEST_PASSWORD = "a-long-test-password-1"


class RoleTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # the login throttle counts live in the cache; start each test fresh
        self.admin = User.objects.create_user("t_admin", password=TEST_PASSWORD, role=User.Role.ADMIN)
        self.auditor = User.objects.create_user("t_auditor", password=TEST_PASSWORD, role=User.Role.AUDITOR)
        self.tech = User.objects.create_user("t_tech", password=TEST_PASSWORD, role=User.Role.TECHNICIAN)

    def client_for(self, user: User | None) -> APIClient:
        client = APIClient()
        if user is not None:
            token, _ = Token.objects.get_or_create(user=user)
            client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return client
