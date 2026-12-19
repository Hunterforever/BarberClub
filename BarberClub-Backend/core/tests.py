from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.test import override_settings
from smtplib import SMTPException, SMTPServerDisconnected
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from rest_framework.test import APIClient

from .admin import UsuarioAdmin
from .models import Sucursal, Especialista, Servicio, Cita, Auditoria, CuponBienvenida


class UsuarioAdminTests(TestCase):
    def test_password_column_only_indicates_whether_a_password_is_configured(self):
        usuario_admin = UsuarioAdmin(get_user_model(), admin.site)
        usuario_con_clave = get_user_model().objects.create_user(
            username='con-clave', password='TestPassword!2026'
        )
        usuario_sin_clave = get_user_model().objects.create_user(
            username='sin-clave', password=None
        )

        self.assertIn('telefono', usuario_admin.get_list_display(None))
        self.assertIn('password_configurada', usuario_admin.get_list_display(None))
        self.assertNotIn('password', usuario_admin.get_list_display(None))
        self.assertTrue(usuario_admin.password_configurada(usuario_con_clave))
        self.assertFalse(usuario_admin.password_configurada(usuario_sin_clave))


class SeedBarberClubCatalogTests(TestCase):
    def test_seed_exposes_all_eight_specialists_for_reservations(self):
        call_command('seed_barberclub')

        maestro = get_user_model().objects.get(username='maestro1')
        maestro.first_name = 'Sebastian Krause'
        maestro.save(update_fields=['first_name'])

        call_command('seed_barberclub')

        response = APIClient().get('/api/especialistas/')
        self.assertEqual(response.status_code, 200)
        expected = {
            ('Sebastián Krause', 'Las Condes'),
            ('Valentina Restrepo', 'Vitacura'),
            ('Arturo Benavides', 'Providencia'),
            ('Sofía Montalva', 'Lo Barnechea'),
            ('Don Vincenzo Morales', 'Las Condes'),
            ('Camila Valenzuela', 'Vitacura'),
            ('Mateo Sandoval', 'Providencia'),
            ('Éléonore Dupont', 'Lo Barnechea'),
        }
        actual = {
            (item['nombre_completo'], item['sucursal_comuna'])
            for item in response.data
        }
        self.assertEqual(actual, expected)
        self.assertEqual(len(response.data), 8)
        self.assertEqual(Especialista.objects.count(), 8)


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_BASE_URL='http://localhost:5173',
)
class BarberClubSecurityTests(TestCase):
    def setUp(self):
        throttle_patcher = patch(
            'rest_framework.throttling.AnonRateThrottle.allow_request',
            return_value=True,
        )
        throttle_patcher.start()
        self.addCleanup(throttle_patcher.stop)
        self.client = APIClient()
        self.sucursal = Sucursal.objects.create(
            nombre='El Golf', direccion='Av. Test 1', comuna='Las Condes'
        )
        barbero_user = get_user_model().objects.create_user(
            username='barbero', password='TestPassword!2026', rol='BARBERO'
        )
        self.especialista = Especialista.objects.create(
            usuario=barbero_user, sucursal=self.sucursal,
            especialidad='Barbería', anos_experiencia=10
        )
        self.servicio = Servicio.objects.create(
            nombre='Corte Clásico', duracion_minutos=30, precio=18000
        )

    def payload(self, **overrides):
        payload = {
            'cliente_nombre': 'Cliente Seguro',
            'cliente_telefono': '+56912345678',
            'cliente_correo': 'cliente@correo.cl',
            'especialista': self.especialista.id,
            'sucursal': self.sucursal.id,
            'servicio': self.servicio.id,
            'fecha_hora': self.fecha_hora_santiago(2, 12),
            'consentimiento_aceptado': True,
            'version_politica': 'v1.0-2026',
        }
        payload.update(overrides)
        return payload

    def fecha_hora_santiago(self, dias, hora):
        zona_santiago = ZoneInfo('America/Santiago')
        fecha = timezone.localdate(timezone=zona_santiago) + timedelta(days=dias)
        while fecha.weekday() == 6:
            fecha += timedelta(days=1)
        fecha_hora = timezone.make_aware(
            datetime.combine(fecha, time(hour=hora)),
            zona_santiago,
        )
        return fecha_hora.isoformat()

    def test_reserva_requiere_consentimiento(self):
        response = self.client.post('/api/citas/', self.payload(consentimiento_aceptado=False), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('id', response.data)

    def test_reserva_rechaza_citas_en_domingo(self):
        hoy_santiago = timezone.localdate(timezone=ZoneInfo('America/Santiago'))
        dias_hasta_domingo = (6 - hoy_santiago.weekday()) % 7
        if dias_hasta_domingo == 0:
            dias_hasta_domingo = 7
        fecha_domingo = hoy_santiago + timedelta(days=dias_hasta_domingo)
        fecha_hora = timezone.make_aware(
            datetime.combine(fecha_domingo, time(hour=12)),
            ZoneInfo('America/Santiago'),
        ).isoformat()

        response = self.client.post(
            '/api/citas/',
            self.payload(fecha_hora=fecha_hora),
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('domingo', str(response.data).lower())

    def test_reserva_crea_auditoria(self):
        response = self.client.post('/api/citas/', self.payload(), format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Auditoria.objects.filter(accion='CITA_CREADA').exists())

    def test_reserva_se_confirma_y_envia_enlace_seguro_de_cancelacion(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post('/api/citas/', self.payload(), format='json')

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data['correo_enviado'])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Tu hora en BarberClub quedó confirmada', mail.outbox[0].body)
        self.assertIn('antes de la hora de inicio', mail.outbox[0].body)
        self.assertNotIn('Reserva: #', mail.outbox[0].body)

        cita = Cita.objects.get()
        self.assertEqual(cita.estado, 'CONFIRMADA')
        self.assertTrue(cita.correo_confirmacion_enviado)
        self.assertIsNotNone(cita.fecha_correo_confirmacion)
        token_cancelacion_original = cita.token_cancelacion
        cancel_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://localhost:5173/cancelar-cita?token=')
        )
        token = parse_qs(urlparse(cancel_url).query)['token'][0]

        with self.captureOnCommitCallbacks(execute=True):
            cancel_response = self.client.post(
                '/api/citas/cancelar-link/',
                {'token': token},
                format='json',
            )

        cita.refresh_from_db()
        self.assertEqual(cancel_response.status_code, 200)
        self.assertTrue(cancel_response.data['correo_enviado'])
        self.assertEqual(cita.estado, 'CANCELADA')
        self.assertNotEqual(cita.token_cancelacion, token_cancelacion_original)
        self.assertTrue(Auditoria.objects.filter(accion='CITA_CANCELADA').exists())
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn('Tu cita en BarberClub fue cancelada correctamente', mail.outbox[1].body)
        self.assertEqual(mail.outbox[1].to, ['cliente@correo.cl'])
        self.assertNotIn('Reserva: #', mail.outbox[1].body)

    def test_enlace_de_cancelacion_rechaza_token_alterado(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/api/citas/', self.payload(), format='json')
        cancel_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://localhost:5173/cancelar-cita?token=')
        )
        token = parse_qs(urlparse(cancel_url).query)['token'][0]

        response = self.client.post(
            '/api/citas/cancelar-link/',
            {'token': f'{token}x'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Cita.objects.get().estado, 'CONFIRMADA')

    def test_enlace_de_cancelacion_permite_cancelar_dentro_de_las_dos_horas(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                '/api/citas/',
                self.payload(fecha_hora=(timezone.now() + timedelta(minutes=90)).isoformat()),
                format='json',
            )
        cancel_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://localhost:5173/cancelar-cita?token=')
        )
        token = parse_qs(urlparse(cancel_url).query)['token'][0]

        with patch('core.views.timezone.now', return_value=timezone.now()):
            cancel_response = self.client.post(
                '/api/citas/cancelar-link/',
                {'token': token},
                format='json',
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(cancel_response.status_code, 200)
        self.assertEqual(Cita.objects.get().estado, 'CANCELADA')

    def test_enlace_no_permite_cancelar_despues_de_la_hora_de_inicio(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post('/api/citas/', self.payload(), format='json')
        cita = Cita.objects.get(pk=response.data['id'])
        cancel_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://localhost:5173/cancelar-cita?token=')
        )
        token = parse_qs(urlparse(cancel_url).query)['token'][0]

        with patch('core.views.timezone.now', return_value=cita.fecha_hora):
            cancel_response = self.client.post(
                '/api/citas/cancelar-link/',
                {'token': token},
                format='json',
            )

        self.assertEqual(cancel_response.status_code, 400)
        self.assertEqual(Cita.objects.get(pk=cita.pk).estado, 'CONFIRMADA')

    def test_cliente_puede_ver_y_cancelar_sus_citas_desde_su_cuenta(self):
        reserva = self.client.post(
            '/api/citas/',
            self.payload(
                cliente_correo='Cliente@correo.cl',
                fecha_hora=(timezone.now() + timedelta(minutes=90)).isoformat(),
            ),
            format='json',
        )
        otra_reserva = self.client.post(
            '/api/citas/',
            self.payload(
                cliente_nombre='Otra Persona',
                cliente_correo='otra@correo.cl',
                fecha_hora=(timezone.now() + timedelta(days=3)).isoformat(),
            ),
            format='json',
        )
        usuario = get_user_model().objects.create_user(
            username='cliente_citas',
            email='cliente@correo.cl',
            password='TestPassword!2026',
            rol='CLIENTE',
        )
        self.client.force_authenticate(user=usuario)

        lista_response = self.client.get('/api/citas/')
        with self.captureOnCommitCallbacks(execute=True):
            cancel_response = self.client.post(
                f"/api/citas/{reserva.data['id']}/cancelar/",
                format='json',
            )

        self.assertEqual(reserva.status_code, 201)
        self.assertEqual(otra_reserva.status_code, 201)
        self.assertEqual(lista_response.status_code, 200)
        self.assertEqual(
            [cita['id'] for cita in lista_response.data],
            [reserva.data['id']],
        )
        self.assertEqual(cancel_response.status_code, 200)
        self.assertTrue(cancel_response.data['correo_enviado'])
        self.assertEqual(
            Cita.objects.get(pk=reserva.data['id']).estado,
            'CANCELADA',
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['Cliente@correo.cl'])

    @patch('core.views.send_mail', side_effect=SMTPException('SMTP no disponible'))
    def test_cancelacion_se_guarda_aunque_falle_el_correo(self, send_mail_mock):
        reserva = self.client.post('/api/citas/', self.payload(), format='json')
        cita = Cita.objects.get(pk=reserva.data['id'])
        usuario = get_user_model().objects.create_user(
            username='cliente_cancelacion_sin_correo',
            email='cliente@correo.cl',
            password='TestPassword!2026',
            rol='CLIENTE',
        )
        self.client.force_authenticate(user=usuario)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f'/api/citas/{cita.id}/cancelar/',
                format='json',
            )

        cita.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['correo_enviado'])
        self.assertEqual(cita.estado, 'CANCELADA')
        self.assertTrue(send_mail_mock.called)

    def test_bloque_horario_no_se_duplica(self):
        fecha = (timezone.now() + timedelta(days=3)).isoformat()
        first = self.client.post('/api/citas/', self.payload(fecha_hora=fecha), format='json')
        second = self.client.post('/api/citas/', self.payload(cliente_nombre='Otro Cliente', fecha_hora=fecha), format='json')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_cliente_solo_puede_reservar_una_cita_por_dia_por_correo(self):
        primera = self.client.post(
            '/api/citas/',
            self.payload(fecha_hora=self.fecha_hora_santiago(5, 10)),
            format='json',
        )
        segunda = self.client.post(
            '/api/citas/',
            self.payload(
                cliente_telefono='+56987654321',
                fecha_hora=self.fecha_hora_santiago(5, 16),
            ),
            format='json',
        )

        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 409)
        self.assertIn('una cita por persona al día', segunda.data['detail'])
        self.assertEqual(Cita.objects.count(), 1)

    def test_cliente_solo_puede_reservar_una_cita_por_dia_por_telefono(self):
        primera = self.client.post(
            '/api/citas/',
            self.payload(fecha_hora=self.fecha_hora_santiago(5, 10)),
            format='json',
        )
        segunda = self.client.post(
            '/api/citas/',
            self.payload(
                cliente_correo='otra-persona@correo.cl',
                fecha_hora=self.fecha_hora_santiago(5, 16),
            ),
            format='json',
        )

        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 409)
        self.assertEqual(Cita.objects.count(), 1)

    def test_cita_cancelada_no_bloquea_otra_reserva_el_mismo_dia(self):
        primera = self.client.post(
            '/api/citas/',
            self.payload(fecha_hora=self.fecha_hora_santiago(5, 10)),
            format='json',
        )
        Cita.objects.filter(pk=primera.data['id']).update(estado='CANCELADA')

        segunda = self.client.post(
            '/api/citas/',
            self.payload(fecha_hora=self.fecha_hora_santiago(5, 16)),
            format='json',
        )

        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 201)
        self.assertEqual(Cita.objects.filter(estado='CONFIRMADA').count(), 1)

    def test_dos_personas_no_comparten_horario_con_el_mismo_peluquero(self):
        fecha = (timezone.now() + timedelta(days=5)).isoformat()
        first = self.client.post(
            '/api/citas/',
            self.payload(
                cliente_nombre='Persona Uno',
                cliente_correo='persona1@correo.cl',
                fecha_hora=fecha,
            ),
            format='json',
        )
        second = self.client.post(
            '/api/citas/',
            self.payload(
                cliente_nombre='Persona Dos',
                cliente_correo='persona2@correo.cl',
                fecha_hora=fecha,
            ),
            format='json',
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_mismo_cliente_no_puede_reservar_dos_barberos_a_la_misma_hora(self):
        otro_usuario = get_user_model().objects.create_user(
            username='otro_barbero', password='TestPassword!2026', rol='BARBERO'
        )
        otro_especialista = Especialista.objects.create(
            usuario=otro_usuario, sucursal=self.sucursal,
            especialidad='Barbería', anos_experiencia=5
        )
        fecha = self.fecha_hora_santiago(5, 10)
        first = self.client.post('/api/citas/', self.payload(fecha_hora=fecha), format='json')
        second = self.client.post(
            '/api/citas/',
            self.payload(especialista=otro_especialista.id, fecha_hora=fecha),
            format='json',
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_datos_personales_no_son_publicos(self):
        self.client.post('/api/citas/', self.payload(), format='json')
        response = self.client.get('/api/citas/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_telefono_reserva_solo_admite_numeros(self):
        response = self.client.post(
            '/api/citas/',
            self.payload(cliente_telefono='+569abc123456'),
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_registro_rechaza_telefono_con_letras(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'prueba_telefono',
                'email': 'telefono@correo.cl',
                'password': 'TestPassword!2026',
                'telefono': '+569abc1234',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_reserva_rechaza_numeros_en_nombre(self):
        response = self.client.post(
            '/api/citas/',
            self.payload(cliente_nombre='Freddy123 Carrasco'),
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_registro_rechaza_numeros_en_nombre(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'prueba_nombre',
                'email': 'nombre@correo.cl',
                'password': 'TestPassword!2026',
                'first_name': 'Freddy123',
                'telefono': '+56912345678',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_registro_muestra_en_espanol_el_error_de_contrasena_corta(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'prueba_clave_corta',
                'email': 'clave.corta@correo.cl',
                'password': 'Corta1!',
                'first_name': 'Nombre Prueba',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        detalle = ' '.join(response.data['detail'])
        self.assertIn('contraseña', detalle.lower())
        self.assertIn('12', detalle)
        self.assertNotIn('This password is too short', detalle)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        DEFAULT_FROM_EMAIL='BarberClub <cuenta@gmail.com>',
    )
    def test_recuperacion_envia_correo_y_permite_cambiar_contrasena(self):
        usuario = get_user_model().objects.create_user(
            username='recuperacion',
            email='recuperacion@correo.cl',
            password='TestPassword!2026',
        )
        response = self.client.post(
            '/api/auth/password-reset/',
            {'email': usuario.email, 'frontend_url': 'http://127.0.0.1:5173'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Restablecer contraseña', mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].from_email, settings.DEFAULT_FROM_EMAIL)
        self.assertIn('reset=1', mail.outbox[0].body)
        reset_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if '?reset=' in line
        )
        params = parse_qs(urlparse(reset_url).query)
        confirm_response = self.client.post(
            '/api/auth/password-reset-confirm/',
            {
                'uid': params['uid'][0],
                'token': params['token'][0],
                'password': 'NuevaClaveSegura!2026',
            },
            format='json',
        )
        self.assertEqual(confirm_response.status_code, 200)
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password('NuevaClaveSegura!2026'))

    @patch('core.views.send_mail', side_effect=TimeoutError('SMTP timeout'))
    def test_recuperacion_informa_si_smtp_no_responde(self, send_mail_mock):
        usuario = get_user_model().objects.create_user(
            username='recuperacion_smtp',
            email='recuperacion-smtp@correo.cl',
            password='TestPassword!2026',
        )
        response = self.client.post(
            '/api/auth/password-reset/',
            {'email': usuario.email, 'frontend_url': 'http://127.0.0.1:5173'},
            format='json',
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn('servidor de correo', response.data['detail'])
        self.assertTrue(send_mail_mock.called)

    @patch(
        'core.views.send_mail',
        side_effect=SMTPServerDisconnected('Connection unexpectedly closed'),
    )
    def test_recuperacion_indica_si_gmail_cierra_la_autenticacion(self, send_mail_mock):
        usuario = get_user_model().objects.create_user(
            username='recuperacion_auth',
            email='recuperacion-auth@correo.cl',
            password='TestPassword!2026',
        )
        response = self.client.post(
            '/api/auth/password-reset/',
            {'email': usuario.email, 'frontend_url': 'http://127.0.0.1:5173'},
            format='json',
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn('contraseña de aplicación', response.data['detail'])
        self.assertTrue(send_mail_mock.called)

    def test_login_y_sesion(self):
        get_user_model().objects.create_user(
            username='cliente',
            email='cliente@correo.cl',
            password='TestPassword!2026',
            rol='CLIENTE',
            telefono='+56912345678',
        )
        response = self.client.post(
            '/api/auth/login/',
            {'username': 'cliente', 'password': 'TestPassword!2026'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['acepta_promociones'])
        me = self.client.get('/api/auth/me/')
        self.assertTrue(me.json()['authenticated'])
        self.assertEqual(me.json()['telefono'], '+56912345678')

    def test_registro_guarda_consentimiento_promocional_opcional(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'cliente_promos',
                'email': 'promos@correo.cl',
                'password': 'TestPassword!2026',
                'first_name': 'Cliente Promos',
                'telefono': '+56912345678',
                'acepta_promociones': True,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        usuario = get_user_model().objects.get(username='cliente_promos')
        self.assertTrue(usuario.acepta_promociones)
        self.assertIsNotNone(usuario.fecha_aceptacion_promociones)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_registro_con_consentimiento_emite_y_envia_cupon_unico(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'cliente_cupon',
                'email': 'cupon@correo.cl',
                'password': 'TestPassword!2026',
                'first_name': 'Cliente Cupon',
                'telefono': '+56912345678',
                'acepta_promociones': True,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        cupon = CuponBienvenida.objects.get(usuario__username='cliente_cupon')
        self.assertEqual(cupon.descuento_porcentaje, 10)
        self.assertFalse(cupon.canjeado)
        self.assertTrue(cupon.correo_enviado)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(cupon.codigo, mail.outbox[0].body)
        self.assertEqual(cupon.codigo, response.json()['cupon_bienvenida']['codigo'])
        self.assertTrue(response.json()['cupon_bienvenida']['correo_enviado'])

    def test_registro_sin_consentimiento_no_emite_cupon(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'cliente_sin_promos',
                'email': 'sinpromos@correo.cl',
                'password': 'TestPassword!2026',
                'first_name': 'Cliente Sin Promos',
                'telefono': '+56912345678',
                'acepta_promociones': False,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(CuponBienvenida.objects.exists())
        self.assertNotIn('cupon_bienvenida', response.json())
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend')
    @patch('core.views.send_mail', side_effect=SMTPException('SMTP no disponible'))
    def test_fallo_de_correo_no_oculta_estado_del_cupon(self, send_mail_mock):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'cliente_smtp',
                'email': 'smtp@correo.cl',
                'password': 'TestPassword!2026',
                'first_name': 'Cliente SMTP',
                'telefono': '+56912345678',
                'acepta_promociones': True,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(send_mail_mock.called)
        self.assertFalse(response.json()['cupon_bienvenida']['correo_enviado'])
        self.assertFalse(CuponBienvenida.objects.get().correo_enviado)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_aceptar_promociones_desde_perfil_emite_cupon_solo_una_vez(self):
        usuario = get_user_model().objects.create_user(
            username='cliente_optin',
            email='optin@correo.cl',
            password='TestPassword!2026',
        )
        self.client.force_authenticate(user=usuario)

        response = self.client.patch(
            '/api/auth/promotions/',
            {'acepta_promociones': True},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        codigo = response.json()['cupon_bienvenida']['codigo']
        self.client.patch(
            '/api/auth/promotions/',
            {'acepta_promociones': False},
            format='json',
        )
        self.client.patch(
            '/api/auth/promotions/',
            {'acepta_promociones': True},
            format='json',
        )

        self.assertEqual(CuponBienvenida.objects.filter(usuario=usuario).count(), 1)
        self.assertEqual(CuponBienvenida.objects.get(usuario=usuario).codigo, codigo)
        self.assertEqual(len(mail.outbox), 1)

    def test_usuario_puede_retirar_consentimiento_promocional(self):
        usuario = get_user_model().objects.create_user(
            username='cliente_promos',
            email='promos@correo.cl',
            password='TestPassword!2026',
            acepta_promociones=True,
        )
        self.client.force_authenticate(user=usuario)

        response = self.client.patch(
            '/api/auth/promotions/',
            {'acepta_promociones': False},
            format='json',
        )

        usuario.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(usuario.acepta_promociones)
        self.assertIsNone(usuario.fecha_aceptacion_promociones)

    def test_preferencia_promocional_requiere_sesion(self):
        response = self.client.patch(
            '/api/auth/promotions/',
            {'acepta_promociones': True},
            format='json',
        )
        self.assertEqual(response.status_code, 403)
