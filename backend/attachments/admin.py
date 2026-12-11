from django.contrib import admin

from .models import Attachment


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'vehicle', 'kind', 'category', 'created_at']
    list_filter = ['kind', 'category']
    search_fields = ['name', 'vehicle__job_id', 'vehicle__registration_number']
    autocomplete_fields = ['vehicle']
    readonly_fields = ['uploaded_by', 'created_at']

    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)
