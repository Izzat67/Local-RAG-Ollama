from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    owner_email = serializers.CharField(source="owner.email", read_only=True)

    class Meta:
        model = Document
        fields = ["id", "filename", "page_count", "status", "error", "created_at", "owner_email"]


class QuestionSerializer(serializers.Serializer):
    # The cap keeps the question and five chunks inside the model's context.
    question = serializers.CharField(max_length=2000)
