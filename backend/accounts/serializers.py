from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """Read shape, and the editable fields for PATCH /users/{id}/."""

    role = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'name', 'phone', 'location', 'role',
            'is_staff', 'is_superuser', 'is_active', 'date_joined',
        ]
        read_only_fields = ['id', 'email', 'date_joined']

    def validate(self, attrs):
        request = self.context.get('request')
        # Stop a super admin from locking themselves out.
        if request and self.instance and self.instance == request.user:
            if attrs.get('is_active') is False or attrs.get('is_superuser') is False:
                raise serializers.ValidationError('You cannot deactivate or demote your own account.')
        if attrs.get('is_superuser'):
            attrs['is_staff'] = True
        return attrs


class UserCreateSerializer(serializers.ModelSerializer):
    # Optional: leave it out for a broker who should not be able to log in.
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, style={'input_type': 'password'}
    )

    class Meta:
        model = User
        fields = ['id', 'email', 'name', 'phone', 'location', 'password', 'is_staff', 'is_superuser']
        read_only_fields = ['id']

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return value

    def validate(self, attrs):
        password = attrs.get('password')
        if password:
            candidate = User(email=attrs.get('email'), name=attrs.get('name', ''))
            validate_password(password, user=candidate)
        elif attrs.get('is_staff') or attrs.get('is_superuser'):
            raise serializers.ValidationError({'password': 'Staff and super admins need a password.'})
        return attrs

    def create(self, validated_data):
        validated_data['password'] = validated_data.get('password') or None  # None -> unusable password
        return User.objects.create_user(**validated_data)

    def to_representation(self, instance):
        return UserSerializer(instance, context=self.context).data


class LoginSerializer(TokenObtainPairSerializer):
    """Email + password -> access/refresh tokens plus the user profile.

    USERNAME_FIELD is "email", so the inherited `email` + `password` fields are used.
    """

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['email'] = user.email
        token['name'] = user.name
        token['is_staff'] = user.is_staff
        token['is_superuser'] = user.is_superuser
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data
