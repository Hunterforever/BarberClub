# BarberClub

Aplicacion web de reservas para una barberia y salon de belleza. El proyecto separa una API REST en Django de una interfaz publica en React.

## Funcionalidades

- Consulta de servicios, sucursales y especialistas.
- Registro e inicio de sesion de clientes y reserva de citas.
- Cancelacion de citas mediante enlace firmado enviado por correo.
- Cupon de bienvenida y gestion desde Django Admin.
- Registro del consentimiento para comunicaciones promocionales.
- Pruebas automatizadas para los flujos principales del backend.

## Tecnologias

- **Frontend:** React, Vite, React Router, Axios y Leaflet.
- **Backend:** Python, Django, Django REST Framework y SQLite para desarrollo local.

## Estructura

```text
BarberClub-Backend/          API, modelos, pruebas y panel de administracion
BarberClub-Frontend-publico/ Interfaz publica y experiencia de reservas
```

## Ejecucion local

### Backend

En PowerShell:

```powershell
cd BarberClub-Backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_barberclub
python manage.py runserver
```

El comando de datos iniciales crea especialistas de demostracion sin contrasena de acceso. Para iniciar sesion con una cuenta, configura una contrasena individual desde Django Admin.

Para ejecutar las pruebas:

```powershell
python manage.py test
```

### Frontend

En otra terminal:

```powershell
cd BarberClub-Frontend-publico
npm install
npm run dev
```

Vite envia las solicitudes `/api` al backend local en `http://127.0.0.1:8000`.

## Configuracion y despliegue

`.env.example` contiene solo valores de ejemplo. Crea un `.env` local y no publiques claves, contrasenas SMTP ni otros secretos. La configuracion actual esta orientada al desarrollo local; antes de desplegar, configura una base de datos de produccion, dominios permitidos, HTTPS y variables secretas en el proveedor de alojamiento.
