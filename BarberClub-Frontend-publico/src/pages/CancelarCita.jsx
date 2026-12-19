import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, ShieldCheck } from 'lucide-react';
import api from '../api/axios';

export default function CancelarCita() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';
  const [procesando, setProcesando] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [error, setError] = useState('');

  const confirmarCancelacion = async () => {
    setProcesando(true);
    setError('');
    try {
      const { data } = await api.post('/citas/cancelar-link/', { token });
      setResultado({
        detalle: data.detail,
        correoEnviado: data.correo_enviado,
        yaCancelada: data.ya_cancelada,
      });
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail
        || 'No pudimos cancelar la reserva. Contacta al local para recibir ayuda.'
      );
    } finally {
      setProcesando(false);
    }
  };

  return (
    <main style={{ background: '#0d0d0d', color: '#f5f1e8', minHeight: '70vh', display: 'grid', placeItems: 'center', padding: '40px 20px' }}>
      <section style={{ width: 'min(100%, 560px)', background: '#181a1f', border: '1px solid #333', borderRadius: '16px', padding: '36px', textAlign: 'center' }}>
        <ShieldCheck size={36} color="#c9a227" aria-hidden="true" />
        <h1 style={{ fontFamily: 'Georgia, serif', fontWeight: 'normal', margin: '18px 0 12px' }}>
          Cancelar una reserva
        </h1>

        {resultado ? (
          <div role="status" aria-live="polite">
            <CheckCircle2 size={22} color="#78c99a" aria-hidden="true" />
            <p style={{ color: '#b8c3cc', lineHeight: '1.6' }}>{resultado.detalle}</p>
            <p style={{ color: '#b8c3cc', lineHeight: '1.6' }}>
              {resultado.yaCancelada
                ? 'No se envió un correo nuevo porque la reserva ya estaba cancelada.'
                : resultado.correoEnviado
                  ? 'Te enviamos un correo confirmando la cancelación.'
                  : 'La reserva quedó cancelada, pero no se pudo enviar el correo de confirmación.'}
            </p>
          </div>
        ) : (
          <>
            <p style={{ color: '#b8c3cc', lineHeight: '1.6' }}>
              Confirma si deseas cancelar tu hora antes de la hora de inicio de la cita.
            </p>
            {!token && (
              <p role="alert" style={{ color: '#ffb4ab' }}>
                El enlace no contiene un código de cancelación válido.
              </p>
            )}
            {error && <p role="alert" style={{ color: '#ffb4ab' }}>{error}</p>}
            <button
              type="button"
              onClick={confirmarCancelacion}
              disabled={!token || procesando}
              style={{ background: '#c9a227', color: '#000', border: 'none', borderRadius: '8px', padding: '14px 22px', fontWeight: 'bold', cursor: token && !procesando ? 'pointer' : 'not-allowed', opacity: token && !procesando ? 1 : 0.6 }}
            >
              {procesando ? 'PROCESANDO...' : 'CONFIRMAR CANCELACIÓN'}
            </button>
          </>
        )}

        <div style={{ marginTop: '22px' }}>
          <Link to="/" style={{ color: '#c9a227' }}>Volver a BarberClub</Link>
        </div>
      </section>
    </main>
  );
}
