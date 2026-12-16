import re

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from drf_spectacular.utils import extend_schema

from .backends import AUTH_BACKEND_PATH, get_user_by_login_identifier, phone_number_exists
from .auth_utils import get_user_role
from .models import ActivityLog, SystemSettings
from .serializers import ExistenceCheckInputSerializer


class IdentifierTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Issue JWT pair for username / email / phone identifier."""
    username_field = 'username'

    def validate(self, attrs):
        from rest_framework_simplejwt.tokens import RefreshToken

        identifier = (attrs.get('username') or '').strip()
        password = attrs.get('password') or ''

        if not identifier or not password:
            raise AuthenticationFailed('Username/email/phone and password are required.')

        try:
            max_attempts_setting = SystemSettings.objects.filter(setting_key='MAX_LOGIN_ATTEMPTS').first()
            max_attempts = int(max_attempts_setting.setting_value) if max_attempts_setting and max_attempts_setting.setting_value else 5
        except (ValueError, AttributeError):
            max_attempts = 5

        cache_key = f'jwt_login_attempts_{identifier.lower()}'
        attempts = cache.get(cache_key, 0)
        if attempts >= max_attempts:
            raise AuthenticationFailed('Maximum login attempts exceeded. Please try again after 1 hour.')

        user = get_user_by_login_identifier(identifier)
        if user is None or not user.check_password(password):
            attempts += 1
            cache.set(cache_key, attempts, timeout=3600)
            remaining = max(0, max_attempts - attempts)
            raise AuthenticationFailed(f'Invalid credentials. {remaining} attempts remaining.')

        if not user.is_active:
            raise AuthenticationFailed('Your account is suspended.')

        cache.delete(cache_key)
        refresh = RefreshToken.for_user(user)
        data = {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': get_user_role(user),
            },
        }
        return data


class JWTLoginView(TokenObtainPairView):
    """POST /api/cred/token/ -> {access, refresh}"""
    serializer_class = IdentifierTokenObtainPairSerializer
    permission_classes = []
    authentication_classes = []

    @extend_schema(tags=['Cred'])
    def post(self, request, *args, **kwargs):
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed as exc:
            detail = exc.detail
            message = detail.get('detail') if isinstance(detail, dict) else detail
            return Response(
                {'success': False, 'message': str(message)},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        response.data['success'] = True
        return response


class JWTRefreshView(TokenRefreshView):
    """POST /api/cred/token/refresh/ -> new access token"""

    @extend_schema(tags=['Cred'])
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class CredCheckExistenceView(APIView):
    """
    POST /api/cred/check-existence/
    Check whether an email or mobile number is already registered.

    Body (JSON):
        {"input": "test@example.com"}   -> email check
        {"input": "9876543210"}         -> mobile number check

    Response:
        {"message": "Email already exists", "exists": true}
        {"message": "Email is available",  "exists": false}
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(request=ExistenceCheckInputSerializer, tags=['Cred'])
    def post(self, request, *args, **kwargs):
        data = request.data if request.data else request.query_params
        serializer = ExistenceCheckInputSerializer(data=data)
        if not serializer.is_valid():
            return Response(
                {'message': 'Email or mobile number is required', 'exists': False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        value = serializer.validated_data['input'].strip()

        if '@' in value:
            try:
                validate_email(value)
            except ValidationError:
                return Response(
                    {'message': 'Please provide a valid email or mobile number', 'exists': False},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            exists = User.objects.filter(email__iexact=value).exists()
            label = 'Email'
        else:
            digits = re.sub(r'\D', '', value)
            if not (10 <= len(digits) <= 15):
                return Response(
                    {'message': 'Please provide a valid email or mobile number', 'exists': False},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            exists = phone_number_exists(value)
            label = 'Mobile number'

        return Response({
            'message': f'{label} already exists' if exists else f'{label} is available',
            'exists': exists,
        })


class APIAuthLoginView(APIView):
    """
    POST /api/auth/login/
    Authenticate with username / email / phone + password.
    Returns a DRF auth token usable in the `Authorization: Token <key>` header.
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        identifier = (request.data.get('username') or request.data.get('email') or '').strip()
        password = request.data.get('password') or ''

        if not identifier or not password:
            return Response(
                {'success': False, 'message': 'Username/email/phone and password are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            max_attempts_setting = SystemSettings.objects.filter(setting_key='MAX_LOGIN_ATTEMPTS').first()
            max_attempts = int(max_attempts_setting.setting_value) if max_attempts_setting and max_attempts_setting.setting_value else 5
        except (ValueError, AttributeError):
            max_attempts = 5

        cache_key = f'api_login_attempts_{identifier.lower()}'
        attempts = cache.get(cache_key, 0)

        if attempts >= max_attempts:
            return Response(
                {'success': False, 'message': 'Maximum login attempts exceeded. Please try again after 1 hour.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = get_user_by_login_identifier(identifier)

        if user and user.check_password(password):
            if not user.is_active:
                return Response(
                    {'success': False, 'message': 'Your account is suspended.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            cache.delete(cache_key)
            token, _ = Token.objects.get_or_create(user=user)

            ActivityLog.objects.create(
                user=user,
                action_type='login',
                module='authentication',
                description='User logged in via API.',
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', ''),
            )

            return Response({
                'success': True,
                'token': token.key,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'role': get_user_role(user),
                },
            })

        attempts += 1
        cache.set(cache_key, attempts, timeout=3600)

        remaining = max(0, max_attempts - attempts)
        return Response(
            {'success': False, 'message': f'Invalid credentials. {remaining} attempts remaining.'},
            status=status.HTTP_401_UNAUTHORIZED,
        )


class APIAuthLogoutView(APIView):
    """
    POST /api/auth/logout/
    Invalidate the current DRF token (JWT sessions simply stop using the access token).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if hasattr(request, 'auth') and hasattr(request.auth, 'delete'):
            request.auth.delete()
        return Response({'success': True, 'message': 'Logged out successfully.'})


class APIAuthMeView(APIView):
    """
    GET /api/auth/me/
    Return details of the currently authenticated user.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response({
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'is_active': user.is_active,
            'date_joined': user.date_joined,
            'last_login': user.last_login,
            'role': get_user_role(user),
        })
