from decimal import Decimal
from io import BytesIO
from urllib.error import URLError

import pytest
from django.contrib.auth.models import Group

from apps.common.exceptions import ConflictError, DomainError, ProviderError
from apps.delivery import services
from apps.delivery.models import Delivery, DeliveryDistanceTier, DeliveryEvent, DeliveryPricing
from apps.delivery.routes import RouteDistance, compute_route_distance
from apps.orders.models import Order

from . import factories
from .conftest import client_for
from .flows import add_to_cart, full_order, get_quote, place_order, send_webhook

pytestmark = pytest.mark.django_db


@pytest.fixture
def route_points(address):
    market = factories.make_market()
    market.latitude, market.longitude = Decimal("-2.100000"), Decimal("-79.900000")
    market.save()
    address.latitude, address.longitude = Decimal("-2.200000"), Decimal("-79.800000")
    address.save()
    return market, address


@pytest.mark.parametrize(
    ("meters", "subtotal", "expected", "truck_surcharge", "requires_truck"),
    [
        (10500, "499.99", "13.13", "0.00", False),
        (10500, "500.00", "33.13", "20.00", True),
    ],
)
def test_distance_fee_and_truck_threshold(route_points, meters, subtotal, expected, truck_surcharge, requires_truck):
    market, address = route_points
    DeliveryPricing.objects.filter(pk=1).update(method="PER_KM", price_per_km="1.25", truck_surcharge="20")
    route = RouteDistance(meters, (market.latitude, market.longitude), (address.latitude, address.longitude))
    fee, _, surcharge, needs_truck = services.compute_delivery_fee(address, market, Decimal(subtotal), route)
    assert fee == Decimal(expected)
    assert surcharge == Decimal(truck_surcharge)
    assert needs_truck is requires_truck


@pytest.mark.parametrize(("meters", "fee"), [(9999, "8.00"), (10000, "15.00"), (14999, "15.00")])
def test_distance_ranges_include_lower_exclude_upper(route_points, meters, fee):
    market, address = route_points
    DeliveryPricing.objects.filter(pk=1).update(method="RANGES")
    DeliveryDistanceTier.objects.create(max_km="10", fee="8")
    DeliveryDistanceTier.objects.create(max_km="15", fee="15")
    route = RouteDistance(meters, (market.latitude, market.longitude), (address.latitude, address.longitude))
    assert services.compute_delivery_fee(address, market, Decimal("10"), route)[0] == Decimal(fee)
    with pytest.raises(DomainError, match="No hay tarifa"):
        services.compute_delivery_fee(
            address, market, Decimal("10"), RouteDistance(15000, route.origin, route.destination),
        )


def test_routes_api_request_and_failures(route_points, settings, monkeypatch):
    market, address = route_points
    settings.GOOGLE_ROUTES_API_KEY = "test-key"
    monkeypatch.setattr("apps.delivery.routes.urlopen", lambda request, timeout: BytesIO(b'{"routes":[{"distanceMeters":12345}]}'))
    assert compute_route_distance(market, address).meters == 12345

    def failed(request, timeout):
        raise URLError("unavailable")

    monkeypatch.setattr("apps.delivery.routes.urlopen", failed)
    with pytest.raises(ProviderError, match="No se pudo calcular"):
        compute_route_distance(market, address)
    settings.GOOGLE_ROUTES_API_KEY = ""
    with pytest.raises(ProviderError, match="no está configurado"):
        compute_route_distance(market, address)


def test_route_delivery_requires_customer_location(auth_client, address, monkeypatch):
    market = factories.make_market()
    market.latitude, market.longitude = Decimal("-2.100000"), Decimal("-79.900000")
    market.save()
    DeliveryPricing.objects.filter(pk=1).update(method="PER_KM", price_per_km="1.00")
    add_to_cart(auth_client, factories.make_own_offer(market=market))
    response = get_quote(auth_client, address)
    assert response.status_code == 400
    assert response.data["code"] == "delivery_location_missing"


def test_delivery_rate_change_requires_new_quote(route_points, auth_client, monkeypatch):
    market, address = route_points
    DeliveryPricing.objects.filter(pk=1).update(method="PER_KM", price_per_km="1.00")
    add_to_cart(auth_client, factories.make_own_offer(market=market))

    def fake_route(current_market, current_address):
        return RouteDistance(
            10000,
            (current_market.latitude, current_market.longitude),
            (current_address.latitude, current_address.longitude),
        )

    monkeypatch.setattr(services, "compute_route_distance", fake_route)
    quote = get_quote(auth_client, address)
    assert quote.data["delivery_fee"] == "10.00"
    DeliveryPricing.objects.filter(pk=1).update(price_per_km="2.00")
    response = place_order(auth_client, quote.data["id"])
    assert response.status_code == 409 and response.data["code"] == "quote_outdated"
    assert response.data["details"]["quote"]["delivery_fee"] == "20.00"


