"""
Tests del login y la recuperación con el correo escrito de otra forma:
- El teclado del móvil pone la primera letra en mayúscula
- Recuperar la contraseña de una cuenta sin confirmar la activa
"""

import json
import pytest
from unittest.mock import patch
from django.contrib.auth.models import User

from contratos.models import CodigoResetPassword, PerfilUsuario
from .conftest import obtener_tokens
from .test_activacion import crear_usuario, registrar


pytestmark = pytest.mark.django_db


class TestLoginSinMayusculas:
    """POST /api/token/pair"""

    def test_login_con_mayuscula_inicial(self, client, usuario):
        token, _ = obtener_tokens(client, email="Test@test.com")
        assert token is not None

    def test_login_con_espacios_y_mayusculas(self, client, usuario):
        token, _ = obtener_tokens(client, email="  TEST@Test.COM ")
        assert token is not None

    def test_contrasena_incorrecta_sigue_fallando(self, client, usuario):
        token, _ = obtener_tokens(client, email="Test@test.com", password="Mala1!")
        assert token is None

    def test_cuenta_sin_confirmar_no_entra(self, client):
        crear_usuario("karina@test.com", False, False)
        token, _ = obtener_tokens(
            client, email="Karina@test.com", password="ClaveVieja123!"
        )
        assert token is None

    def test_correo_ambiguo_no_elige_a_nadie(self, client):
        for email in ("Ana@test.com", "ANA@test.com"):
            User.objects.create_user(
                username=email, email=email, password="Clave123!", is_active=True
            )
        token, _ = obtener_tokens(client, email="ana@test.com", password="Clave123!")
        assert token is None
        # La coincidencia exacta sí entra
        token, _ = obtener_tokens(client, email="ANA@test.com", password="Clave123!")
        assert token is not None


class TestRegistroSinMayusculas:
    """POST /api/auth/register"""

    @patch("contratos.email_service.resend.Emails.send")
    def test_guarda_el_correo_en_minusculas(self, mock_email, client):
        assert registrar(client, email="Karina@Test.com").status_code == 200
        user = User.objects.get(email="karina@test.com")
        assert user.username == "karina@test.com"

    @patch("contratos.email_service.resend.Emails.send")
    def test_mismo_correo_con_mayusculas_ya_registrado(
        self, mock_email, client, usuario
    ):
        assert registrar(client, email="TEST@test.com").status_code == 400
        assert User.objects.filter(email__iexact="test@test.com").count() == 1


class TestRecuperacionConfirmaLaCuenta:
    """POST /api/auth/password-reset, verify-reset-code y reset-password"""

    def restablecer(self, client, user):
        CodigoResetPassword.objects.create(
            user=user, codigo="123456", token_reset="tok-1"
        )
        return client.post(
            "/api/auth/reset-password",
            data=json.dumps(
                {
                    "reset_token": "tok-1",
                    "new_password": "ClaveNueva456!",
                    "confirm_password": "ClaveNueva456!",
                }
            ),
            content_type="application/json",
        )

    def test_cuenta_sin_confirmar_queda_activa(self, client):
        user = crear_usuario("karina@test.com", False, False)

        assert self.restablecer(client, user).status_code == 200

        user.refresh_from_db()
        assert user.is_active is True
        assert PerfilUsuario.objects.get(user=user).cuenta_confirmada is True
        token, _ = obtener_tokens(
            client, email="Karina@test.com", password="ClaveNueva456!"
        )
        assert token is not None

    def test_cuenta_eliminada_no_se_reactiva(self, client):
        user = crear_usuario("eliminada@test.com", False, True)

        assert self.restablecer(client, user).status_code == 200

        user.refresh_from_db()
        assert user.is_active is False

    @patch("contratos.email_service.resend.Emails.send")
    def test_pide_codigo_con_mayusculas(self, mock_email, client, usuario):
        response = client.post(
            "/api/auth/password-reset",
            data=json.dumps({"email": "Test@test.com"}),
            content_type="application/json",
        )
        assert response.status_code == 200
        assert CodigoResetPassword.objects.filter(user=usuario).count() == 1
        assert mock_email.called
