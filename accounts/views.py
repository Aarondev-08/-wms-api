from django.contrib.auth import authenticate
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import User
from .permissions import IsAdmin
from .serializers import (
    LoginSerializer,
    SetPasswordSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)

INVALID_LOGIN = "Invalid username or password."


class LoginView(APIView):
    authentication_classes = []  # a stale token in the header must not block a fresh login
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # authenticate() returns None for a wrong username, a wrong password
        # AND an inactive user, so all three get the same message (no enumeration).
        user = authenticate(request, **serializer.validated_data)
        if user is None:
            return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": UserSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        users = User.objects.order_by("username")
        return Response(UserSerializer(users, many=True).data)

    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, pk: int):
        user = get_object_or_404(User, pk=pk)
        serializer = UserUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Admins can't lock themselves out or change their own role.
        if user == request.user:
            raise ValidationError({"detail": "You cannot change the role or access of your own account."})
        # Admin accounts are managed outside the API (seed_demo / createsuperuser).
        if user.role == User.Role.ADMIN:
            raise ValidationError({"detail": "Admin accounts cannot be changed here."})

        if "role" in data:
            user.role = data["role"]
        if "is_active" in data:
            user.is_active = data["is_active"]
            if not user.is_active:
                Token.objects.filter(user=user).delete()  # end their sessions now
        user.save()
        return Response(UserSerializer(user).data)


class SetPasswordView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk: int):
        user = get_object_or_404(User, pk=pk)
        serializer = SetPasswordSerializer(data=request.data, context={"user": user})
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["password"])
        user.save()
        Token.objects.filter(user=user).delete()  # existing sessions end
        return Response(status=status.HTTP_204_NO_CONTENT)
