from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    owner_email = serializers.CharField(source="owner.email", read_only=True)
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = ["id", "filename", "page_count", "status", "error", "created_at", "owner_email", "is_mine"]

    def get_is_mine(self, document):
        return document.owner_id == self.context["request"].user.pk


class QuestionSerializer(serializers.Serializer):
    # The cap keeps the question and five chunks inside the model's context.
    question = serializers.CharField(max_length=2000)
