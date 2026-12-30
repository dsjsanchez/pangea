import django.core.validators
from django.db import migrations, models
from django.db.models import Q


def create_pricing_settings(apps, schema_editor):
    PricingSettings = apps.get_model("catalog", "PricingSettings")
    PricingSettings.objects.using(schema_editor.connection.alias).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_store_single_market"),
    ]

    operations = [
        migrations.CreateModel(
            name="PricingSettings",
            fields=[
                ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                (
                    "global_percentage",
                    models.DecimalField(
                        decimal_places=2,
                        default=0,
                        help_text="Porcentaje agregado al precio del proveedor para todos los productos. Ejemplo: 10 = 10%.",
                        max_digits=7,
                        validators=[django.core.validators.MinValueValidator(0)],
                        verbose_name="Porcentaje general",
                    ),
                ),
            ],
            options={
                "verbose_name": "configuración general de ganancias",
                "verbose_name_plural": "configuración general de ganancias",
                "constraints": [
                    models.CheckConstraint(condition=Q(id=1), name="pricing_settings_singleton"),
                    models.CheckConstraint(condition=Q(global_percentage__gte=0), name="pricing_global_nonnegative"),
                ],
            },
        ),
        migrations.AddField(
            model_name="product",
            name="markup_type",
            field=models.CharField(
                choices=[("PERCENT", "Porcentaje"), ("FIXED", "Valor fijo por unidad base")],
                default="PERCENT", max_length=7, verbose_name="Tipo de ganancia",
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="markup_value",
            field=models.DecimalField(
                decimal_places=2, default=0,
                help_text="Porcentaje (10 = 10%) o dólares por unidad base, según el tipo seleccionado.",
                max_digits=12, validators=[django.core.validators.MinValueValidator(0)],
                verbose_name="Ganancia del producto",
            ),
        ),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.CheckConstraint(condition=Q(markup_value__gte=0), name="product_markup_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.CheckConstraint(
                condition=Q(markup_type__in=["PERCENT", "FIXED"]), name="product_markup_type_valid",
            ),
        ),
        migrations.RunPython(create_pricing_settings, migrations.RunPython.noop),
    ]
