from django.db import migrations, models


def marcar_cuentas_sin_confirmar(apps, schema_editor):
    """Marca como sin confirmar las cuentas inactivas que nunca usaron la app.

    Una cuenta sin confirmar y una eliminada (soft delete) tienen las dos
    is_active=False. Solo se marcan las que no tienen proveedores, manuales
    ni compliance, para no tocar nunca una cuenta eliminada con datos.
    """
    PerfilUsuario = apps.get_model("contratos", "PerfilUsuario")
    Proveedor = apps.get_model("contratos", "Proveedor")
    ManualConfiguracion = apps.get_model("contratos", "ManualConfiguracion")
    ComplianceExpediente = apps.get_model("contratos", "ComplianceExpediente")

    con_datos = (
        set(Proveedor.objects.values_list("creado_por_id", flat=True))
        | set(ManualConfiguracion.objects.values_list("usuario_id", flat=True))
        | set(ComplianceExpediente.objects.values_list("usuario_revisor_id", flat=True))
    )

    PerfilUsuario.objects.filter(
        user__is_active=False,
        user__is_staff=False,
        user__is_superuser=False,
    ).exclude(user_id__in=con_datos).update(cuenta_confirmada=False)


class Migration(migrations.Migration):
    dependencies = [
        ("contratos", "0004_notacrm"),
    ]

    operations = [
        migrations.AddField(
            model_name="perfilusuario",
            name="cuenta_confirmada",
            field=models.BooleanField(default=True, verbose_name="Correo confirmado"),
        ),
        migrations.RunPython(marcar_cuentas_sin_confirmar, migrations.RunPython.noop),
    ]
