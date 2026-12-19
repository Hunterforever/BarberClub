import "../../style/Servicios.css";
import "../reservas/Reservas.jsx"

const SERVICE_IMAGES = {
    'corte clasico': '/images/services/corte-clasico.jpg',
    'corte y barba': '/images/services/corte-barba.jpg',
    'colorimetria unisex': '/images/services/colorimetria.jpg',
    'tratamiento integral unisex': '/images/services/tratamiento-integral.jpg',
};

const SERVICE_DETAILS = {
    'corte clasico': 'Asesoría de estilo, corte clásico con tijera o máquina y acabado final.',
    'corte y barba': 'Corte personalizado, perfilado de barba y acabado con productos de cuidado.',
    'colorimetria unisex': 'Evaluación del tono, aplicación de color y recomendaciones para mantenerlo.',
    'tratamiento integral unisex': 'Combina corte de autor, cuidado capilar o afeitado tradicional, masaje craneal y peinado final.',
};

const normalizeServiceName = (name = '') => name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim()
    .toLowerCase();

function ServiceCard({ servicio, onBooking }) {
    const serviceKey = normalizeServiceName(servicio.nombre);
    const imageFallback = SERVICE_IMAGES[serviceKey] || '/barberclub_logo2.png';
    const imageSource = servicio.imagen || imageFallback;
    const description = servicio.descripcion?.trim() || SERVICE_DETAILS[serviceKey] || 'Consulta los detalles de este servicio con nuestro equipo al reservar.';

    return (
        <div className="bc-services__card">

            <div className="bc-services__image-wrapper">
                <img
                    src={imageSource}
                    alt={`Imagen relacionada con ${servicio.nombre}`}
                    className="bc-services__image"
                    onError={(event) => {
                        event.currentTarget.onerror = null;
                        event.currentTarget.src = imageFallback;
                    }}
                />

                <span className="bc-services__badge">
                    {servicio.categoria === 'RITUAL' ? 'TRATAMIENTO' : servicio.categoria}
                </span>

                <span className="bc-services__time">
                    {servicio.duracion_minutos} min
                </span>
            </div>

            <div className="bc-services__content">

                <h3 className="bc-services__card-title">
                    {servicio.nombre}
                </h3>

                <p className="bc-services__description">
                    <strong>Incluye: </strong>{description}
                </p>

                <div className="bc-services__footer">

                    <div>
                        <div className="bc-services__investment-label">
                            INVERSIÓN
                        </div>

                        <div className="bc-services__price">
                            $
                            {servicio.precio.toLocaleString("es-CL")}
                        </div>
                    </div>

                    <button
                        className="app-button app-button--primary"
                        onClick={() => onBooking('', servicio.id)}
                    >
                        RESERVAR
                    </button>

                </div>

            </div>

        </div>
    );
}

export default ServiceCard;