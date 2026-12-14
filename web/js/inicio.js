import { bloqueError } from './api.js';
import { desdeEnlace, estado, guardado } from './estado.js';
import { conectarEventos } from './eventos.js';
import { pintarLugarFijo, plegarPanel, renderLugarFijo, renderNecesidades } from './filtros.js';
import { $, celular } from './formato.js';
import { pistaMapa, renderChips, renderLeyenda } from './leyenda.js';
import { actualizarCapas, encuadrar, mapa, mostrarAvisoMapa, pintarCoropletas, precargarMapa, prepararMapa } from './mapa.js';
import { cargarRadar } from './radar.js';
import { abrirRecorrido, debeMostrarRecorrido } from './recorrido.js';
import { cargarBarrios, cargarEstado, recordarVista, renderPanel, seleccionar, sincronizarControles } from './vista.js';
import { actualizarZona, renderHerramientasZona } from './zona.js';

// La barra flota sobre el mapa y puede ocupar una o dos filas: la hoja y los controles se ubican debajo.
function seguirAltoBarra() {
  const barra = document.querySelector('.barra');
  if (!barra || typeof ResizeObserver === 'undefined') return;
  const fijar = () => {
    const filas = [...barra.querySelectorAll('.marca, .barra-extremo, .filtros, .filtros-movil')].map((n) => n.getBoundingClientRect());
    const alto = Math.max(0, ...filas.map((r) => r.bottom)) - barra.getBoundingClientRect().top;
    if (alto > 0) document.documentElement.style.setProperty('--barra-real', `${Math.round(alto)}px`);
  };
  new ResizeObserver(fijar).observe(barra);
  const herramientas = document.querySelector('.mapa-arriba');
  if (herramientas) new ResizeObserver(() => {
    document.documentElement.style.setProperty('--alto-herramientas', `${Math.ceil(herramientas.getBoundingClientRect().height)}px`);
  }).observe(herramientas);
  fijar();
}

async function cargarInicio() {
  $('#contenido').innerHTML = `<header class="portada" aria-busy="true">
      <p class="recorrido-etapa">Comparación de barrios</p>
      <h1 class="titulo-lista" id="titulo-vista" tabindex="-1">Elegí dónde buscar</h1>
      <p class="portada-guia">Compará los barrios de CABA según tu presupuesto y lo que necesitás cerca, y después mirá los avisos.</p>
      <p class="nota cargando" role="status">Cargando los barrios y los avisos publicados…</p>
    </header>
    <ul class="barrios esqueleto" aria-hidden="true">${'<li></li>'.repeat(4)}</ul>`;
  // La lista solo necesita los barrios. El estado (catálogo, «Dónde comer») y el radar llegan cuando llegan.
  const extras = Promise.allSettled([cargarEstado(), cargarRadar()]);
  try {
    await cargarBarrios();
    renderPanel();
    renderLeyenda();
    pistaMapa();
    if (estado.zona) actualizarZona();
  } catch (error) {
    $('#contenido').innerHTML = bloqueError(`No se pudieron cargar los barrios. ${error.message}`, 'inicio');
    return;
  }
  await extras;
  renderPanel();
}

async function iniciar() {
  seguirAltoBarra();
  renderNecesidades();
  renderLugarFijo();
  renderHerramientasZona();
  sincronizarControles();
  conectarEventos();
  if (debeMostrarRecorrido(guardado) && !desdeEnlace) abrirRecorrido();
  if (celular()) plegarPanel(true);
  renderChips();
  precargarMapa();
  pistaMapa();
  // Mapa y datos en paralelo: antes el mapa esperaba a que llegaran los barrios y quedaba vacío.
  const inicio = cargarInicio();
  abrirBarrioDelEnlace(inicio);
  try {
    await prepararMapa();
    // Si la persona eligió un barrio mientras el mapa cargaba, se aplica ahora.
    if (estado.seleccionado) {
      mapa.setFeatureState({ source: 'barrios', id: estado.seleccionado }, { sel: true });
      encuadrar(estado.seleccionado, true);
    }
    pintarCoropletas();
    pintarLugarFijo();
    await actualizarCapas();
  } catch (error) {
    mostrarAvisoMapa(`El mapa no se pudo preparar: ${error.message}`);
  }
  await inicio;
  pintarCoropletas();
  renderLeyenda();
}

// El barrio de un enlace se abre recién con la lista: así se sabe si existe. Uno desconocido se ignora.
async function abrirBarrioDelEnlace(inicio) {
  await inicio;
  const nombre = desdeEnlace?.barrio;
  if (nombre && !estado.seleccionado && estado.barrios.some((b) => b.barrio === nombre)) {
    await seleccionar(nombre, { historial: false });
    recordarVista();
  }
}

export { cargarInicio, iniciar };
