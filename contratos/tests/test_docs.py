"""
Tests para la documentación de la API:
- El esquema OpenAPI se genera sin errores
- La página de Swagger carga
"""

import pytest


pytestmark = pytest.mark.django_db


class TestDocumentacionApi:
    """Tests para /api/openapi.json y /api/docs"""

    def test_esquema_openapi_se_genera(self, client):
        """El esquema OpenAPI responde 200 e incluye las rutas de la API.

        Falla si se instala una combinación incompatible de django-ninja y
        django-ninja-extra (pasó con django-ninja 1.8.0).
        """
        response = client.get("/api/openapi.json")
        assert response.status_code == 200
        rutas = response.json()["paths"]
        assert "/api/auth/register" in rutas
        assert "/api/me" in rutas

    def test_swagger_carga(self, client):
        """La página de Swagger responde 200."""
        response = client.get("/api/docs")
        assert response.status_code == 200
