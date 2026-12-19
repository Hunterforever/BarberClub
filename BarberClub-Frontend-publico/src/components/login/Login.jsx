import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { X, Mail, Lock, User } from 'lucide-react';
import api from '../../api/axios';

const formatoFechaCita = new Intl.DateTimeFormat('es-CL', {
  dateStyle: 'long',
  timeStyle: 'short',
  timeZone: 'America/Santiago',
});

export const Login = ({
  modalAbierto,
  setModalAbierto,
  usuario,
  iniciarEnRegistro,
  onAuthSuccess,
  onUserUpdated,
  onLogout,
}) => {
  const location = useLocation();
  const navigate = useNavigate();
  const resetParams = new URLSearchParams(location.search);
  const resetUidInicial = resetParams.get('uid') || '';
  const resetTokenInicial = resetParams.get('token') || '';
  const tieneEnlaceReset = resetParams.get('reset') === '1' && resetUidInicial && resetTokenInicial;
  const [esRegistro, setEsRegistro] = useState(iniciarEnRegistro); // Para alternar entre Login y Registro
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [nombre, setNombre] = useState(''); // Solo se usa en registro
  const [username, setUsername] = useState('');
  const [telefono, setTelefono] = useState('');
  const [aceptaPromociones, setAceptaPromociones] = useState(false);
  const [error, setError] = useState('');
  const [mensaje, setMensaje] = useState('');
  const [modoRecuperacion, setModoRecuperacion] = useState(tieneEnlaceReset ? 'restablecer' : '');
  const [passwordConfirmacion, setPasswordConfirmacion] = useState('');
  const resetUid = resetUidInicial;
  const resetToken = resetTokenInicial;
  const [actualizandoPromociones, setActualizandoPromociones] = useState(false);
  const [resultadoCitas, setResultadoCitas] = useState({
    usuarioId: null,
    citas: [],
    error: '',
    mensaje: '',
  });
  const [citaCancelandoId, setCitaCancelandoId] = useState(null);
  const usuarioId = usuario?.id;

  useEffect(() => {
    if (!modalAbierto || !usuarioId) return undefined;

    let vigente = true;
    api.get('/citas/')
      .then(({ data }) => {
        if (!vigente) return;
        if (!Array.isArray(data)) {
          setResultadoCitas({
            usuarioId,
            citas: [],
            error: 'No pudimos cargar tus citas. Inténtalo nuevamente.',
            mensaje: '',
          });
          return;
        }
        const ahora = Date.now();
        const citas = data
          .filter((cita) => (
            ['PENDIENTE', 'CONFIRMADA'].includes(cita.estado)
            && new Date(cita.fecha_hora).getTime() > ahora
          ))
          .sort((primera, segunda) => (
            new Date(primera.fecha_hora) - new Date(segunda.fecha_hora)
          ));
        setResultadoCitas({ usuarioId, citas, error: '', mensaje: '' });
      })
      .catch((requestError) => {
        if (vigente) {
          setResultadoCitas({
            usuarioId,
            citas: [],
            error: requestError.response?.data?.detail
              || 'No pudimos cargar tus citas. Inténtalo nuevamente.',
            mensaje: '',
          });
        }
      });

    return () => {
      vigente = false;
    };
  }, [modalAbierto, usuarioId]);

  const resultadoCitasActual = resultadoCitas.usuarioId === usuarioId
    ? resultadoCitas
    : null;
  const citasProximas = resultadoCitasActual?.citas || [];
  const citasError = resultadoCitasActual?.error || '';
  const citasMensaje = resultadoCitasActual?.mensaje || '';
  const citasCargando = Boolean(modalAbierto && usuario) && !resultadoCitasActual;

  const cancelarCita = async (cita) => {
    const fecha = formatoFechaCita.format(new Date(cita.fecha_hora));
    if (!window.confirm(`¿Confirmas cancelar tu cita del ${fecha}?`)) return;

    setCitaCancelandoId(cita.id);
    try {
      const { data } = await api.post(`/citas/${cita.id}/cancelar/`);
      setResultadoCitas((actual) => ({
        usuarioId,
        citas: actual.usuarioId === usuarioId
          ? actual.citas.filter((actualCita) => actualCita.id !== cita.id)
          : [],
        error: '',
        mensaje: data.ya_cancelada
          ? 'La cita ya estaba cancelada; no se envió un nuevo correo.'
          : data.correo_enviado
            ? 'La cita fue cancelada. Te enviamos un correo de confirmación.'
            : 'La cita fue cancelada, pero no se pudo enviar el correo de confirmación.',
      }));
    } catch (requestError) {
      setResultadoCitas((actual) => ({
        usuarioId,
        citas: actual.usuarioId === usuarioId ? actual.citas : [],
        error: requestError.response?.data?.detail
          || 'No pudimos cancelar la cita. Inténtalo nuevamente.',
        mensaje: '',
      }));
    } finally {
      setCitaCancelandoId(null);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setMensaje('');
    try {
      if (modoRecuperacion === 'solicitar') {
        const { data } = await api.post('/auth/password-reset/', {
          email,
          frontend_url: window.location.origin,
        });
        setMensaje(data.detail);
        return;
      }

      if (modoRecuperacion === 'restablecer') {
        if (password !== passwordConfirmacion) {
          setError('Las contraseñas no coinciden.');
          return;
        }
        const { data } = await api.post('/auth/password-reset-confirm/', {
          uid: resetUid,
          token: resetToken,
          password,
        });
        setMensaje(data.detail);
        setModoRecuperacion('');
        setPassword('');
        setPasswordConfirmacion('');
        navigate('/', { replace: true });
        return;
      }

      let response;
      if (esRegistro) {
        const nombreLimpio = nombre.replace(/[0-9]/g, '').trim();
        const telefonoLimpio = telefono.replace(/\D/g, '');
        if (nombreLimpio.length < 3) {
          setError('Ingrese un nombre válido con solo letras.');
          return;
        }
        if (!/^569[0-9]{8}$/.test(telefonoLimpio)) {
          setError('Ingrese el teléfono con formato +569 seguido de 8 dígitos.');
          return;
        }
        response = await api.post('/auth/register/', {
          first_name: nombreLimpio,
          username,
          email,
          telefono: `+${telefonoLimpio}`,
          password,
          acepta_promociones: aceptaPromociones,
        });
      } else {
        response = await api.post('/auth/login/', { username, password });
      }
      onAuthSuccess(response.data, esRegistro);
      setModalAbierto(false);
    } catch (err) {
      const detalle = err.response?.data?.detail;
      setError(Array.isArray(detalle) ? detalle.join(' ') : (detalle || 'No fue posible procesar la cuenta.'));
    }
  };

  const handlePromocionesChange = async (e) => {
    setActualizandoPromociones(true);
    setError('');
    try {
      const { data } = await api.patch('/auth/promotions/', {
        acepta_promociones: e.target.checked,
      });
      onUserUpdated(data);
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo actualizar tu preferencia de promociones.');
    } finally {
      setActualizandoPromociones(false);
    }
  };

  const handleLogout = async () => {
    setError('');
    try {
      await onLogout();
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo cerrar la sesión. Inténtalo nuevamente.');
    }
  };

  const styles = {
    backdrop: {
      position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
      backgroundColor: 'rgba(0, 0, 0, 0.85)', backdropFilter: 'blur(5px)',
      zIndex: 9999, display: 'flex', justifyContent: 'center', alignItems: 'center', padding: '20px'
    },
    box: {
      backgroundColor: '#181a1f', border: '1px solid #333', borderRadius: '16px',
      width: '100%', maxWidth: '400px', padding: '40px',
      boxShadow: '0 20px 40px rgba(0,0,0,0.5)', position: 'relative',
      maxHeight: '90vh', overflowY: 'auto'
    },
    inputGroup: { display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '20px' },
    label: { fontSize: '0.85rem', color: '#c9a227', fontWeight: 'bold' },
    inputWrapper: { position: 'relative', display: 'flex', alignItems: 'center' },
    icon: { position: 'absolute', left: '12px', color: '#888' },
    input: {
      width: '100%', background: '#0d0d0d', border: '1px solid #333', padding: '12px 12px 12px 40px',
      borderRadius: '8px', color: '#f5f1e8', fontFamily: 'inherit', outline: 'none'
    },
    button: {
      background: '#c9a227', color: '#000', border: 'none', padding: '15px',
      borderRadius: '8px', fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer',
      width: '100%', marginTop: '10px'
    },
    toggleText: {
      textAlign: 'center', marginTop: '20px', fontSize: '0.9rem', color: '#b8c3cc'
    },
    link: {
      color: '#c9a227', cursor: 'pointer', fontWeight: 'bold', textDecoration: 'underline'
    }
  };

  if (!modalAbierto) return null;

  return (
    <div style={styles.backdrop} onClick={(e) => { if (e.target === e.currentTarget) setModalAbierto(false); }}>
      <div style={styles.box}>
        
        {/* Botón de cerrar */}
        <button onClick={() => setModalAbierto(false)} style={{ position: 'absolute', top: '15px', right: '15px', background: 'transparent', border: 'none', color: '#b8c3cc', cursor: 'pointer' }}>
          <X size={24} />
        </button>

        {modoRecuperacion ? (
          <div>
            <h2 style={{ fontFamily: 'Georgia, serif', fontSize: '2rem', color: '#f5f1e8', margin: '0 0 10px 0', textAlign: 'center' }}>
              {modoRecuperacion === 'solicitar' ? 'Recuperar contraseña' : 'Crear nueva contraseña'}
            </h2>
            <p style={{ textAlign: 'center', color: '#888', fontSize: '0.9rem', marginBottom: '30px' }}>
              {modoRecuperacion === 'solicitar'
                ? 'Te enviaremos un enlace al correo asociado a tu cuenta.'
                : 'Elige una contraseña nueva para tu cuenta.'}
            </p>
            <form onSubmit={handleSubmit}>
              {modoRecuperacion === 'solicitar' ? (
                <div style={styles.inputGroup}>
                  <label style={styles.label}>Correo Electrónico</label>
                  <div style={styles.inputWrapper}>
                    <Mail size={18} style={styles.icon} />
                    <input
                      style={styles.input}
                      type="email"
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>
              ) : (
                <>
                  <div style={styles.inputGroup}>
                    <label style={styles.label}>Nueva contraseña</label>
                    <div style={styles.inputWrapper}>
                      <Lock size={18} style={styles.icon} />
                      <input
                        style={styles.input}
                        type="password"
                        autoComplete="new-password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                  <div style={styles.inputGroup}>
                    <label style={styles.label}>Confirmar contraseña</label>
                    <div style={styles.inputWrapper}>
                      <Lock size={18} style={styles.icon} />
                      <input
                        style={styles.input}
                        type="password"
                        autoComplete="new-password"
                        value={passwordConfirmacion}
                        onChange={(e) => setPasswordConfirmacion(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                </>
              )}
              <button type="submit" style={styles.button}>
                {modoRecuperacion === 'solicitar' ? 'ENVIAR ENLACE' : 'CAMBIAR CONTRASEÑA'}
              </button>
            </form>
            {mensaje && (
              <div role="status" style={{ background: '#242117', color: '#f5f1e8', padding: '12px', borderRadius: '8px', marginTop: '16px', textAlign: 'center' }}>
                {mensaje}
              </div>
            )}
            {error && (
              <div role="alert" style={{ background: '#ffdad6', color: '#410002', padding: '12px', borderRadius: '8px', marginTop: '16px', fontSize: '0.9rem', textAlign: 'center', fontWeight: 'bold' }}>
                {error}
              </div>
            )}
            <div style={styles.toggleText}>
              <button
                type="button"
                style={{ ...styles.link, background: 'none', border: 'none', font: 'inherit' }}
                onClick={() => {
                  setModoRecuperacion('');
                  setError('');
                  setMensaje('');
                  if (location.search) navigate('/', { replace: true });
                }}
              >
                Volver a iniciar sesión
              </button>
            </div>
          </div>
        ) : usuario ? (
          <div>
            <h2 style={{ fontFamily: 'Georgia, serif', fontSize: '2rem', color: '#f5f1e8', margin: '0 0 10px 0', textAlign: 'center' }}>
              Mi Cuenta
            </h2>
            <p style={{ textAlign: 'center', color: '#c9a227', fontSize: '1.1rem', marginBottom: '24px' }}>
              ¡Hola, {usuario.first_name || usuario.username}!
            </p>
            <div style={{ color: '#b8c3cc', lineHeight: '1.8', textAlign: 'center', marginBottom: '24px' }}>
              <div>{usuario.email}</div>
              <div>{usuario.telefono}</div>
            </div>
            <section aria-labelledby="mis-citas-titulo" style={{ marginBottom: '22px' }}>
              <h3 id="mis-citas-titulo" style={{ color: '#c9a227', margin: '0 0 12px' }}>
                Mis próximas citas
              </h3>
              {citasCargando && (
                <p role="status" style={{ color: '#b8c3cc' }}>Cargando tus citas...</p>
              )}
              {citasError && (
                <p role="alert" style={{ color: '#ffb4ab' }}>{citasError}</p>
              )}
              {!citasCargando && !citasError && citasProximas.length === 0 && (
                <p style={{ color: '#b8c3cc' }}>No tienes citas próximas agendadas.</p>
              )}
              {citasProximas.map((cita) => (
                <article
                  key={cita.id}
                  style={{
                    background: '#0d0d0d',
                    border: '1px solid #333',
                    borderRadius: '8px',
                    padding: '14px',
                    marginBottom: '10px',
                    color: '#b8c3cc',
                    lineHeight: '1.6',
                  }}
                >
                  <strong style={{ color: '#f5f1e8' }}>
                    Cita agendada
                  </strong>
                  <div>{formatoFechaCita.format(new Date(cita.fecha_hora))}</div>
                  <div>Servicio: {cita.servicio_nombre}</div>
                  <div>Profesional: {cita.especialista_nombre}</div>
                  <div>Sucursal: {cita.sucursal_nombre}</div>
                  <button
                    type="button"
                    onClick={() => cancelarCita(cita)}
                    disabled={citaCancelandoId !== null}
                    style={{
                      ...styles.button,
                      background: '#3a2020',
                      color: '#ffdad6',
                      marginTop: '12px',
                    }}
                  >
                    {citaCancelandoId === cita.id ? 'CANCELANDO...' : 'CANCELAR CITA'}
                  </button>
                </article>
              ))}
              {citasMensaje && (
                <p role="status" style={{ color: '#78c99a' }}>{citasMensaje}</p>
              )}
            </section>
            {usuario.cupon_bienvenida && (
              <div role="status" style={{ background: '#242117', border: '1px solid #c9a227', borderRadius: '8px', color: '#f5f1e8', padding: '12px', textAlign: 'center', marginBottom: '20px' }}>
                Cupón {usuario.cupon_bienvenida.descuento_porcentaje}% para tu próximo corte:{' '}
                <strong style={{ display: 'block', overflowWrap: 'anywhere' }}>
                  {usuario.cupon_bienvenida.codigo}
                </strong>
                <div style={{ color: '#b8c3cc', fontSize: '0.85rem', marginTop: '6px' }}>
                  {usuario.cupon_bienvenida.correo_enviado
                    ? 'Enviado a tu correo. Válido una vez y sin vencimiento.'
                    : 'No se pudo enviar por correo. Válido una vez y sin vencimiento; consérvalo para validarlo en el local.'}
                </div>
              </div>
            )}
            <label style={{ display: 'flex', gap: '10px', alignItems: 'flex-start', color: '#b8c3cc', fontSize: '0.85rem', lineHeight: '1.5', marginBottom: '22px' }}>
              <input
                type="checkbox"
                checked={Boolean(usuario.acepta_promociones)}
                disabled={actualizandoPromociones}
                onChange={handlePromocionesChange}
                style={{ marginTop: '3px' }}
              />
              Quiero recibir por correo novedades y promociones de BarberClub. Puedes cambiar esta preferencia cuando quieras.
            </label>
            {error && (
              <div role="alert" style={{ background: '#ffdad6', color: '#410002', padding: '12px', borderRadius: '8px', marginTop: '16px', fontSize: '0.9rem', textAlign: 'center', fontWeight: 'bold' }}>
                {error}
              </div>
            )}
            <button type="button" onClick={handleLogout} style={styles.button}>
              CERRAR SESIÓN
            </button>
          </div>
        ) : (
          <>
        <h2 style={{ fontFamily: 'Georgia, serif', fontSize: '2rem', color: '#f5f1e8', margin: '0 0 10px 0', textAlign: 'center' }}>
          {esRegistro ? 'Crear Cuenta' : 'Iniciar Sesión'}
        </h2>
        <p style={{ textAlign: 'center', color: '#888', fontSize: '0.9rem', marginBottom: '30px' }}>
          {esRegistro ? 'Únete al Club VIP de BarberClub' : 'Accede a tu cuenta para gestionar tus citas'}
        </p>

        <form onSubmit={handleSubmit}>
          
          {esRegistro && (
            <>
              <div style={styles.inputGroup}>
                <label style={styles.label}>Nombre Completo</label>
                <div style={styles.inputWrapper}>
                  <User size={18} style={styles.icon} />
                  <input style={styles.input} type="text" placeholder="Ej: Marc González" value={nombre} onChange={(e) => setNombre(e.target.value.replace(/[0-9]/g, '').slice(0, 120))} required />
                </div>
              </div>
              <div style={styles.inputGroup}>
                <label style={styles.label}>Teléfono Chileno</label>
                <div style={styles.inputWrapper}>
                  <input style={styles.input} type="tel" inputMode="tel" pattern="\+569[0-9]{8}" maxLength={12} placeholder="+56954234739" value={telefono} onChange={(e) => {
                    const digits = e.target.value.replace(/\D/g, '').slice(0, 11);
                    setTelefono(digits ? `+${digits}` : '');
                  }} required />
                </div>
              </div>
            </>
          )}

          {esRegistro ? (
            <div style={styles.inputGroup}>
              <label style={styles.label}>Correo Electrónico</label>
              <div style={styles.inputWrapper}>
                <Mail size={18} style={styles.icon} />
                <input style={styles.input} type="email" placeholder="cliente@correo.cl" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
            </div>
          ) : (
            <div style={styles.inputGroup}>
              <label style={styles.label}>Usuario</label>
              <div style={styles.inputWrapper}>
                <User size={18} style={styles.icon} />
                <input style={styles.input} type="text" value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
              </div>
            </div>
          )}

          {esRegistro && (
            <div style={styles.inputGroup}>
              <label style={styles.label}>Usuario</label>
              <div style={styles.inputWrapper}>
                <User size={18} style={styles.icon} />
                <input style={styles.input} type="text" value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
              </div>
            </div>
          )}

          <div style={styles.inputGroup}>
            <label style={styles.label}>Contraseña</label>
            <div style={styles.inputWrapper}>
              <Lock size={18} style={styles.icon} />
              <input style={styles.input} type="password" placeholder="••••••••" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
          </div>

          {esRegistro && (
            <label style={{ display: 'flex', gap: '10px', alignItems: 'flex-start', color: '#b8c3cc', fontSize: '0.82rem', lineHeight: '1.5', marginBottom: '15px' }}>
              <input
                type="checkbox"
                checked={aceptaPromociones}
                onChange={(e) => setAceptaPromociones(e.target.checked)}
                style={{ marginTop: '3px' }}
              />
              Acepto recibir promociones por correo. Al aceptar, recibiré un cupón único de 10% para mi próximo corte, sin vencimiento (opcional).
            </label>
          )}

          <button type="submit" style={styles.button}>
            {esRegistro ? 'REGISTRARSE' : 'INGRESAR'}
          </button>
        </form>

        {error && (
          <div role="alert" style={{ background: '#ffdad6', color: '#410002', padding: '12px', borderRadius: '8px', marginTop: '20px', fontSize: '0.9rem', textAlign: 'center', fontWeight: 'bold' }}>
            {error}
          </div>
        )}

        <div style={styles.toggleText}>
          {esRegistro ? '¿Ya tienes cuenta?' : '¿No tienes cuenta?'}{' '}
          <span style={styles.link} onClick={() => { setEsRegistro(!esRegistro); setError(''); }}>
            {esRegistro ? 'Inicia Sesión aquí' : 'Regístrate aquí'}
          </span>
        </div>
        {!esRegistro && (
          <div style={{ ...styles.toggleText, marginTop: '12px' }}>
            <button
              type="button"
              style={{ ...styles.link, background: 'none', border: 'none', font: 'inherit' }}
              onClick={() => {
                setModoRecuperacion('solicitar');
                setError('');
                setMensaje('');
              }}
            >
              ¿Olvidaste tu contraseña?
            </button>
          </div>
        )}
        {mensaje && (
          <div role="status" style={{ background: '#242117', color: '#f5f1e8', padding: '12px', borderRadius: '8px', marginTop: '16px', textAlign: 'center' }}>
            {mensaje}
          </div>
        )}
          </>
        )}

      </div>
    </div>
  );
};

export default Login;