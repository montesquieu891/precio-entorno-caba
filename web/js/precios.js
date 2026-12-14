import { estado } from './estado.js';
import { cambiarContexto } from './filtros.js';
import { $, esc, numero } from './formato.js';
import { elegirBarrioAlerta, renderPanel } from './vista.js';

const PRESUPUESTO = { 'venta-USD': 110000, 'alquiler-ARS': 800000, 'alquiler-USD': 900 };

// Precios de la primera tanda. Respaldo de costos y decisiones en docs/modelo-de-negocio.md. El precio principal va en
// pesos (precios a consumidores en moneda local) y el dólar es referencia. Hoy no se cobra: los niveles pagos anotan
// el interés con la alerta por mail. El orden pone primero el nivel más caro, que funciona como ancla.
const PRECIOS = {
  tipoCambio: 1450, // ARS por USD de referencia. Fijar el real antes de cobrar.
  actualizado: '20/11/2026',
  cupos: 20,
  niveles: [
    { id: 'acompanado', nombre: 'Buscar acompañado', ars: 42000, usd: 29,
      resumen: 'Además, una persona revisa los avisos que elijas.',
      incluye: ['Todo lo de Buscar', 'Una persona revisa hasta 5 avisos que elijas y te dice qué preguntar antes de visitar'],
      boton: 'Anotarme en la primera tanda' },
    { id: 'buscar', nombre: 'Buscar', ars: 13000, usd: 9, recomendado: true,
      resumen: 'Seguimos tu búsqueda 30 días y te mandamos cada aviso nuevo con su lectura.',
      incluye: ['Hasta 3 avisos nuevos por correo, cada uno con su comparación frente a parecidos y el motivo',
        'Segunda opinión sobre avisos que encuentres en otros portales',
        'Un resumen de cada aviso para reenviar a tu pareja o tu familia'],
      boton: 'Anotarme en la primera tanda' },
    { id: 'explorar', nombre: 'Explorar', ars: 0, usd: 0,
      resumen: 'Mirá dónde te rinde el presupuesto antes de buscar departamento.',
      incluye: ['Barrios donde te rinde el presupuesto y su entorno en el mapa',
        'Avisos con su comparación frente a parecidos del barrio',
        'Alerta por mail, gratis durante el lanzamiento'],
      boton: 'Empezar gratis' },
  ],
};

function precioNivel(n) {
  return n.ars ? `ARS ${numero.format(n.ars)}` : 'Gratis';
}

// Página de precios: titular de resultado, niveles con su precio en pesos y las respuestas a las dudas más probables
// donde aparecen (precio, confianza, privacidad, renovación y garantía).
function renderPrecios() {
  const tarjetas = PRECIOS.niveles.map((n) => `<article class="nivel${n.recomendado ? ' nivel-recomendado' : ''}">
      ${n.recomendado ? '<p class="nivel-marca">Recomendado</p>' : ''}
      <h3>${esc(n.nombre)}</h3>
      <p class="nivel-precio">${precioNivel(n)}</p>
      <p class="nivel-detalle">${n.ars ? `≈ USD ${n.usd} · por búsqueda, 30 días` : 'Sin registrarte'}</p>
      <p class="nivel-resumen">${esc(n.resumen)}</p>
      <ul>${n.incluye.map((i) => `<li>${esc(i)}</li>`).join('')}</ul>
      <button class="${n.recomendado ? 'boton-primario' : 'boton-secundario'}" type="button" data-anotarme="${n.id}">${esc(n.boton)}</button>
    </article>`).join('');
  return `<p class="precios-titular">Seguí buscando donde buscás. Nosotros te decimos qué aviso vale la llamada.</p>
    <p class="nota">Primera tanda: tomamos ${PRECIOS.cupos} búsquedas, porque una persona del equipo prepara cada correo.
      Hoy no cobramos: te anotás con tu mail y te escribimos cuando abra. Recién ahí decidís si pagás.</p>
    <div class="niveles">${tarjetas}</div>
    <ul class="precios-dudas">
      <li><strong>No es una tasación.</strong> Comparamos precios publicados con avisos parecidos del mismo barrio.</li>
      <li><strong>Nadie paga para aparecer.</strong> No cobramos a inmobiliarias ni a anunciantes.</li>
      <li><strong>Tu mail se usa solo para tu búsqueda.</strong> No lo vendemos ni se lo pasamos a inmobiliarias.</li>
      <li><strong>Pago único por 30 días,</strong> sin renovación automática.</li>
      <li><strong>Garantía Tres Avisos:</strong> en la tanda paga, si en 30 días no te llegan al menos 3 avisos nuevos que cumplan lo imprescindible, te devolvemos todo.</li>
      <li><strong>De dónde salen los avisos:</strong> inmobiliarias y portales con permiso de lectura, revisados cada 2 días.</li>
    </ul>
    <p class="fuente">Precio final por búsqueda. El valor en dólares es de referencia, a ARS ${numero.format(PRECIOS.tipoCambio)} por USD (${PRECIOS.actualizado}).</p>`;
}

function nivelInteres() {
  return PRECIOS.niveles.find((n) => n.id === estado.interes) || PRECIOS.niveles.find((n) => n.recomendado);
}

function abrirPrecios() {
  $('#precios-contenido').innerHTML = renderPrecios();
  const dialogo = $('#dialogo-precios');
  if (!dialogo.open) dialogo.showModal();
}

// Un nivel pago lleva al alta de la alerta con mail, con el nivel anotado. El mail solo funciona con datos reales.
async function anotarse(nivel) {
  $('#dialogo-precios').close();
  if (nivel === 'explorar') return;
  estado.interes = nivel;
  if (estado.modo !== 'real') {
    estado.modo = 'real';
    await cambiarContexto();
  }
  if (estado.seleccionado) {
    estado.pestana = 'alerta';
    renderPanel();
    ($('#mail-alerta') || $('#crear-alerta'))?.focus();
  } else {
    elegirBarrioAlerta();
  }
}

export { PRESUPUESTO, abrirPrecios, anotarse, nivelInteres, precioNivel };
