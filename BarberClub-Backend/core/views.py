import logging
import smtplib
import uuid
from urllib.parse import quote
from zoneinfo import ZoneInfo
from django.db import transaction, IntegrityError
from django.db.models import Q
from datetime import datetime, time, timedelta
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.conf import settings
from django.core.mail import send_mail
from django.core.mail.message import BadHeaderError
from django.core.validators import validate_email
from django.core import signing
from django.core.signing import BadSignature
from django.utils.encoding import force_bytes
from django.utils import timezone
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import AnonRateThrottle
from rest_framework.response import Response
from rest_framework.generics import ListAPIView
from .models import (
    Sucursal, Especialista, Servicio, Cita, Auditoria, Usuario, CuponBienvenida,
)
from .serializers import (
    SucursalSerializer, EspecialistaSerializer, ServicioSerializer,
    CitaSerializer
)

SUCURSALES_VECINAS = {
    'Providencia': 'Vitacura',
    'Vitacura': 'Providencia',
    'Las Condes': 'Lo Barnechea',
    'Lo Barnechea': 'Las Condes',
}

logger = logging.getLogger(__name__)


def enviar_cupon_bienvenida(cupon):
    if settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
        logger.warning(
            'No se envió el cupón %s porque el correo SMTP no está configurado.',
            cupon.pk,
        )
        return False

    usuario = cupon.usuario
    nombre = usuario.first_name or usuario.username
    mensaje = (
        f'Hola {nombre}:\n\n'
        'Gracias por preferir BarberClub. ¡Ganaste un 10% de descuento en tu próximo corte!\n\n'
        f'Tu código de descuento es: {cupon.codigo}\n'
        'Vigencia: sin vencimiento, válido para un solo corte.\n\n'
        'Presenta este código en tu atelier antes de pagar. El equipo lo validará manualmente '
        'hasta que esté disponible el módulo de caja.\n\n'
        '¡Te esperamos!\n'
        'Equipo BarberClub'
    )
    try:
        enviados = send_mail(
            subject='¡Ganaste un 10% de descuento en tu próximo corte! - BarberClub',
            message=mensaje,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[usuario.email],
            fail_silently=False,
        )
    except (BadHeaderError, OSError, smtplib.SMTPException):
        logger.exception('No se pudo enviar el cupón de bienvenida %s.', cupon.pk)
        return False

    if not enviados:
        logger.error('El backend de correo no envió el cupón de bienvenida %s.', cupon.pk)
        return False

    cupon.correo_enviado = True
    cupon.fecha_envio_correo = timezone.now()
    cupon.save(update_fields=['correo_enviado', 'fecha_envio_correo'])
    return True


def emitir_cupon_bienvenida(usuario):
    cupon, creado = CuponBienvenida.objects.get_or_create(
        usuario=usuario,
        defaults={'codigo': f"BARBER10-{uuid.uuid4().hex.upper()}"},
    )
    if creado:
        enviar_cupon_bienvenida(cupon)
    return cupon


def enviar_confirmacion_cita(cita):
    if settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
        logger.warning(
            'No se envió la confirmación de la cita %s porque el correo SMTP no está configurado.',
            cita.pk,
        )
        return False

    token = signing.dumps(
        {'cita_id': cita.pk, 'nonce': str(cita.token_cancelacion)},
        salt='barberclub.cita.cancelacion',
    )
    enlace_cancelacion = (
        f'{settings.FRONTEND_BASE_URL}/cancelar-cita?token={quote(token)}'
    )
    fecha_hora = timezone.localtime(
        cita.fecha_hora,
        ZoneInfo('America/Santiago'),
    )
    nombre = cita.cliente_nombre.split()[0]
    mensaje = (
        f'Hola {nombre}:\n\n'
        'Tu hora en BarberClub quedó confirmada.\n\n'
        f'Servicio: {cita.servicio.nombre}\n'
        f'Sucursal: {cita.sucursal.comuna} — {cita.sucursal.nombre}\n'
        f'Profesional: {cita.especialista.usuario.get_full_name()}\n'
        f'Fecha: {fecha_hora:%d/%m/%Y}\n'
        f'Hora: {fecha_hora:%H:%M} (hora de Santiago)\n\n'
        'Si no puedes asistir, puedes cancelar la reserva desde este enlace '
        f'antes de la hora de inicio de la cita:\n{enlace_cancelacion}\n\n'
        'El enlace abrirá una página para confirmar la cancelación; la cita no '
        'se cancelará solo por abrirlo.\n\n'
        '¡Te esperamos!\n'
        'Equipo BarberClub'
    )
    try:
        enviados = send_mail(
            subject='Tu hora está confirmada - BarberClub',
            message=mensaje,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[cita.cliente_correo],
            fail_silently=False,
        )
    except (BadHeaderError, OSError, smtplib.SMTPException):
        logger.exception('No se pudo enviar la confirmación de la cita %s.', cita.pk)
        return False

    if not enviados:
        logger.error('El backend de correo no envió la confirmación de la cita %s.', cita.pk)
        return False

    cita.correo_confirmacion_enviado = True
    cita.fecha_correo_confirmacion = timezone.now()
    cita.save(update_fields=['correo_confirmacion_enviado', 'fecha_correo_confirmacion'])
    return True


