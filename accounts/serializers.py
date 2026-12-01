from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User

# Admins may only hand out these roles. Admin accounts come from seed_demo
# or createsuperuser, which limits privilege escalation through the API.
ASSIGNABLE_ROLES = [User.Role.AUDITOR, User.Role.TECHNICIAN]


def check_password_rules(password: str, user: User | None) -> None:
    """Run Django's password validators and report failures as a DRF field error."""
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": exc.messages})


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active", "date_joined", "last_login"]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)


class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(trim_whitespace=False, write_only=True)
    role = serializers.ChoiceField(choices=ASSIGNABLE_ROLES)

    def validate_username(self, value: str) -> str:
        try:
            User.username_validator(value)  # Django's rules: letters, digits, @.+-_
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate(self, attrs):
        check_password_rules(attrs["password"], User(username=attrs["username"]))
        return attrs

    def create(self, validated_data) -> User:
        return User.objects.create_user(**validated_data)


class UserUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=ASSIGNABLE_ROLES, required=False)
    is_active = serializers.BooleanField(required=False)


class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        check_password_rules(attrs["password"], self.context.get("user"))
        return attrs
