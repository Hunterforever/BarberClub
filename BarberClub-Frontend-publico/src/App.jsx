import { useEffect, useState } from 'react';
import Navbar from './components/navbar/navbar';
import Footer from './components/Footer';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Inicio from './pages/Inicio';
import Maestros from './pages/Maestros';
import Servicios from './pages/Servicios';
import Reservas from './components/reservas/Reservas';
import Login from './components/login/Login'; // 👈 NUEVO IMPORT
import CancelarCita from './pages/CancelarCita';
import api from './api/axios';

function AppLayout() {
  const [modalAbierto, setModalAbierto] = useState(false);
  const [sucursalPrevia, setSucursalPrevia] = useState('');
  const [servicioPrevio, setServicioPrevio] = useState('');
  const [especialistaPrevio, setEspecialistaPrevio] = useState('');
  const [instanciaReserva, setInstanciaReserva] = useState(0);
  const [loginAbierto, setLoginAbierto] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    return params.get('reset') === '1' && Boolean(params.get('uid')) && Boolean(params.get('token'));
  });
  const [usuario, setUsuario] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [bienvenida, setBienvenida] = useState('');
  const [iniciarEnRegistro, setIniciarEnRegistro] = useState(false);

  useEffect(() => {
    let activo = true;
    api.get('/auth/me/').then(({ data }) => {
      if (activo && data.authenticated) setUsuario(data);
    }).catch((error) => {
      console.error('No se pudo restaurar la sesión del usuario:', error);
    }).finally(() => {
      if (activo) setAuthLoading(false);
    });
    return () => {
      activo = false;
    };
  }, []);

  useEffect(() => {
    if (!bienvenida) return undefined;
    const temporizador = window.setTimeout(
      () => setBienvenida(''),
      bienvenida.includes('Tu cupón') ? 10000 : 5000
    );
    return () => window.clearTimeout(temporizador);
  }, [bienvenida]);

  const abrirModalReserva = (sucursalId = '', servicioId = '', especialistaNombre = '') => {
    setSucursalPrevia(sucursalId);
    setServicioPrevio(servicioId);
    setEspecialistaPrevio(especialistaNombre);
    setInstanciaReserva((instancia) => instancia + 1);
    setModalAbierto(true);
  };

  const abrirCuenta = (registro = false) => {
    setIniciarEnRegistro(registro);
    setLoginAbierto(true);
  };

  const manejarInicioSesion = (datosUsuario, esRegistro = false) => {
    setUsuario(datosUsuario);
    const nombre = datosUsuario.first_name?.trim() || datosUsuario.username;
    const cupon = esRegistro ? datosUsuario.cupon_bienvenida : null;
    if (cupon) {
      const estadoCorreo = cupon.correo_enviado
        ? ` Te enviamos los detalles a ${datosUsuario.email}.`
        : ' El código está disponible aquí, pero no se pudo enviar por correo; consérvalo y consulta al equipo.';
      setBienvenida(
        `¡Hola, ${nombre}! Te damos la bienvenida a BarberClub. Tu cupón de ${cupon.descuento_porcentaje}% para tu próximo corte es ${cupon.codigo}.${estadoCorreo}`
      );
      return;
    }
    setBienvenida(`¡Hola, ${nombre}! Te damos la bienvenida a BarberClub.`);
  };

  const cerrarSesion = async () => {
    await api.post('/auth/logout/');
    setUsuario(null);
    setLoginAbierto(false);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh' }}>

      {/* 👇 Le pasamos la función para abrir el login 👇 */}
      <Navbar
        onBookingClick={() => abrirModalReserva('')}
        onAccountClick={() => abrirCuenta(false)}
        usuario={usuario}
      />

      <main style={{ flex: 1 }}>
        <Routes>
          <Route
            path="/"
            element={(
              <Inicio
                onBookingClick={abrirModalReserva}
                onRegisterClick={() => abrirCuenta(true)}
                usuario={usuario}
                authLoading={authLoading}
              />
            )}
          />
          <Route path="/servicios" element={<Servicios onBookingClick={abrirModalReserva} />} />
          <Route path="/maestros" element={<Maestros onBookingClick={abrirModalReserva} />} />
          <Route path="/cancelar-cita" element={<CancelarCita />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>

      <Footer />

      {/* Modal de Reservas */}
      <Reservas
        key={`${usuario?.id || 'guest'}-${instanciaReserva}`}
        modalAbierto={modalAbierto}
        setModalAbierto={setModalAbierto}
        sucursalPrevia={sucursalPrevia}
        servicioPrevio={servicioPrevio}
        especialistaPrevio={especialistaPrevio}
        usuario={usuario}
        authLoading={authLoading}
      />



      {/* 👇 Modal de Login 👇 */}
      <Login
        key={`${loginAbierto}-${iniciarEnRegistro}`}
        modalAbierto={loginAbierto}
        setModalAbierto={setLoginAbierto}
        usuario={usuario}
        iniciarEnRegistro={iniciarEnRegistro}
        onAuthSuccess={manejarInicioSesion}
        onUserUpdated={setUsuario}
        onLogout={cerrarSesion}
      />

      {bienvenida && (
        <div
          role="status"
          aria-live="polite"
          style={{
            position: 'fixed',
            top: '100px',
            left: '50%',
            transform: 'translateX(-50%)',
            width: 'min(92vw, 560px)',
            padding: '16px 22px',
            border: '1px solid #c9a227',
            borderRadius: '12px',
            background: '#181a1f',
            color: '#f5f1e8',
            textAlign: 'center',
            boxShadow: '0 12px 32px rgba(0,0,0,.4)',
            zIndex: 10001,
          }}
        >
          {bienvenida}
        </div>
      )}
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppLayout />
    </BrowserRouter>
  );
}