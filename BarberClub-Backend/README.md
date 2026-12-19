# BarberClub-Backend

Backend de agenda de BarberClub, desarrollado con Django y Django REST Framework.

## Base de datos local

El backend usa SQLite para desarrollo. La base se crea en `db.sqlite3` dentro de esta carpeta al ejecutar las migraciones. Los datos que existían en PostgreSQL no se copian ni se eliminan.

Desde esta carpeta, ejecuta en PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_barberclub
python manage.py runserver
```

El archivo `db.sqlite3` está excluido de Git; cada instalación local tendrá su propia base de datos.

## Usuarios registrados

Las cuentas creadas desde el sitio aparecen en Django Admin en **Core → Usuarios**,
disponible en `/admin/core/usuario/`. Inicia sesión con una cuenta administradora; en el
listado puedes buscar por nombre, usuario, correo o teléfono. En desarrollo, Admin muestra
los usuarios de la base SQLite local, que puede ser distinta de la base del servidor publicado.

## Cupones de bienvenida por correo

Las personas que aceptan recibir promociones al registrarse (o al activar esa preferencia
desde su cuenta) reciben un cupón único del 10% para un próximo corte. No vence y se valida
manualmente en el local; todavía no hay integración con caja. El código también se muestra
en la bienvenida y en la cuenta del cliente.

Para enviar correos reales por Gmail:

1. Activa la verificación en dos pasos en la cuenta de Google y genera una contraseña de
   aplicación para BarberClub.
2. Si ya tienes un archivo `.env`, agrega allí las variables SMTP comentadas en `.env.example`;
   si no, copia `.env.example` como `.env` en esta carpeta. Completa las variables con tu
   cuenta Gmail y esa contraseña de aplicación. La configuración de ejemplo usa SMTP SSL en
   el puerto 465. No reemplaces tu `.env` existente ni uses la contraseña normal de Gmail o
   compartas la contraseña de aplicación.
3. Reinicia el servidor Django para que lea la configuración.

Sin SMTP configurado, Django no envía correos: la cuenta y el cupón se crean igualmente,
pero la aplicación informa que el envío no se realizó. Si SMTP falla, también se conserva
el código para que el cliente pueda presentarlo y el equipo lo valide manualmente.

Los cupones se consultan y marcan como canjeados desde **Cupones de bienvenida** en Django
Admin. El cambio registra la fecha de canje; no hay una fecha de expiración.
