"""
Tests de cuentas sin confirmar:
- Volver a registrarse con una cuenta que nunca se confirmó
- Activación con enlace válido, vencido o de una cuenta eliminada
- Reenvío del enlace de activación
- Migración que marca las cuentas sin confirmar existentes
"""

import importlib
import json
import pytest
from unittest.mock import patch
from django.apps import apps
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from contratos.models import PerfilUsuario, Proveedor
from .test_proveedores import PROVEEDOR_VALIDO


pytestmark = pytest.mark.django_db

FRONTEND = "https://express.test"

PAYLOAD_REGISTRO = {
    "email": "karina@test.com",
    "password": "ClaveNueva123!",
    "confirm_password": "ClaveNueva123!",
    "first_name": "Karina",
    "last_name": "Nueva",
    "telefono": "04140000000",
}


def registrar(client, **cambios):
    return client.post(
        "/api/auth/register",
        data=json.dumps({**PAYLOAD_REGISTRO, **cambios}),
        content_type="application/json",
    )


def crear_usuario(email, is_active, cuenta_confirmada):
    user = User.objects.create_user(
        username=email,
        email=email,
        password="ClaveVieja123!",
        first_name="Vieja",
        last_name="Cuenta",
        is_active=is_active,
    )
    PerfilUsuario.objects.create(
        user=user, telefono="04141111111", cuenta_confirmada=cuenta_confirmada
    )
    return user


def enlace_activacion(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return f"/api/auth/activate/{uid}/{token}"


@pytest.fixture(autouse=True)
def frontend_url(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", FRONTEND)


class TestReRegistro:
    """POST /api/auth/register con un correo que ya existe"""

    @patch("contratos.email_service.resend.Emails.send")
    def test_registro_nuevo_queda_sin_confirmar(self, mock_email, client):
        assert registrar(client).status_code == 200
        perfil = PerfilUsuario.objects.get(user__email="karina@test.com")
        assert perfil.cuenta_confirmada is False

    @patch("contratos.email_service.resend.Emails.send")
    def test_cuenta_sin_confirmar_se_puede_registrar_de_nuevo(self, mock_email, client):
        vieja = crear_usuario("karina@test.com", False, False)

        response = registrar(client)

        assert response.status_code == 200
        assert User.objects.filter(email="karina@test.com").count() == 1
        vieja.refresh_from_db()
        assert vieja.first_name == "Karina"
        assert vieja.last_name == "Nueva"
        assert vieja.check_password("ClaveNueva123!")
        assert vieja.is_active is False
        assert vieja.perfil.telefono == "04140000000"
        assert vieja.perfil.cuenta_confirmada is False
        assert mock_email.called

    @patch("contratos.email_service.resend.Emails.send")
    def test_reregistro_invalida_el_enlace_anterior(self, mock_email, client):
        vieja = crear_usuario("karina@test.com", False, False)
        enlace_viejo = enlace_activacion(vieja)

        registrar(client)

        response = client.get(enlace_viejo)
        assert response.status_code == 302
        assert response["Location"] == f"{FRONTEND}/login?activated=expired"
        vieja.refresh_from_db()
        assert vieja.is_active is False

    @patch("contratos.email_service.resend.Emails.send")
    def test_cuenta_eliminada_no_se_puede_registrar_de_nuevo(self, mock_email, client):
        eliminada = crear_usuario("karina@test.com", False, True)
        Proveedor.objects.create(creado_por=eliminada, **PROVEEDOR_VALIDO)

        response = registrar(client)

        assert response.status_code == 400
        eliminada.refresh_from_db()
        assert eliminada.first_name == "Vieja"
        assert eliminada.check_password("ClaveVieja123!")
        assert Proveedor.objects.filter(creado_por=eliminada).count() == 1
        assert not mock_email.called


class TestActivacion:
    """GET /api/auth/activate/{uid}/{token}"""

    def test_activacion_correcta_confirma_la_cuenta(self, client):
        user = crear_usuario("karina@test.com", False, False)

        response = client.get(enlace_activacion(user))

        assert response.status_code == 302
        assert response["Location"] == f"{FRONTEND}/login?activated=true"
        user.refresh_from_db()
        assert user.is_active is True
        assert user.perfil.cuenta_confirmada is True

    def test_enlace_invalido_redirige_al_login(self, client):
        user = crear_usuario("karina@test.com", False, False)
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        response = client.get(f"/api/auth/activate/{uid}/token-falso")

        assert response.status_code == 302
        assert response["Location"] == f"{FRONTEND}/login?activated=expired"

    def test_uid_inexistente_redirige_al_login(self, client):
        response = client.get("/api/auth/activate/xx/yy")
        assert response.status_code == 302
        assert response["Location"] == f"{FRONTEND}/login?activated=expired"

    def test_cuenta_ya_activa_redirige_con_already(self, client):
        user = crear_usuario("karina@test.com", True, True)
        response = client.get(enlace_activacion(user))
        assert response["Location"] == f"{FRONTEND}/login?activated=already"

    def test_cuenta_eliminada_no_se_reactiva_con_enlace(self, client):
        eliminada = crear_usuario("karina@test.com", False, True)

        response = client.get(enlace_activacion(eliminada))

        assert response["Location"] == f"{FRONTEND}/login?activated=expired"
        eliminada.refresh_from_db()
        assert eliminada.is_active is False


class TestReenvioActivacion:
    """POST /api/auth/resend-activation"""

    def reenviar(self, client, email):
        return client.post(
            "/api/auth/resend-activation",
            data=json.dumps({"email": email}),
            content_type="application/json",
        )

    @patch("contratos.email_service.resend.Emails.send")
    def test_reenvia_a_cuenta_sin_confirmar(self, mock_email, client):
        crear_usuario("karina@test.com", False, False)
        assert self.reenviar(client, "karina@test.com").status_code == 200
        assert mock_email.called

    @patch("contratos.email_service.resend.Emails.send")
    def test_no_reenvia_a_cuenta_eliminada(self, mock_email, client):
        crear_usuario("karina@test.com", False, True)
        assert self.reenviar(client, "karina@test.com").status_code == 200
        assert not mock_email.called


class TestMigracionCuentasSinConfirmar:
    """Datos de la migración 0005: qué cuentas quedan sin confirmar"""

    def test_marca_solo_inactivas_sin_datos(self):
        migracion = importlib.import_module(
            "contratos.migrations.0005_perfilusuario_cuenta_confirmada"
        )
        sin_confirmar = crear_usuario("karina@test.com", False, True)
        eliminada_con_datos = crear_usuario("eliminada@test.com", False, True)
        Proveedor.objects.create(creado_por=eliminada_con_datos, **PROVEEDOR_VALIDO)
        activa = crear_usuario("activa@test.com", True, True)

        migracion.marcar_cuentas_sin_confirmar(apps, None)

        def confirmada(user):
            return PerfilUsuario.objects.get(user=user).cuenta_confirmada

        assert confirmada(sin_confirmar) is False
        assert confirmada(eliminada_con_datos) is True
        assert confirmada(activa) is True
