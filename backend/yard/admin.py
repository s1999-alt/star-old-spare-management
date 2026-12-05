from django.contrib import admin

from .models import Godown


@admin.register(Godown)
class GodownAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'manager_name', 'manager_phone', 'deleted_at']
    list_filter = [('deleted_at', admin.EmptyFieldListFilter)]
    search_fields = ['name', 'address', 'manager_name', 'manager_phone']
    readonly_fields = ['deleted_by', 'created_at', 'updated_at']
