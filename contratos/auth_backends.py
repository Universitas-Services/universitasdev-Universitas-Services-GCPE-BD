"""
Backend de autenticación que acepta el correo sin distinguir mayúsculas.

En el login, el teclado del móvil suele poner la primera letra en mayúscula
(«Karina@...») y Django compara el username de forma exacta, así que el
usuario recibía «credenciales inválidas» aunque la contraseña fuera buena.
"""

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User


def buscar_usuario_por_correo(correo, campo="email"):
    """Usuario cuyo correo (o username) coincide sin distinguir mayúsculas.

    Si hay coincidencia exacta, gana. Si solo hay coincidencias que difieren
    en mayúsculas y son varias, no se elige ninguna.
    """
    if not correo:
        return None
    correo = correo.strip()
    exacto = User.objects.filter(**{campo: correo}).first()
    if exacto:
        return exacto
    candidatos = list(User.objects.filter(**{f"{campo}__iexact": correo})[:2])
    return candidatos[0] if len(candidatos) == 1 else None


class CorreoSinMayusculasBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if username is None or password is None:
            return None
        user = buscar_usuario_por_correo(username, campo="username")
        if user is None:
            # Mismo coste que con un usuario real, para no delatar cuáles existen.
            User().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
