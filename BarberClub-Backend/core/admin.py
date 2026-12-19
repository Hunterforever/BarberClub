from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils import timezone
from .models import (
    Usuario, Sucursal, Especialista, Servicio, Cita, Auditoria, CuponBienvenida,
)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = (
        'username', 'first_name', 'email', 'telefono', 'rol', 'is_active',
        'is_staff', 'acepta_promociones', 'password_configurada',
    )
    list_filter = ('rol', 'is_active', 'is_staff', 'acepta_promociones')
    search_fields = ('username', 'first_name', 'email', 'telefono')
    ordering = ('-date_joined',)

    @admin.display(boolean=True, description='Contraseña configurada')
    def password_configurada(self, obj):
        return obj.has_usable_password()


admin.site.register([Sucursal, Especialista, Servicio, Cita, Auditoria])


@admin.register(CuponBienvenida)
class CuponBienvenidaAdmin(admin.ModelAdmin):
    list_display = (
        'codigo', 'usuario', 'descuento_porcentaje', 'canjeado',
        'fecha_canje', 'correo_enviado',
    )
    list_filter = ('canjeado', 'correo_enviado', 'fecha_emision')
    search_fields = ('codigo', 'usuario__username', 'usuario__email')
    readonly_fields = (
        'usuario', 'codigo', 'descuento_porcentaje', 'fecha_emision',
        'fecha_canje', 'correo_enviado', 'fecha_envio_correo',
    )

    def save_model(self, request, obj, form, change):
        if obj.canjeado and obj.fecha_canje is None:
            obj.fecha_canje = timezone.now()
        elif not obj.canjeado:
            obj.fecha_canje = None
        super().save_model(request, obj, form, change)