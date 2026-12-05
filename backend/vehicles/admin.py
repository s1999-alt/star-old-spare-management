from django.contrib import admin

from .models import Vehicle, VehicleDetail


@admin.register(VehicleDetail)
class VehicleDetailAdmin(admin.ModelAdmin):
    list_display = ['company', 'model', 'variant', 'year', 'fuel_type']
    list_filter = ['company', 'year', 'fuel_type']
    search_fields = ['company', 'model', 'variant']


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ['job_id', 'registration_number', 'detail', 'godown', 'broker', 'cut_type', 'status', 'inward_at']
    list_filter = ['cut_type', 'status', 'godown', 'detail__company', 'detail__year']
    search_fields = [
        'job_id', 'registration_number', 'chassis_number',
        'detail__company', 'detail__model', 'detail__variant',
    ]
    autocomplete_fields = ['detail']
    readonly_fields = ['job_id', 'created_by', 'deleted_by', 'created_at', 'updated_at']
