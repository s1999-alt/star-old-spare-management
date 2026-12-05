from django.contrib.auth import get_user_model
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.generics import RetrieveAPIView
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .permissions import IsSuperAdmin
from .serializers import LoginSerializer, UserCreateSerializer, UserSerializer

User = get_user_model()


class LoginView(TokenObtainPairView):
    """POST {email, password} -> {access, refresh, user}."""

    serializer_class = LoginSerializer
    throttle_scope = 'login'


class LogoutView(APIView):
    """POST {refresh} -> blacklists the refresh token."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        token = request.data.get('refresh')
        if not token:
            return Response({'refresh': 'This field is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            RefreshToken(token).blacklist()
        except TokenError:
            return Response({'detail': 'Invalid or expired token.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(RetrieveAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class UserViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Super admins manage accounts. No delete: deactivate with is_active=false."""

    queryset = User.objects.all()
    permission_classes = [IsSuperAdmin]
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_serializer_class(self):
        return UserCreateSerializer if self.action == 'create' else UserSerializer

    def get_queryset(self):
        """Optional filters: ?is_staff=false&is_superuser=false lists brokers."""
        qs = super().get_queryset()
        if self.action != 'list':
            return qs
        for field in ('is_staff', 'is_superuser', 'is_active'):
            value = self.request.query_params.get(field)
            if value is not None:
                qs = qs.filter(**{field: value.lower() in ('1', 'true', 'yes')})
        return qs
