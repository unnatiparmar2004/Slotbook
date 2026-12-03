import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import UserRole

User = get_user_model()


@pytest.mark.django_db
class TestAuthAPI:
    def setup_method(self):
        self.client = APIClient()

    def test_register_customer(self):
        payload = {
            "username": "new_customer",
            "email": "customer@example.com",
            "password": "Password123!",
            "password_confirm": "Password123!",
            "role": UserRole.CUSTOMER,
            "phone": "9876543210",
        }
        response = self.client.post("/api/auth/register/", payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert "tokens" in response.data
        assert "access" in response.data["tokens"]
        assert response.data["user"]["username"] == "new_customer"
        assert response.data["user"]["role"] == UserRole.CUSTOMER

    def test_register_password_mismatch(self):
        payload = {
            "username": "mismatch_user",
            "email": "mismatch@example.com",
            "password": "Password123!",
            "password_confirm": "WrongPassword123!",
            "role": UserRole.CUSTOMER,
        }
        response = self.client.post("/api/auth/register/", payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "password" in response.data

    def test_login_success(self):
        User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="SecurePassword123!",
            role=UserRole.CUSTOMER,
        )
        payload = {
            "username": "testuser",
            "password": "SecurePassword123!",
        }
        response = self.client.post("/api/auth/login/", payload, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert "refresh" in response.data
        assert response.data["user"]["username"] == "testuser"

    def test_login_invalid_credentials(self):
        payload = {
            "username": "nonexistent",
            "password": "WrongPassword123!",
        }
        response = self.client.post("/api/auth/login/", payload, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

