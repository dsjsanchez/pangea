from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Case, DecimalField, ExpressionWrapper, F, Value, When
from django.db.models.functions import Round

from .models import PricingSettings, Product

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def global_percentage():
    return PricingSettings.objects.get(pk=1).global_percentage


def selling_price(cost, factor, product, percentage):
    product_percentage = product.markup_value if product.markup_type == Product.MarkupType.PERCENT else Decimal("0")
    fixed = product.markup_value * factor if product.markup_type == Product.MarkupType.FIXED else Decimal("0")
    return (cost + cost * (percentage + product_percentage) / HUNDRED + fixed).quantize(
        CENT, rounding=ROUND_HALF_UP,
    )


def selling_price_expression(percentage):
    price = F("market_selections__offer__unit_prices__price")
    factor = F("market_selections__offer__unit_prices__product_unit__sale_unit__factor")
    decimal = DecimalField(max_digits=30, decimal_places=8)
    product_percentage = Case(
        When(markup_type=Product.MarkupType.PERCENT, then=F("markup_value")),
        default=Value(Decimal("0")),
        output_field=decimal,
    )
    fixed = Case(
        When(markup_type=Product.MarkupType.FIXED, then=F("markup_value") * factor),
        default=Value(Decimal("0")),
        output_field=decimal,
    )
    return Round(
        ExpressionWrapper(
            price + price * (Value(percentage) + product_percentage) / Value(HUNDRED) + fixed,
            output_field=decimal,
        ),
        precision=2,
    )
