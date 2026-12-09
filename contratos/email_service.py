"""
Servicio centralizado de envío de correos electrónicos.
Usa la API HTTP de Resend (no SMTP, porque Render bloquea
los puertos SMTP 25/465/587).
"""

import os
import base64
import resend
from django.conf import settings
from django.template.loader import render_to_string
from django.contrib.auth.tokens import default_token_generator
from django.utils import timezone
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes

# Nombre visible del remitente. La dirección sale de DEFAULT_FROM_EMAIL
# hasta que el dominio contratarve.com esté verificado en Resend.
REMITENTE_NOMBRE = "Universitas - ContratarVE"

CONTACTO_EMAIL = "contacto@contratarve.com"
UNIVERSITAS_SERVICES_URL = "https://universitas.services/"
CONTRATARVE_PRO_WHATSAPP_URL = (
    "https://wa.me/584145253310?text=Hola%2C%20Julio.%20Uso%20ContratarVE"
    "%20Express%20y%20quiero%20agendar%20una%20demo%20de%20ContratarVE%20Pro"
    "%20para%20mi%20ente."
)
LOGO_PATH = "/img_app/contratarve-express-horizontal-blanco-1600px.png"


def _get_frontend_url():
    """Obtiene la URL del frontend desde las variables de entorno."""
    return os.environ.get(
        "FRONTEND_URL", "https://universitas-services-gcpe-hd31lcjin.vercel.app"
    ).rstrip("/")


def _get_backend_url():
    """Obtiene la URL del backend desde las variables de entorno."""
    return os.environ.get("BACKEND_URL", "http://localhost:8000")


def _get_from_email():
    """Obtiene el email remitente."""
    return os.environ.get("DEFAULT_FROM_EMAIL", "onboarding@resend.dev")


def _get_remitente():
    """Remitente completo: «Universitas - ContratarVE <dirección>»."""
    return f"{REMITENTE_NOMBRE} <{_get_from_email()}>"


def _contexto_base():
    """Datos que usan todas las plantillas (cabecera, pie y siguiente paso)."""
    frontend_url = _get_frontend_url()
    return {
        "frontend_url": frontend_url,
        "logo_url": f"{frontend_url}{LOGO_PATH}",
        "contacto_email": CONTACTO_EMAIL,
        "universitas_url": UNIVERSITAS_SERVICES_URL,
        "pro_url": CONTRATARVE_PRO_WHATSAPP_URL,
        "anio": timezone.now().year,
    }


def _describir_vigencia(segundos):
    """Convierte una duración en segundos en texto: «3 días», «1 hora», «5 minutos»."""
    for unidad, singular, plural in (
        (86400, "día", "días"),
        (3600, "hora", "horas"),
        (60, "minuto", "minutos"),
    ):
        if segundos >= unidad and segundos % unidad == 0:
            cantidad = segundos // unidad
            return f"{cantidad} {singular if cantidad == 1 else plural}"
    return f"{segundos // 60} minutos"


def _init_resend():
    """Configura la API key de Resend."""
    resend.api_key = os.environ.get("RESEND_API_KEY", "dummy-key")


def enviar_correo_activacion(user):
    """
    Envía un correo con un link para activar la cuenta.
    El link apunta directamente al endpoint del backend.
    """
    _init_resend()

    token = default_token_generator.make_token(user)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    backend_url = _get_backend_url()
    activation_link = f"{backend_url}/api/auth/activate/{uid}/{token}"

    html_content = render_to_string(
        "emails/activacion_cuenta.html",
        {
            **_contexto_base(),
            "nombre": user.first_name or user.email,
            "activation_link": activation_link,
            # El enlace usa default_token_generator, que vence según
            # PASSWORD_RESET_TIMEOUT.
            "vigencia": _describir_vigencia(settings.PASSWORD_RESET_TIMEOUT),
        },
    )

    resend.Emails.send(
        {
            "from": _get_remitente(),
            "to": [user.email],
            "subject": "Activa tu cuenta de ContratarVE Express",
            "html": html_content,
        }
    )


def enviar_correo_codigo_reset(user, codigo, vigencia_minutos):
    """
    Envía un correo HTML con el código OTP de 6 dígitos
    para restablecer la contraseña.
    """
    _init_resend()

    html_content = render_to_string(
        "emails/reset_password_otp.html",
        {
            **_contexto_base(),
            "nombre": user.first_name or user.email,
            "codigo": codigo,
            "vigencia": _describir_vigencia(vigencia_minutos * 60),
        },
    )

    resend.Emails.send(
        {
            "from": _get_remitente(),
            "to": [user.email],
            "subject": "Restablece tu contraseña de ContratarVE Express",
            "html": html_content,
        }
    )


def enviar_correo_con_pdf(
    user,
    asunto,
    plantilla,
    contexto,
    pdf_bytes,
    nombre_archivo,
    destinatario_email=None,
):
    """
    Envía un correo con un archivo PDF adjunto.
    Usado para enviar el manual de procedimientos y el reporte de compliance:
    cada uno tiene su plantilla (emails/envio_manual.html y
    emails/envio_compliance.html) y su contexto.
    Si se pasa destinatario_email, se envía a ese correo en vez del usuario.
    """
    _init_resend()

    email_destino = destinatario_email or user.email

    html_content = render_to_string(
        plantilla,
        {
            **_contexto_base(),
            **contexto,
            "nombre": user.first_name or user.email,
            "nombre_archivo": nombre_archivo,
        },
    )

    # Resend espera el contenido del adjunto en base64
    pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")

    resend.Emails.send(
        {
            "from": _get_remitente(),
            "to": [email_destino],
            "subject": asunto,
            "html": html_content,
            "attachments": [
                {
                    "filename": nombre_archivo,
                    "content": pdf_b64,
                }
            ],
        }
    )
