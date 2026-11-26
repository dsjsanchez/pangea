from rest_framework import serializers

from .models import Delivery, DeliveryEvent


class DeliveryEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryEvent
        fields = ["status", "created_at"]


class DeliverySerializer(serializers.ModelSerializer):
    """Vista del cliente: sin datos del repartidor ni notas internas de incidencias."""

    events = serializers.SerializerMethodField()

    class Meta:
        model = Delivery
        fields = ["status", "fee", "assigned_at", "picked_up_at", "delivered_at", "events"]

    def get_events(self, obj) -> list[dict]:
        qs = obj.events.filter(kind=DeliveryEvent.Kind.STATUS).order_by("created_at", "id")
        return DeliveryEventSerializer(qs, many=True).data
