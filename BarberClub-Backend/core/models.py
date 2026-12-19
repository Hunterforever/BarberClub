import uuid
from django.db import models
from django.db.models.functions import Lower
from django.contrib.auth.models import AbstractUser


class Usuario(AbstractUser):
    ROLES = (
        ('CLIENTE', 'Cliente'),
        ('BARBERO', 'Especialista / Barbero'),
        ('RECEPCION', 'Recepción / Mostrador'),
        ('ADMIN', 'Administrador / Dueño'),
    )
    telefono = models.CharField(max_length=20, blank=True)
    rol = models.CharField(max_length=15, choices=ROLES, default='CLIENTE')
    acepta_promociones = models.BooleanField(default=False)
    fecha_aceptacion_promociones = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.rol})"


class Sucursal(models.Model):
    nombre = models.CharField(max_length=100)  # Ej: Las Condes — El Golf
    direccion = models.CharField(max_length=200)
    comuna = models.CharField(max_length=80)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'sucursal'
        verbose_name_plural = 'sucursales'

    def __str__(self):
        return f"{self.comuna} — {self.nombre}"

class CategoriaServicio(models.TextChoices):
    MASCULINO = "MASCULINO", "Masculino"
    FEMENINO = "FEMENINO", "Femenino"
    UNISEX = "UNISEX", "Unisex"
    RITUAL = "RITUAL", "Tratamiento"


class Especialista(models.Model):
    usuario = models.OneToOneField(Usuario, on_delete=models.PROTECT, related_name='perfil_especialista')
    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name='especialistas')
    especialidad = models.CharField(max_length=120)
    biografia = models.TextField(blank=True)
    anos_experiencia = models.PositiveIntegerField(default=1)
    porcentaje_comision = models.DecimalField(max_digits=5, decimal_places=2, default=50.00)

    def __str__(self):
        return f"{self.usuario.get_full_name()} ({self.sucursal.comuna})"


class Servicio(models.Model):
    nombre = models.CharField(max_length=100)  # Ej: Corte Clásico (30m), Corte y Barba (60m)
    duracion_minutos = models.PositiveIntegerField(default=30)
    precio = models.PositiveIntegerField()
    activo = models.BooleanField(default=True)
    descripcion = models.CharField(max_length=300, null = True)
    imagen = models.TextField(blank = True , null = True)
    categoria = models.CharField(max_length = 10, choices = CategoriaServicio.choices, default='UNISEX')

    def __str__(self):
        return f"{self.nombre} ({self.duracion_minutos} min - ${self.precio})"


class Cita(models.Model):
    ESTADOS = (
        ('PENDIENTE', 'Pendiente'),
        ('CONFIRMADA', 'Confirmada'),
        ('CANCELADA', 'Cancelada'),
        ('ATENDIDA', 'Atendida'),
        ('NO_SHOW', 'No-Show'),
    )
    cliente_nombre = models.CharField(max_length=120)
    cliente_telefono = models.CharField(max_length=20)
    cliente_correo = models.EmailField()
    especialista = models.ForeignKey(Especialista, on_delete=models.PROTECT, related_name='citas')
    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name='citas')
    servicio = models.ForeignKey(Servicio, on_delete=models.PROTECT, related_name='citas')
    fecha_hora = models.DateTimeField()
    fecha_cliente_dia = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=15, choices=ESTADOS, default='PENDIENTE')
    token_cancelacion = models.UUIDField(default=uuid.uuid4, editable=False)
    correo_confirmacion_enviado = models.BooleanField(default=False)
    fecha_correo_confirmacion = models.DateTimeField(null=True, blank=True)
    # Cumplimiento Ley N° 21.719 (HU-09)
    consentimiento_aceptado = models.BooleanField(default=False)
    fecha_consentimiento = models.DateTimeField(auto_now_add=True)
    version_politica = models.CharField(max_length=20, default='v1.0-2026')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['especialista', 'fecha_hora'],
                condition=~models.Q(estado='CANCELADA'),
                name='unique_bloque_activo_especialista'
            ),
            models.UniqueConstraint(
                Lower('cliente_correo'),
                'fecha_cliente_dia',
                condition=(
                    models.Q(fecha_cliente_dia__isnull=False)
                    & ~models.Q(estado='CANCELADA')
                ),
                name='unique_cliente_correo_dia_activo',
            ),
            models.UniqueConstraint(
                fields=['cliente_telefono', 'fecha_cliente_dia'],
                condition=(
                    models.Q(fecha_cliente_dia__isnull=False)
                    & ~models.Q(estado='CANCELADA')
                ),
                name='unique_cliente_telefono_dia_activo',
            ),
        ]

    def __str__(self):
        return f"Cita #{self.id} - {self.cliente_nombre} con {self.especialista}"

class Auditoria(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True)
    accion = models.CharField(max_length=120)
    motivo = models.TextField()
    metadata_json = models.JSONField(default=dict, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.fecha:%Y-%m-%d %H:%M}] {self.accion}"


class CuponBienvenida(models.Model):
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name='cupon_bienvenida',
    )
    codigo = models.CharField(max_length=45, unique=True)
    descuento_porcentaje = models.PositiveSmallIntegerField(default=10)
    fecha_emision = models.DateTimeField(auto_now_add=True)
    canjeado = models.BooleanField(default=False)
    fecha_canje = models.DateTimeField(null=True, blank=True)
    correo_enviado = models.BooleanField(default=False)
    fecha_envio_correo = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.codigo} ({self.usuario.username})"