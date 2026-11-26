import pytest
from django.contrib.auth.models import Group

from apps.common.exceptions import ConflictError, DomainError
from apps.delivery import services
from apps.delivery.models import Delivery, DeliveryEvent
from apps.orders.models import Order

from . import factories
from .conftest import client_for
from .flows import full_order, send_webhook

pytestmark = pytest.mark.django_db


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