@pytest.mark.django_db(transaction=True)
def test_route_delivery_is_quoted_and_revalidated_without_network_inside_order_transaction(
    route_points, auth_client, monkeypatch,
):
    from apps.catalog.models import PricingSettings

    market, address = route_points
    PricingSettings.objects.get_or_create(pk=1)
    DeliveryPricing.objects.get_or_create(pk=1)
    DeliveryPricing.objects.filter(pk=1).update(method="PER_KM", price_per_km="1.00", truck_surcharge="20")
    offer = factories.make_own_offer(price="250.00", stock=5, market=market)
    assert add_to_cart(auth_client, offer, 2).status_code == 201
    calls = []

    def fake_route(current_market, current_address):
        from django.db import connection

        assert not connection.in_atomic_block
        calls.append(True)
        return RouteDistance(
            12500,
            (current_market.latitude, current_market.longitude),
            (current_address.latitude, current_address.longitude),
        )

    monkeypatch.setattr(services, "compute_route_distance", fake_route)
    quote = get_quote(auth_client, address)
    assert quote.status_code == 201
    assert quote.data["delivery_fee"] == "32.50"
    assert quote.data["delivery_requires_truck"] is True
    assert quote.data["delivery_truck_surcharge"] == "20.00"
    order = place_order(auth_client, quote.data["id"])
    assert order.status_code == 201 and order.data["delivery_fee"] == "32.50"
    assert order.data["delivery_requires_truck"] is True
    assert order.data["delivery_truck_surcharge"] == "20.00"
    assert len(calls) == 2


@pytest.fixture
def paid(user, auth_client, address):
    offer = factories.make_own_offer(price="10.00", stock=5)
    order, attempt = full_order(auth_client, offer, address)
    send_webhook(attempt["reference"], amount=attempt["amount"])
    return Delivery.objects.get(order_id=order["id"])


@pytest.fixture
def courier():
    u = factories.make_user()
    u.groups.add(Group.objects.get_or_create(name="Courier")[0])
    return u


def test_delivery_happy_path_syncs_order_status(auth_client, paid, courier):
    staff = factories.make_user(is_staff=True)
    services.assign_courier(paid.pk, courier, staff)
    assert Delivery.objects.get(pk=paid.pk).status == "ASSIGNED"
    services.transition_delivery(paid.pk, "PICKED_UP", staff)
    assert Order.objects.get(pk=paid.order_id).status == "OUT_FOR_DELIVERY"
    services.transition_delivery(paid.pk, "DELIVERED", staff)
    order = Order.objects.get(pk=paid.order_id)
    assert order.status == "DELIVERED"
    data = auth_client.get(f"/api/v1/orders/{order.pk}/delivery/").data
    assert data["status"] == "DELIVERED"
    assert [e["status"] for e in data["events"]] == ["PENDING", "ASSIGNED", "PICKED_UP", "DELIVERED"]
    assert "courier" not in data  # no se expone al repartidor
    assert order.history.filter(actor=staff).count() == 2  # actor registrado


def test_invalid_transitions_are_rejected(paid, courier):
    with pytest.raises(ConflictError):
        services.transition_delivery(paid.pk, "DELIVERED")  # PENDING -> DELIVERED
    with pytest.raises(ConflictError):
        services.transition_delivery(paid.pk, "PICKED_UP")  # sin asignar
    services.assign_courier(paid.pk, courier)
    services.transition_delivery(paid.pk, "CANCELLED")
    with pytest.raises(ConflictError):
        services.transition_delivery(paid.pk, "ASSIGNED")  # terminal


def test_only_active_couriers_can_be_assigned(paid):
    with pytest.raises(DomainError):
        services.assign_courier(paid.pk, factories.make_user())


def test_failed_delivery_can_be_reassigned_and_incidents_are_recorded(paid, courier):
    staff = factories.make_user(is_staff=True)
    services.assign_courier(paid.pk, courier, staff)
    services.transition_delivery(paid.pk, "PICKED_UP", staff)
    services.transition_delivery(paid.pk, "FAILED", staff, "cliente ausente")
    services.add_incident(paid.pk, "Cliente no contestó", staff)
    services.assign_courier(paid.pk, courier, staff)
    assert Delivery.objects.get(pk=paid.pk).status == "ASSIGNED"
    assert DeliveryEvent.objects.filter(kind="INCIDENT").count() == 1


def test_customer_view_hides_incident_notes(auth_client, paid):
    services.add_incident(paid.pk, "nota interna", None)
    r = auth_client.get(f"/api/v1/orders/{paid.order_id}/delivery/")
    assert all(e["status"] for e in r.data["events"]) and "nota interna" not in str(r.data)


def test_delivery_not_visible_before_payment_or_to_others(auth_client, address):
    offer = factories.make_own_offer(stock=3)
    order, _ = full_order(auth_client, offer, address)
    assert auth_client.get(f"/api/v1/orders/{order['id']}/delivery/").status_code == 404
    other = client_for(factories.make_user())
    assert other.get(f"/api/v1/orders/{order['id']}/delivery/").status_code == 404
