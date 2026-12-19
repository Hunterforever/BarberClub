import { useState, useEffect } from 'react';
import { CheckCircle2, ShieldCheck, X } from 'lucide-react';
import { getActiveServices } from "../../api/servicesAPI.js";
import api from '../../api/axios.js';

export const Reservas = ({
  modalAbierto,
  setModalAbierto,
  sucursalPrevia,
  servicioPrevio,
  especialistaPrevio,
  usuario,
  authLoading,
}) => {
  // Estados para los datos
  const [sucursalesApi, setSucursalesApi] = useState([]);
  const [especialistasApi, setEspecialistasApi] = useState([]);
  const [serviciosApi, setServiciosApi] = useState([]);

  // Estados del formulario
  const [especialistaSel, setEspecialistaSel] = useState('');
  const [sucursalSel, setSucursalSel] = useState('');
  const [servicioSel, setServicioSel] = useState(servicioPrevio || '');
  const [paso, setPaso] = useState(1);
  const [fechaReserva, setFechaReserva] = useState('');
  const [horaReserva, setHoraReserva] = useState('');
  const [nombre, setNombre] = useState(usuario?.first_name || '');
  const [telefono, setTelefono] = useState((usuario?.telefono || '').replace(/^\+569/, ''));
  const [correo, setCorreo] = useState(usuario?.email || '');
  const [consentimiento, setConsentimiento] = useState(false);

  const [enviando, setEnviando] = useState(false);
  const [mensajeOk, setMensajeOk] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [correoNoEnviado, setCorreoNoEnviado] = useState(false);
  const [disponibilidad, setDisponibilidad] = useState({ clave: '', bloques: [], error: '' });
  const horasDisponibles = ['09:00', '10:00', '11:30', '13:00', '15:30', '17:00', '18:30'];
  const claveDisponibilidad = `${especialistaSel}:${fechaReserva}`;
  const resultadoDisponibilidad = disponibilidad.clave === claveDisponibilidad
    ? disponibilidad
    : { clave: claveDisponibilidad, bloques: [], error: '' };
  const bloquesOcupados = resultadoDisponibilidad.bloques;
  const errorDisponibilidad = resultadoDisponibilidad.error;
  const cargandoDisponibilidad = Boolean(
    especialistaSel && fechaReserva && disponibilidad.clave !== claveDisponibilidad
  );
  const horariosLibres = horasDisponibles.filter((hora) => !bloquesOcupados.includes(hora));
  const fechaMinima = new Date().toISOString().slice(0, 10);
  const especialistaPreseleccionado = especialistaPrevio
    ? especialistasApi.find((item) => item.nombre_completo === especialistaPrevio)
    : null;
  const sucursalPreseleccionada = especialistaPrevio
    ? sucursalesApi.find(
      (sucursal) => String(sucursal.id) === String(especialistaPreseleccionado?.sucursal)
    )
    : sucursalPrevia
      ? sucursalesApi.find(
        (sucursal) => sucursal.comuna.toLowerCase() === String(sucursalPrevia).toLowerCase()
      )
      : null;
  const sucursalesDisponibles = sucursalPrevia || especialistaPrevio
    ? (sucursalPreseleccionada ? [sucursalPreseleccionada] : [])
    : sucursalesApi;
  const especialistasDisponibles = especialistasApi.filter(
    (especialista) => String(especialista.sucursal) === String(sucursalSel)
      && (!especialistaPrevio || especialista.nombre_completo === especialistaPrevio)
  );

  // 1. Cargar datos desde la API (La conexión que quitamos)
  useEffect(() => {
    const cargarServicios = async () => {
      try {
        const data = await getActiveServices();

        setServiciosApi(data);
      }
      catch (e) {
        console.error('No se pudieron cargar los servicios:', e);
        setErrorMsg('No se pudo conectar con el servidor de reservas.');
      }

    }
    const cargarApi = async () => {
      try {
        const [rSuc, rEsp] = await Promise.all([
          api.get('/sucursales/'),
          api.get('/especialistas/'),

        ]);
        setSucursalesApi(rSuc.data);
        setEspecialistasApi(rEsp.data);
        if (especialistaPrevio) {
          const especialista = rEsp.data.find(
            (item) => item.nombre_completo === especialistaPrevio
          );
          if (especialista) {
            setSucursalSel(String(especialista.sucursal));
            setEspecialistaSel(String(especialista.id));
          } else {
            setErrorMsg('No encontramos este profesional en el catálogo de reservas.');
          }
        } else if (sucursalPrevia) {
          const sucursal = rSuc.data.find(
            (item) => item.comuna.toLowerCase() === String(sucursalPrevia).toLowerCase()
          );
          if (sucursal) {
            setSucursalSel(String(sucursal.id));
          } else {
            setErrorMsg('No encontramos esta sucursal en el catálogo de reservas.');
          }
        }
      } catch (e) {
        console.error('No se pudieron cargar sedes y especialistas:', e);
        setErrorMsg('No se pudo conectar con el servidor de reservas.');
      }
    };
    if (modalAbierto) cargarApi(), cargarServicios();
  }, [modalAbierto, servicioPrevio, especialistaPrevio, sucursalPrevia]);

  useEffect(() => {
    if (!especialistaSel || !fechaReserva) return undefined;

    const controller = new AbortController();
    api.get('/citas/disponibilidad/', {
      params: { especialista: especialistaSel, fecha: fechaReserva },
      signal: controller.signal,
    }).then((response) => {
      setDisponibilidad({
        clave: `${especialistaSel}:${fechaReserva}`,
        bloques: response.data.bloques_ocupados || [],
        error: '',
      });
    }).catch((error) => {
      if (error.code !== 'ERR_CANCELED') {
        setDisponibilidad({
          clave: `${especialistaSel}:${fechaReserva}`,
          bloques: [],
          error: 'No se pudo consultar la disponibilidad. Intenta nuevamente.',
        });
      }
    });
    return () => controller.abort();
  }, [especialistaSel, fechaReserva]);

  const handleContinuar = () => {
    setErrorMsg('');
    if (paso === 1 && !sucursalSel) {
      setErrorMsg('Selecciona la sucursal donde deseas atenderte.');
      return;
    }
    if (paso === 2 && !servicioSel) {
      setErrorMsg('Selecciona el servicio que deseas reservar.');
      return;
    }
    if (paso === 3 && !especialistaSel) {
      setErrorMsg('Selecciona un barbero o estilista.');
      return;
    }
    if (paso === 4) {
      if (errorDisponibilidad || cargandoDisponibilidad) {
        setErrorMsg('Espera a que se consulte la disponibilidad antes de continuar.');
        return;
      }
      if (!fechaReserva || !horaReserva) {
        setErrorMsg('Selecciona una fecha y una hora.');
        return;
      }
      if (bloquesOcupados.includes(horaReserva)) {
        setErrorMsg('Ese horario ya está ocupado. Selecciona otro turno.');
        return;
      }
    }
    setPaso((pasoActual) => Math.min(pasoActual + 1, 5));
  };


  // 3. Enviar la cita a Django (El POST que quitamos)
  const handleConfirmarCita = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setMensajeOk(null);

    if (authLoading) {
      setErrorMsg('Estamos verificando tu cuenta. Inténtalo nuevamente en un momento.');
      return;
    }

    if (!consentimiento) {
      setErrorMsg('Debes aceptar el consentimiento expreso (Ley N.° 21.719).');
      return;
    }

    setEnviando(true);
    try {
      const nombreLimpio = (usuario?.first_name || nombre).replace(/[0-9]/g, '').trim();
      const telefonoContacto = usuario?.telefono || `+569${telefono}`;
      const telefonoLimpio = telefonoContacto.replace(/^\+569/, '').replace(/\D/g, '').slice(0, 8);
      const correoContacto = usuario?.email || correo;
      if (!nombreLimpio || nombreLimpio.length < 3) {
        setErrorMsg('Ingrese un nombre válido con solo letras.');
        setEnviando(false);
        return;
      }
      if (!/^[0-9]{8}$/.test(telefonoLimpio)) {
        setErrorMsg('Ingrese 8 dígitos para el teléfono móvil chileno después de +569.');
        setEnviando(false);
        return;
      }
      if (!fechaReserva || !horaReserva) {
        setErrorMsg('Seleccione una fecha y una hora.');
        setEnviando(false);
        return;
      }
      const fechaHoraCompleta = `${fechaReserva}T${horaReserva}:00`;
      const fechaSeleccionada = new Date(fechaHoraCompleta);
      if (Number.isNaN(fechaSeleccionada.getTime()) || fechaSeleccionada <= new Date()) {
        setErrorMsg('Seleccione una fecha y hora futuras.');
        setEnviando(false);
        return;
      }
      const horaSeleccionada = horaReserva;
      if (bloquesOcupados.includes(horaSeleccionada)) {
        setErrorMsg('Ese horario ya está ocupado. Seleccione otro turno.');
        setEnviando(false);
        return;
      }
      // Aquí intentamos enviarlo al backend real
      const payload = {
        cliente_nombre: nombreLimpio,
        cliente_telefono: `+569${telefonoLimpio}`,
        cliente_correo: correoContacto,
        especialista: Number(especialistaSel),
        sucursal: Number(sucursalSel),
        servicio: Number(servicioSel),
        fecha_hora: fechaSeleccionada.toISOString(),
        consentimiento_aceptado: consentimiento,
        version_politica: 'v1.0-2026',
      };

      const res = await api.post('/citas/', payload);

      setMensajeOk(
        `¡Cita confirmada con ${res.data.especialista_nombre} en ${res.data.sucursal_nombre}!`
      );
      setCorreoNoEnviado(!res.data.correo_enviado);
    } catch (err) {
      if (err.response?.status === 409) {
        setErrorMsg(err.response.data.detail || err.response.data.error || 'El horario ya está ocupado.');
      } else {
        setErrorMsg(err.response?.data?.detail || 'No fue posible guardar la reserva.');
      }
    } finally {
      setEnviando(false);
    }
  };

  const pasos = ['Sucursal', 'Servicio', 'Profesional', 'Fecha y hora', 'Tus datos'];
  const handleInvalidField = (event) => {
    const field = event.target;
    if (field.validity.valueMissing) {
      const requiredMessages = {
        'reserva-sucursal': 'Selecciona una sucursal.',
        'reserva-servicio': 'Selecciona un servicio.',
        'reserva-especialista': 'Selecciona un profesional.',
        'reserva-fecha': 'Selecciona una fecha.',
        'reserva-hora': 'Selecciona una hora.',
        'reserva-nombre': 'Ingresa tu nombre completo.',
        'reserva-telefono': 'Ingresa tu teléfono móvil.',
        'reserva-correo': 'Ingresa tu correo electrónico.',
      };
      field.setCustomValidity(requiredMessages[field.id] || 'Completa este campo.');
    } else if (field.validity.patternMismatch && field.id === 'reserva-nombre') {
      field.setCustomValidity('Ingresa entre 3 y 120 caracteres usando solo letras y espacios.');
    } else if (field.validity.patternMismatch && field.id === 'reserva-telefono') {
      field.setCustomValidity('Ingresa los 8 dígitos del teléfono móvil después de +569.');
    } else if (field.validity.typeMismatch && field.id === 'reserva-correo') {
      field.setCustomValidity('Ingresa un correo electrónico válido.');
    } else if (field.validity.rangeUnderflow && field.id === 'reserva-fecha') {
      field.setCustomValidity('Selecciona una fecha igual o posterior a hoy.');
    } else {
      field.setCustomValidity('Revisa el formato ingresado.');
    }
  };
  const limpiarMensajeValidacion = (event) => {
    event.target.setCustomValidity('');
  };
  const styles = {
    backdrop: { position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0, 0, 0, 0.85)', backdropFilter: 'blur(5px)', zIndex: 9999, display: 'flex', justifyContent: 'center', alignItems: 'center', padding: '20px' },
    box: { backgroundColor: '#181a1f', border: '1px solid #333', borderRadius: '16px', width: '100%', maxWidth: '500px', padding: '30px', maxHeight: '90vh', overflowY: 'auto', boxShadow: '0 20px 40px rgba(0,0,0,0.5)' },
    inputGroup: { display: 'flex', flexDirection: 'column', gap: '5px', marginBottom: '15px' },
    label: { fontSize: '0.85rem', color: '#c9a227', fontWeight: 'bold' },
    input: { background: '#0d0d0d', border: '1px solid #333', padding: '12px', borderRadius: '8px', color: '#f5f1e8', fontFamily: 'inherit', outline: 'none' },
    button: { background: '#c9a227', color: '#000', border: 'none', padding: '15px', borderRadius: '8px', fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer', width: '100%', marginTop: '10px' },
    consent: { display: 'flex', gap: '10px', alignItems: 'flex-start', background: '#111318', padding: '15px', borderRadius: '8px', marginBottom: '15px' }
  };

  if (!modalAbierto) return null;
  const perfilContactoCompleto = Boolean(
    usuario?.first_name
    && /^\+569[0-9]{8}$/.test(usuario.telefono || '')
    && usuario.email
  );
  const correoDestino = usuario?.email || correo;

  return (
    <div style={styles.backdrop} onClick={(e) => { if (e.target === e.currentTarget) setModalAbierto(false); }}>
      <div style={styles.box}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
          <div>
            <h2 style={{ fontFamily: 'Georgia, serif', fontSize: '1.5rem', color: '#c9a227', margin: 0 }}>
              Reservar una hora
            </h2>
            {!mensajeOk && (
              <p style={{ color: '#b8c3cc', fontSize: '0.85rem', margin: '8px 0 0' }}>
                Paso {paso} de {pasos.length}: {pasos[paso - 1]}
              </p>
            )}
          </div>
          <button type="button" aria-label="Cerrar reserva" onClick={() => setModalAbierto(false)} style={{ background: 'transparent', border: 'none', color: '#b8c3cc', cursor: 'pointer' }}><X size={24} /></button>
        </div>

        {mensajeOk ? (
          <div role="status" aria-live="polite">
            <div style={{ background: '#d1ebdd', color: '#0d3522', padding: '12px', borderRadius: '8px', fontSize: '0.95rem' }}>
              <CheckCircle2 size={18} style={{ display: 'inline', marginRight: '6px', verticalAlign: 'middle' }} />
              {mensajeOk}
            </div>
            <p style={{ color: '#b8c3cc', lineHeight: '1.6' }}>
              {correoNoEnviado
                ? 'La reserva quedó confirmada, pero no fue posible enviar el correo. Guarda tu número de reserva y contacta al local.'
                : `Enviamos la confirmación a ${correoDestino}, junto con el enlace para cancelar antes de la hora de inicio.`}
            </p>
            <button type="button" onClick={() => setModalAbierto(false)} style={styles.button}>CERRAR</button>
          </div>
        ) : (
          <form
            lang="es"
            onInvalid={handleInvalidField}
            onInputCapture={limpiarMensajeValidacion}
            onChangeCapture={limpiarMensajeValidacion}
            onSubmit={paso === 5 ? handleConfirmarCita : (e) => { e.preventDefault(); handleContinuar(); }}
          >
            {paso === 1 && (
              <div style={styles.inputGroup}>
                <label style={styles.label} htmlFor="reserva-sucursal">¿En qué sucursal?</label>
                <select id="reserva-sucursal" style={styles.input} value={sucursalSel} onChange={(e) => {
                  setSucursalSel(e.target.value);
                  if (!especialistaPrevio) setEspecialistaSel('');
                }} required>
                  <option value="">Selecciona una sucursal...</option>
                  {sucursalesDisponibles.map((s) => <option key={s.id} value={s.id}>{s.nombre} — {s.comuna}</option>)}
                </select>
              </div>
            )}

            {paso === 2 && (
              <div style={styles.inputGroup}>
                <label style={styles.label} htmlFor="reserva-servicio">¿Qué servicio deseas?</label>
                <select id="reserva-servicio" style={styles.input} value={servicioSel} onChange={(e) => setServicioSel(e.target.value)} required>
                  <option value="">Selecciona un servicio...</option>
                  {serviciosApi.map((srv) => <option key={srv.id} value={srv.id}>{srv.nombre} — {srv.duracion_minutos} min (${srv.precio.toLocaleString('es-CL')})</option>)}
                </select>
              </div>
            )}

            {paso === 3 && (
              <div style={styles.inputGroup}>
                <label style={styles.label} htmlFor="reserva-especialista">Elige a tu profesional</label>
                <select id="reserva-especialista" style={styles.input} value={especialistaSel} onChange={(e) => setEspecialistaSel(e.target.value)} required>
                  <option value="">Selecciona barbero o estilista...</option>
                  {especialistasDisponibles
                    .map((e) => <option key={e.id} value={e.id}>{e.nombre_completo} ({e.sucursal_comuna})</option>)}
                </select>
              </div>
            )}

            {paso === 4 && (
              <div style={styles.inputGroup}>
                <label style={styles.label}>Selecciona fecha y hora</label>
                <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: '10px' }}>
                  <input
                    id="reserva-fecha"
                    style={styles.input}
                    type="date"
                    min={fechaMinima}
                    value={fechaReserva}
                    onChange={(e) => {
                      const fechaSeleccionada = e.target.value;
                      if (new Date(`${fechaSeleccionada}T12:00:00`).getDay() === 0) {
                        setErrorMsg('No se realizan reservas los domingos. Selecciona otro día.');
                        setFechaReserva('');
                        setHoraReserva('');
                        return;
                      }
                      setErrorMsg('');
                      setFechaReserva(fechaSeleccionada);
                      setHoraReserva('');
                    }}
                    required
                    aria-label="Fecha de la reserva"
                  />
                  <select
                    id="reserva-hora"
                    style={styles.input}
                    value={horaReserva}
                    onChange={(e) => setHoraReserva(e.target.value)}
                    required
                    aria-label="Hora de la reserva"
                    disabled={!fechaReserva || cargandoDisponibilidad}
                  >
                    <option value="">{cargandoDisponibilidad ? 'Consultando...' : 'Selecciona hora'}</option>
                    {horasDisponibles.map((hora) => (
                      <option key={hora} value={hora} disabled={bloquesOcupados.includes(hora)}>
                        {hora} {bloquesOcupados.includes(hora) ? '- Ocupado' : 'HRS'}
                      </option>
                    ))}
                  </select>
                </div>
                <span style={{ color: '#b8c3cc', fontSize: '0.82rem', marginTop: '8px' }}>
                  No se realizan reservas los domingos.
                </span>
                {!cargandoDisponibilidad && fechaReserva && horariosLibres.length === 0 && (
                  <span role="status" style={{ color: '#eab32e', fontSize: '0.82rem', marginTop: '8px' }}>
                    No encontramos horarios disponibles para esta fecha y profesional.
                  </span>
                )}
                {errorDisponibilidad && (
                  <span role="alert" style={{ color: '#ffb4ab', fontSize: '0.82rem', marginTop: '8px' }}>
                    {errorDisponibilidad}
                  </span>
                )}
                <span style={{ color: '#b8c3cc', fontSize: '0.82rem', marginTop: '8px' }}>
                  Se permite una reserva por persona al día.
                </span>
              </div>
            )}

            {paso === 5 && (
              <>
                <div style={{ ...styles.consent, display: 'block', color: '#b8c3cc', lineHeight: '1.7' }}>
                  <strong style={{ color: '#c9a227' }}>Resumen de tu reserva</strong>
                  <br />{sucursalesApi.find((s) => String(s.id) === String(sucursalSel))?.comuna}
                  {' · '}{serviciosApi.find((s) => String(s.id) === String(servicioSel))?.nombre}
                  {' · '}{especialistasApi.find((e) => String(e.id) === String(especialistaSel))?.nombre_completo}
                  <br />{fechaReserva} · {horaReserva}
                </div>
                {authLoading ? (
                  <p role="status" style={{ color: '#b8c3cc' }}>Verificando tu cuenta para completar tus datos...</p>
                ) : perfilContactoCompleto ? (
                  <div style={{ ...styles.consent, display: 'block', color: '#b8c3cc', lineHeight: '1.7' }}>
                    <strong style={{ color: '#c9a227' }}>Reservando como {usuario.first_name}</strong>
                    <br />{usuario.telefono} · {usuario.email}
                  </div>
                ) : (
                  <>
                    <div style={styles.inputGroup}><label style={styles.label} htmlFor="reserva-nombre">Nombre completo</label><input id="reserva-nombre" style={styles.input} type="text" autoComplete="name" placeholder="Ej: Juan Pérez" value={nombre} onChange={(e) => setNombre(e.target.value.replace(/[0-9]/g, '').slice(0, 120))} pattern="[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]{3,120}" required /></div>
                    <div style={styles.inputGroup}>
                      <label style={styles.label} htmlFor="reserva-telefono">Teléfono móvil chileno</label>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <span style={{ ...styles.input, flexShrink: 0, borderRight: 'none', color: '#c9a227' }}>+569</span>
                        <input
                          id="reserva-telefono"
                          style={{ ...styles.input, width: '100%' }}
                          type="tel"
                          inputMode="numeric"
                          autoComplete="tel-national"
                          pattern="[0-9]{8}"
                          maxLength={8}
                          placeholder="54234739"
                          value={telefono}
                          onChange={(e) => setTelefono(e.target.value.replace(/\D/g, '').slice(0, 8))}
                          required
                        />
                      </div>
                    </div>
                    <div style={styles.inputGroup}><label style={styles.label} htmlFor="reserva-correo">Correo electrónico</label><input id="reserva-correo" style={styles.input} type="email" autoComplete="email" placeholder="cliente@correo.cl" value={correo} onChange={(e) => setCorreo(e.target.value)} required /></div>
                  </>
                )}
                <div style={styles.consent}>
                  <input type="checkbox" id="consent-ley" checked={consentimiento} onChange={(e) => setConsentimiento(e.target.checked)} style={{ marginTop: '3px', cursor: 'pointer' }} />
                  <label htmlFor="consent-ley" style={{ fontSize: '0.8rem', color: '#b8c3cc', cursor: 'pointer', lineHeight: '1.4' }}>
                    <ShieldCheck size={14} style={{ display: 'inline', color: '#c9a227', verticalAlign: 'text-bottom' }} /> Autorizo el uso de mis datos para gestionar esta reserva, conforme a la <strong>Ley N.° 21.719</strong>.
                  </label>
                </div>
                <details style={{ color: '#b8c3cc', fontSize: '0.8rem', lineHeight: '1.5', margin: '0 0 15px' }}>
                  <summary style={{ color: '#c9a227', cursor: 'pointer' }}>
                    ¿Qué significa esta ley y qué datos se usarán?
                  </summary>
                  <div style={{ padding: '8px 4px 0' }}>
                    <p>
                      Para crear y administrar tu reserva, BarberClub utilizará tu nombre,
                      teléfono, correo y los datos de la cita (sucursal, servicio, profesional,
                      fecha y hora). Se usarán para coordinar la atención y enviarte avisos
                      necesarios, como la confirmación o información para cancelar.
                    </p>
                    <p>
                      La Ley N.° 21.719 regula la protección y el tratamiento de datos
                      personales en Chile. Exige informar para qué se usan, limitar su uso a
                      esos fines, resguardarlos y conservarlos solo durante el tiempo
                      necesario, salvo que una obligación legal requiera mantenerlos.
                    </p>
                    <p>
                      Puedes solicitar acceso, rectificación, supresión, oposición,
                      portabilidad o bloqueo de tus datos, conforme a los requisitos y
                      excepciones de la ley. Para consultas o solicitudes, escribe a{' '}
                      <a href="mailto:concierge@barberclub.cl" style={{ color: '#c9a227' }}>
                        concierge@barberclub.cl
                      </a>.
                    </p>
                    <p>
                      Esta autorización cubre la gestión de la reserva, no el envío de
                      publicidad ni promociones; esa preferencia se solicita por separado.
                      <br />
                      <a
                        href="https://www.bcn.cl/leychile/navegar?idNorma=1209272"
                        target="_blank"
                        rel="noreferrer"
                        style={{ color: '#c9a227' }}
                      >
                        Consultar el texto oficial de la ley
                      </a>
                    </p>
                  </div>
                </details>
              </>
            )}

            {errorMsg && <div role="alert" style={{ background: '#ffdad6', color: '#410002', padding: '10px', borderRadius: '8px', marginTop: '15px', fontSize: '0.85rem' }}>{errorMsg}</div>}
            <div style={{ display: 'flex', gap: '10px', marginTop: '10px' }}>
              {paso > 1 && (
                <button type="button" onClick={() => { setErrorMsg(''); setPaso((pasoActual) => pasoActual - 1); }} style={{ ...styles.button, background: '#30343b', color: '#f5f1e8' }}>
                  ATRÁS
                </button>
              )}
              <button
                type="submit"
                style={styles.button}
                disabled={enviando || authLoading || (paso === 4 && (cargandoDisponibilidad || Boolean(errorDisponibilidad)))}
              >
                {paso === 5 ? (enviando ? 'CONFIRMANDO...' : 'CONFIRMAR RESERVA') : 'CONTINUAR'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};

export default Reservas;