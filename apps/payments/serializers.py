from rest_framework import serializers

from .models import PaymentAttempt


class PaymentAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentAttempt
        fields = [
            "id",
            "provider",
            "reference",
            "amount",
            "currency",
            "status",
            "checkout_url",
            "instructions",
            "receipt",
            "expires_at",
            "created_at",
            "updated_at",
        ]


class PaymentCreateSerializer(serializers.Serializer):
    provider = serializers.CharField(required=False, max_length=32)


class ReceiptUploadSerializer(serializers.Serializer):
    receipt = serializers.FileField()


class WebhookResponseSerializer(serializers.Serializer):
    result = serializers.CharField()