def enviar_cancelacion_cita(cita):
    if settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
        logger.warning(
            'No se envió la cancelación de la cita %s porque el correo SMTP no está configurado.',
            cita.pk,
        )
        return False

    fecha_hora = timezone.localtime(
        cita.fecha_hora,
        ZoneInfo('America/Santiago'),
    )
    nombre = cita.cliente_nombre.split()[0]
    mensaje = (
        f'Hola {nombre}:\n\n'
        'Tu cita en BarberClub fue cancelada correctamente.\n\n'
        f'Servicio: {cita.servicio.nombre}\n'
        f'Sucursal: {cita.sucursal.comuna} — {cita.sucursal.nombre}\n'
        f'Profesional: {cita.especialista.usuario.get_full_name()}\n'
        f'Fecha: {fecha_hora:%d/%m/%Y}\n'
        f'Hora: {fecha_hora:%H:%M} (hora de Santiago)\n\n'
        'Si no solicitaste esta cancelación, contacta directamente a la sucursal.\n\n'
        'Equipo BarberClub'
    )
    try:
        enviados = send_mail(
            subject='Tu cita fue cancelada - BarberClub',
            message=mensaje,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[cita.cliente_correo],
            fail_silently=False,
        )
    except (BadHeaderError, OSError, smtplib.SMTPException):
        logger.exception('No se pudo enviar la cancelación de la cita %s.', cita.pk)
        return False

    if not enviados:
        logger.error('El backend de correo no envió la cancelación de la cita %s.', cita.pk)
        return False

    return True


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def auth_register(request):
    if request.method != 'POST':
        return Response({'detail': 'Método no permitido.'}, status=status.HTTP_405_METHOD_NOT_ALLOWED)
    username = str(request.data.get('username', '')).strip()
    email = str(request.data.get('email', '')).strip().lower()
    password = str(request.data.get('password', ''))
    first_name = str(request.data.get('first_name', '')).strip()
    telefono = str(request.data.get('telefono', '')).strip()
    acepta_promociones = request.data.get('acepta_promociones', False)
    if not username or not email or not password:
        return Response({'detail': 'Usuario, correo y contraseña son obligatorios.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        validate_email(email)
    except DjangoValidationError as exc:
        return Response({'detail': exc.messages}, status=status.HTTP_400_BAD_REQUEST)
    if not isinstance(acepta_promociones, bool):
        return Response({'detail': 'La preferencia de promociones debe ser verdadera o falsa.'}, status=status.HTTP_400_BAD_REQUEST)
    if len(first_name) < 3 or not all(char.isalpha() or char.isspace() for char in first_name):
        return Response({'detail': 'El nombre completo debe contener solo letras y tener al menos 3 caracteres.'}, status=status.HTTP_400_BAD_REQUEST)
    import re
    if telefono and not re.fullmatch(r'\+569[0-9]{8}', telefono):
        return Response({'detail': 'El teléfono debe usar el formato chileno +569 seguido de 8 dígitos.'}, status=status.HTTP_400_BAD_REQUEST)
    if Usuario.objects.filter(username=username).exists():
        return Response({'detail': 'El usuario ya existe.'}, status=status.HTTP_409_CONFLICT)
    if Usuario.objects.filter(email=email).exists():
        return Response({'detail': 'El correo ya está registrado.'}, status=status.HTTP_409_CONFLICT)
    usuario = Usuario(
        username=username,
        email=email,
        first_name=first_name,
        telefono=telefono,
        rol='CLIENTE',
        acepta_promociones=acepta_promociones,
        fecha_aceptacion_promociones=timezone.now() if acepta_promociones else None,
    )
    try:
        validate_password(password, usuario)
    except DjangoValidationError as exc:
        return Response({'detail': exc.messages}, status=status.HTTP_400_BAD_REQUEST)
    usuario.set_password(password)
    usuario.save()
    if acepta_promociones:
        emitir_cupon_bienvenida(usuario)
    login(request, usuario)
    return Response(auth_user_data(usuario), status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def auth_login(request):
    if request.method != 'POST':
        return Response({'detail': 'Método no permitido.'}, status=status.HTTP_405_METHOD_NOT_ALLOWED)
    usuario = authenticate(
        request,
        username=str(request.data.get('username', '')).strip(),
        password=str(request.data.get('password', '')),
    )
    if usuario is None:
        return Response({'detail': 'Credenciales inválidas.'}, status=status.HTTP_401_UNAUTHORIZED)
    login(request, usuario)
    return Response(auth_user_data(usuario))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def auth_logout(request):
    if request.method != 'POST':
        return Response({'detail': 'Método no permitido.'}, status=status.HTTP_405_METHOD_NOT_ALLOWED)
    logout(request)
    return Response({'detail': 'Sesión cerrada.'})


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def auth_me(request):
    if not request.user.is_authenticated:
        return Response({'authenticated': False}, status=status.HTTP_200_OK)
    return Response({'authenticated': True, **auth_user_data(request.user)})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def auth_update_promotions(request):
    acepta_promociones = request.data.get('acepta_promociones')
    if not isinstance(acepta_promociones, bool):
        return Response(
            {'detail': 'La preferencia de promociones debe ser verdadera o falsa.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    usuario = request.user
    usuario.acepta_promociones = acepta_promociones
    usuario.fecha_aceptacion_promociones = timezone.now() if acepta_promociones else None
    usuario.save(update_fields=['acepta_promociones', 'fecha_aceptacion_promociones'])
    if acepta_promociones:
        emitir_cupon_bienvenida(usuario)
    return Response(auth_user_data(usuario))


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def password_reset_request(request):
    email = str(request.data.get('email', '')).strip().lower()
    if not email:
        return Response({'detail': 'Ingrese el correo electrónico.'}, status=status.HTTP_400_BAD_REQUEST)

    usuario = Usuario.objects.filter(email__iexact=email, is_active=True).first()
    if usuario:
        token = PasswordResetTokenGenerator().make_token(usuario)
        uid = urlsafe_base64_encode(force_bytes(usuario.pk))
        frontend_url = str(request.data.get('frontend_url', 'http://127.0.0.1:5173')).rstrip('/')
        reset_url = f"{frontend_url}/?reset=1&uid={uid}&token={token}"
        try:
            send_mail(
                subject='Restablecer contraseña - BarberClub',
                message=(
                'Solicitaste restablecer tu contraseña de BarberClub.\n\n'
                f'Abre este enlace: {reset_url}\n\n'
                'Si no solicitaste este cambio, puedes ignorar el correo.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[usuario.email],
                fail_silently=False,
            )
        except smtplib.SMTPServerDisconnected:
            logger.exception(
                'Gmail cerró la conexión durante la autenticación de la cuenta %s.',
                usuario.pk,
            )
            return Response(
                {
                    'detail': (
                        'Gmail cerró la conexión durante el inicio de sesión. '
                        'Verifica el correo y la contraseña de aplicación.'
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except (BadHeaderError, OSError, smtplib.SMTPException):
            logger.exception(
                'No se pudo enviar el enlace de recuperación de la cuenta %s.',
                usuario.pk,
            )
            return Response(
                {
                    'detail': (
                        'No se pudo conectar al servidor de correo. '
                        'Revisa la configuración SMTP e inténtalo nuevamente.'
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
    return Response({
        'detail': 'Si el correo existe, recibirás un enlace para restablecer la contraseña.'
    })


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def password_reset_confirm(request):
    uid = str(request.data.get('uid', '')).strip()
    token = str(request.data.get('token', '')).strip()
    password = str(request.data.get('password', ''))
    try:
        user_id = urlsafe_base64_decode(uid).decode()
        usuario = Usuario.objects.get(pk=user_id)
    except (Usuario.DoesNotExist, ValueError, TypeError, OverflowError):
        return Response({'detail': 'El enlace no es válido.'}, status=status.HTTP_400_BAD_REQUEST)

    if not PasswordResetTokenGenerator().check_token(usuario, token):
        return Response({'detail': 'El enlace expiró o ya fue utilizado.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        validate_password(password, usuario)
    except DjangoValidationError as exc:
        return Response({'detail': exc.messages}, status=status.HTTP_400_BAD_REQUEST)
    usuario.set_password(password)
    usuario.save(update_fields=['password'])
    return Response({'detail': 'Contraseña restablecida correctamente.'})


def auth_user_data(usuario):
    datos = {
        'id': usuario.id,
        'username': usuario.username,
        'email': usuario.email,
        'first_name': usuario.first_name,
        'telefono': usuario.telefono,
        'rol': usuario.rol,
        'acepta_promociones': usuario.acepta_promociones,
    }
    try:
        cupon = usuario.cupon_bienvenida
    except CuponBienvenida.DoesNotExist:
        return datos

    datos['cupon_bienvenida'] = {
        'codigo': cupon.codigo,
        'descuento_porcentaje': cupon.descuento_porcentaje,
        'canjeado': cupon.canjeado,
        'correo_enviado': cupon.correo_enviado,
    }
    return datos


class SucursalViewSet(viewsets.ModelViewSet):
    queryset = Sucursal.objects.filter(activa=True)
    serializer_class = SucursalSerializer


class EspecialistaViewSet(viewsets.ModelViewSet):
    queryset = Especialista.objects.select_related('usuario', 'sucursal').all()
    serializer_class = EspecialistaSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        sucursal_id = self.request.query_params.get('sucursal')
        if sucursal_id:
            qs = qs.filter(sucursal_id=sucursal_id)
        return qs


class ServicioViewSet(viewsets.ModelViewSet):
    queryset = Servicio.objects.all()
    serializer_class = ServicioSerializer

    @action(detail=False, methods=['get'])
    def active(self, request):
        servicios = Servicio.objects.filter(
            activo=True
        )

        serializer = self.get_serializer(
            servicios,
            many=True
        )
        return Response(serializer.data)



class CitaViewSet(viewsets.ModelViewSet):
    queryset = Cita.objects.select_related('especialista__usuario', 'sucursal', 'servicio').all().order_by('fecha_hora')
    serializer_class = CitaSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if not self.request.user.is_authenticated:
            return qs.none()
        if self.request.user.rol in ('ADMIN', 'RECEPCION'):
            return qs
        if self.request.user.rol == 'BARBERO':
            return qs.filter(especialista__usuario=self.request.user)
        return qs.filter(cliente_correo__iexact=self.request.user.email)

    def perform_create(self, serializer):
        fecha_hora = serializer.validated_data['fecha_hora']
        fecha_cliente_dia = timezone.localtime(
            fecha_hora,
            ZoneInfo('America/Santiago'),
        ).date()
        cita = serializer.save(
            estado='CONFIRMADA',
            fecha_cliente_dia=fecha_cliente_dia,
        )
        Auditoria.objects.create(
            usuario=self.request.user if self.request.user.is_authenticated else None,
            accion='CITA_CREADA',
            motivo='Reserva creada desde el sitio público',
            metadata_json={
                'cita_id': cita.id,
                'ip': self.request.META.get('REMOTE_ADDR', ''),
                'consentimiento': cita.consentimiento_aceptado,
            },
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        especialista = serializer.validated_data['especialista']
        fecha_hora = serializer.validated_data['fecha_hora']
        sucursal = serializer.validated_data['sucursal']
        cliente_correo = serializer.validated_data['cliente_correo'].lower()
        cliente_telefono = serializer.validated_data['cliente_telefono']
        zona_santiago = ZoneInfo('America/Santiago')
        fecha_cliente_dia = timezone.localtime(
            fecha_hora,
            zona_santiago,
        ).date()
        inicio_dia = timezone.make_aware(
            datetime.combine(fecha_cliente_dia, time.min),
            zona_santiago,
        )
        fin_dia = timezone.make_aware(
            datetime.combine(fecha_cliente_dia + timedelta(days=1), time.min),
            zona_santiago,
        )

        conflicto_personal = Cita.objects.select_for_update().filter(
            Q(cliente_correo__iexact=cliente_correo)
            | Q(cliente_telefono=cliente_telefono),
            fecha_hora__gte=inicio_dia,
            fecha_hora__lt=fin_dia,
        ).exclude(estado='CANCELADA').exists()
        if conflicto_personal:
            return Response({
                'detail': 'Ya tienes una reserva para ese día. Solo se permite una cita por persona al día.',
                'sugerencia_sucursal_cercana': [],
            }, status=status.HTTP_409_CONFLICT)

        # Bloqueo atómico para evitar doble reserva simultánea (RNF-04)
        conflicto = Cita.objects.select_for_update().filter(
            especialista=especialista,
            fecha_hora=fecha_hora
        ).exclude(estado='CANCELADA').exists()

        if conflicto:
            comuna_vecina = SUCURSALES_VECINAS.get(sucursal.comuna)
            alternativas = []
            if comuna_vecina:
                esps_vecinos = Especialista.objects.filter(sucursal__comuna=comuna_vecina)
                for esp in esps_vecinos:
                    ocupado = Cita.objects.filter(
                        especialista=esp, fecha_hora=fecha_hora
                    ).exclude(estado='CANCELADA').exists()
                    if not ocupado:
                        alternativas.append({
                            'especialista_id': esp.id,
                            'especialista': esp.usuario.get_full_name(),
                            'sucursal_id': esp.sucursal.id,
                            'sucursal': f"{esp.sucursal.comuna} — {esp.sucursal.nombre}",
                            'fecha_hora': fecha_hora
                        })

            return Response({
                'error': 'El bloque horario ya no está disponible en esta sucursal.',
                'sugerencia_sucursal_cercana': alternativas
            }, status=status.HTTP_409_CONFLICT)

        try:
            self.perform_create(serializer)
        except IntegrityError:
            return Response(
                {'detail': 'El horario o el límite de una reserva diaria ya está ocupado.'},
                status=status.HTTP_409_CONFLICT,
            )
        cita = serializer.instance
        response_data = serializer.data
        response_data['correo_enviado'] = False
        transaction.on_commit(
            lambda: response_data.update(
                correo_enviado=enviar_confirmacion_cita(cita)
            )
        )
        return Response(response_data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def disponibilidad(self, request):
        especialista_id = request.query_params.get('especialista')
        fecha = request.query_params.get('fecha')
        if not especialista_id or not fecha:
            return Response({'detail': 'Se requieren especialista y fecha.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            inicio = datetime.strptime(fecha, '%Y-%m-%d')
            fin = inicio + timedelta(days=1)
        except ValueError:
            return Response({'detail': 'Formato de fecha inválido.'}, status=status.HTTP_400_BAD_REQUEST)
        ocupados = Cita.objects.filter(
            especialista_id=especialista_id,
            fecha_hora__gte=inicio,
            fecha_hora__lt=fin,
        ).exclude(estado='CANCELADA').values_list('fecha_hora', flat=True)
        bloques = sorted({
            cita.strftime('%H:%M')
            for cita in ocupados
        })
        return Response({'bloques_ocupados': bloques})

    @action(detail=True, methods=['post'])
    def confirmar(self, request, pk=None):
        cita = self.get_object()
        if not request.user.is_authenticated or request.user.rol not in ('ADMIN', 'RECEPCION', 'BARBERO'):
            return Response({'detail': 'No autorizado.'}, status=status.HTTP_403_FORBIDDEN)
        cita.estado = 'CONFIRMADA'
        cita.save()
        Auditoria.objects.create(
            usuario=request.user, accion='CITA_CONFIRMADA',
            motivo='Confirmación administrativa',
            metadata_json={'cita_id': cita.id},
        )
        return Response({'status': 'Cita confirmada correctamente'})

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def cancelar(self, request, pk=None):
        cita = self.get_object()
        if not request.user.is_authenticated:
            return Response({'detail': 'Autenticación requerida.'}, status=status.HTTP_401_UNAUTHORIZED)
        if request.user.rol == 'CLIENTE' and cita.cliente_correo.lower() != request.user.email.lower():
            return Response({'detail': 'No autorizado.'}, status=status.HTTP_403_FORBIDDEN)
        if cita.estado == 'CANCELADA':
            return Response({
                'status': 'La cita ya estaba cancelada.',
                'correo_enviado': None,
                'ya_cancelada': True,
            })
        if (
            request.user.rol == 'CLIENTE'
            and cita.fecha_hora <= timezone.now()
        ):
            return Response(
                {'detail': 'La cita ya comenzó y no se puede cancelar.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cita.estado = 'CANCELADA'
        cita.token_cancelacion = uuid.uuid4()
        cita.save(update_fields=['estado', 'token_cancelacion'])
        Auditoria.objects.create(
            usuario=request.user, accion='CITA_CANCELADA',
            motivo='Cancelación por cliente o personal autorizado',
            metadata_json={'cita_id': cita.id},
        )
        response_data = {
            'status': 'Cita cancelada y bloque liberado',
            'correo_enviado': False,
            'ya_cancelada': False,
        }
        transaction.on_commit(
            lambda: response_data.update(
                correo_enviado=enviar_cancelacion_cita(cita)
            )
        )
        return Response(response_data)

    @action(
        detail=False,
        methods=['post'],
        url_path='cancelar-link',
        permission_classes=[AllowAny],
    )
    @transaction.atomic
    def cancelar_link(self, request):
        token = request.data.get('token')
        if not isinstance(token, str) or not token:
            return Response(
                {'detail': 'El enlace de cancelación no es válido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            datos = signing.loads(token, salt='barberclub.cita.cancelacion')
        except (BadSignature, TypeError, ValueError):
            return Response(
                {'detail': 'El enlace de cancelación no es válido o expiró.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(datos, dict) or not isinstance(datos.get('cita_id'), int):
            return Response(
                {'detail': 'El enlace de cancelación no es válido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            cita = Cita.objects.select_for_update().get(pk=datos['cita_id'])
        except Cita.DoesNotExist:
            return Response(
                {'detail': 'No encontramos esa reserva.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if cita.estado == 'CANCELADA':
            return Response({
                'detail': 'La reserva ya fue cancelada.',
                'correo_enviado': None,
                'ya_cancelada': True,
            })
        if datos.get('nonce') != str(cita.token_cancelacion):
            return Response(
                {'detail': 'El enlace de cancelación ya no está vigente.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if cita.estado not in ('PENDIENTE', 'CONFIRMADA'):
            return Response(
                {'detail': 'Esta reserva ya no se puede cancelar.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if cita.fecha_hora <= timezone.now():
            return Response(
                {'detail': 'La cita ya comenzó y no se puede cancelar.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cita.estado = 'CANCELADA'
        cita.token_cancelacion = uuid.uuid4()
        cita.save(update_fields=['estado', 'token_cancelacion'])
        Auditoria.objects.create(
            usuario=request.user if request.user.is_authenticated else None,
            accion='CITA_CANCELADA',
            motivo='Cancelación mediante enlace seguro enviado por correo',
            metadata_json={'cita_id': cita.id},
        )
        response_data = {
            'detail': 'La cita fue cancelada y el horario quedó disponible.',
            'correo_enviado': False,
            'ya_cancelada': False,
        }
        transaction.on_commit(
            lambda: response_data.update(
                correo_enviado=enviar_cancelacion_cita(cita)
            )
        )
        return Response(response_data)
