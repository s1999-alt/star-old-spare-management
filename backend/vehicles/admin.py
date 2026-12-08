from django.contrib import admin

from .models import Vehicle, VehicleDetail, VehicleNote


@admin.register(VehicleDetail)
class VehicleDetailAdmin(admin.ModelAdmin):
    list_display = ['company', 'model', 'variant', 'year', 'fuel_type']
    list_filter = ['company', 'year', 'fuel_type']
    search_fields = ['company', 'model', 'variant']


class VehicleNoteInline(admin.TabularInline):
    model = VehicleNote
    extra = 1
    readonly_fields = ['author', 'created_at']


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    inlines = [VehicleNoteInline]
    list_display = ['job_id', 'registration_number', 'detail', 'godown', 'broker', 'cut_type', 'status', 'inward_at']
    list_filter = ['cut_type', 'status', 'godown', 'detail__company', 'detail__year']
    search_fields = [
        'job_id', 'registration_number', 'chassis_number',
        'detail__company', 'detail__model', 'detail__variant',
    ]
    autocomplete_fields = ['detail']
    readonly_fields = ['job_id', 'created_by', 'deleted_by', 'created_at', 'updated_at']

    def save_formset(self, request, form, formset, change):
        for obj in formset.save(commit=False):
            if isinstance(obj, VehicleNote) and obj.pk is None:
                obj.author = request.user
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()
        formset.save_m2m()
