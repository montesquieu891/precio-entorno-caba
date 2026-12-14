import { abrirAlertas, abrirBusqueda, actualizarAlerta, cambiarBarrioAlerta, confirmarQuitar, crearAlerta, deshacerQuitar, quitando, quitarBusqueda } from './alertas.js';
import { api, avisar } from './api.js';
import { NECESIDADES, capasQueImportan, explorador } from './datos.js';
import { consulta, estado, guardar, urlVista } from './estado.js';
import { PESTANAS, cargarLugares, cargarParecidos, costoMensual, elegirColectivo, notaPrecision, puntoDeBusqueda, quitarColectivo, renderFicha } from './ficha.js';
import { abrirPanelImporta, aplicarNecesidades, cambiarContexto, fijarLugar, plegarPanel, renderLugarFijo, renderNecesidades, textoNecesidadMarcada } from './filtros.js';
import { $, MIN_RESENAS_BAJO, celular, dinero, enteroDe, esc, numero } from './formato.js';
import { cargarInicio } from './inicio.js';
import { alternarCapa, capasIniciales, pistaMapa, renderChips, renderControles, renderLeyenda } from './leyenda.js';
import { actualizarComparador, renderComparacion, renderLista } from './lista.js';
import { abrirPin, actualizarCapas, avisosEnMapa, claveUbicacion, encuadrar, encuadrarPin, mapa, marcarHover, pintarCoropletas, popupAviso } from './mapa.js';
import { abrirOpinion, enviarOpinion, selectorMonedaOpinion } from './opinion.js';
import { PRESUPUESTO, abrirPrecios, anotarse } from './precios.js';
import { abrirFuentes, cargarRadar, detalleFuentesRadar, detalleRadar, detalleSinBarrio, fechaCorta } from './radar.js';
import { recorrido } from './recorrido.js';
import { cargarAvisos, copiarEnlace, elegirBarrioAlerta, recargar, recordarVista, renderPanel, restaurarPosicion, seleccionar, sincronizarControles } from './vista.js';
import { actualizarZona, empezarZona, encuadrarZona, pintarZona, quitarZona, renderHerramientasZona, salirDelDibujo, terminarZona } from './zona.js';

function conectarEventos() {
  const dialogoMapa = $('#dialogo-mapa');
  const ubicarLeyenda = () => {
    const destino = $(dialogoMapa.open || celular() ? '#leyenda-dialogo' : '#leyenda-mapa');
    if ($('#leyenda').parentElement !== destino) destino.append($('#leyenda'));
    // Nivel de escuelas, día/noche del ruido y filtros de delitos quedan sobre el mapa, junto a las capas que
    // filtran; con el diálogo abierto se mudan a él. Los eventos están en el contenedor y viajan con él.
    const controles = $('#capa-controles');
    const lugar = $(dialogoMapa.open ? '#controles-dialogo' : '.mapa-arriba');
    if (controles.parentElement !== lugar) lugar.prepend(controles);
  };
  ubicarLeyenda();
  window.addEventListener('resize', ubicarLeyenda);
  dialogoMapa.addEventListener('close', ubicarLeyenda);
  $('#abrir-mapa').addEventListener('click', () => {
    estado.leyendaCerrada = false;
    renderLeyenda();
    dialogoMapa.showModal();
    ubicarLeyenda();
  });
  $('#centrar-mapa').addEventListener('click', () => encuadrar(estado.seleccionado));
  $('#capas-preferidas').addEventListener('click', () => {
    estado.capas = capasIniciales();
    renderChips();
    actualizarCapas();
  });
  $('#apagar-capas').addEventListener('click', () => {
    estado.capas.clear();
    renderChips();
    actualizarCapas();
  });
  const dialogoComparacion = $('#dialogo-comparacion');
  const abrirComparacion = () => {
    $('#comparacion-contenido').innerHTML = renderComparacion();
    dialogoComparacion.showModal();
  };
  $('#comparacion-pie').addEventListener('click', (e) => {
    if (e.target.closest('button') && estado.comparando.size >= 2) abrirComparacion();
  });
  $('#contenido').addEventListener('change', (e) => {
    if (e.target.matches('[data-comparar]')) {
      const barrio = e.target.dataset.comparar;
      if (e.target.checked && estado.comparando.size < 3) estado.comparando.add(barrio);
      else estado.comparando.delete(barrio);
      actualizarComparador();
    }
    if (e.target.id === 'orden-barrios') {
      estado.ordenBarrios = e.target.value;
      renderLista();
      pintarCoropletas();
      renderLeyenda();
      $('#orden-barrios').focus({ preventScroll: true });
    }
  });
  $('#contenido').addEventListener('click', (e) => {
    if (e.target.closest('#abrir-comparacion')) {
      abrirComparacion();
    }
    if (e.target.closest('#limpiar-comparacion')) {
      estado.comparando.clear();
      actualizarComparador();
    }
  });
  dialogoComparacion.addEventListener('click', (e) => {
    const elegido = e.target.closest('[data-elegir-comparado]');
    if (elegido) {
      dialogoComparacion.close();
      seleccionar(elegido.dataset.elegirComparado);
    }
    if (e.target.closest('[data-fuentes-comparacion]')) {
      dialogoComparacion.close();
      abrirFuentes();
    }
  });
  recordarVista();
  let navegacion = 0;
  window.addEventListener('popstate', async (e) => {
    const turno = ++navegacion;
    const vista = e.state?.lugaVista || { barrio: null, pestana: 'entorno', scroll: 0 };
    await seleccionar(vista.barrio, { historial: false });
    if (turno !== navegacion || estado.seleccionado !== vista.barrio) return;
    estado.pestana = PESTANAS.some(([clave]) => clave === vista.pestana) ? vista.pestana : 'entorno';
    renderPanel();
    restaurarPosicion(vista);
    // La entrada guardaba los filtros de su momento; la URL muestra los de ahora, que son los que se ven.
    window.history.replaceState(e.state, '', urlVista());
  });
  document.addEventListener('keydown', (e) => {
    const radio = e.target.closest('[role="radio"]');
    if (!radio || !['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const radios = [...radio.closest('[role="radiogroup"]').querySelectorAll('[role="radio"]')];
    const i = radios.indexOf(radio);
    const j = e.key === 'Home' ? 0 : e.key === 'End' ? radios.length - 1
      : (i + (['ArrowRight', 'ArrowDown'].includes(e.key) ? 1 : -1) + radios.length) % radios.length;
    e.preventDefault();
    radios[j].focus();
    radios[j].click();
  });
  const alternarFiltros = $('#alternar-filtros');
  const cerrarFiltros = () => {
    $('.barra').classList.remove('filtros-abiertos');
    alternarFiltros.setAttribute('aria-expanded', 'false');
    alternarFiltros.textContent = 'Cambiar filtros';
    $('#importa').hidden = true;
    $('#abrir-importa').setAttribute('aria-expanded', 'false');
  };
  $('#lugar-fijo')?.addEventListener('change', (e) => {
    if (e.target.id !== 'lugar-hospital' || e.target.value === '') return;
    const h = estado.hospitales?.[Number(e.target.value)];
    if (h) fijarLugar({ nombre: h.nombre, lon: h.lon, lat: h.lat });
  });
  $('#lugar-fijo')?.addEventListener('click', (e) => {
    if (e.target.id === 'quitar-lugar') fijarLugar(null);
    if (e.target.id !== 'marcar-lugar') return;
    estado.eligiendoLugar = !estado.eligiendoLugar;
    if (!estado.eligiendoLugar) { renderLugarFijo(); return; }
    cerrarFiltros();
    if (mapa) mapa.getCanvas().style.cursor = 'crosshair';
    avisar('Tocá el mapa donde está tu lugar fijo.');
  });
  alternarFiltros.addEventListener('click', () => {
    const abrir = alternarFiltros.getAttribute('aria-expanded') !== 'true';
    if (!abrir) { cerrarFiltros(); return; }
    $('.barra').classList.toggle('filtros-abiertos', abrir);
    alternarFiltros.setAttribute('aria-expanded', abrir);
    alternarFiltros.textContent = 'Listo, ver barrios';
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && celular() && alternarFiltros.getAttribute('aria-expanded') === 'true' && $('#importa').hidden) {
      cerrarFiltros();
      alternarFiltros.focus();
    }
  });
  $('#contenido').addEventListener('submit', (e) => {
    if (e.target.id !== 'form-alerta') return;
    e.preventDefault();
    crearAlerta($('#crear-alerta'));
  });
  // «Probar de nuevo» en cualquier bloque de error vuelve a pedir lo que falló.
  const REINTENTOS = {
    inicio: () => cargarInicio(),
    barrios: () => recargar(),
    contexto: () => cambiarContexto(),
    avisos: async () => {
      try {
        await cargarAvisos();
      } catch (error) {
        estado.errorAvisos = { barrio: estado.seleccionado, mensaje: `No se pudieron cargar los avisos de ${estado.seleccionado}. ${error.message}` };
      }
      renderPanel();
    },
    parecidos: () => cargarParecidos(),
    radar: async () => { await cargarRadar(); renderPanel(); },
    capas: () => { renderChips(); return actualizarCapas(); },
    recorrido: (linea) => elegirColectivo(linea),
    alertas: () => abrirAlertas(),
    fuentes: () => abrirFuentes(),
    zona: () => actualizarZona(),
  };
  const ACCIONES_ZONA = {
    dibujar: () => empezarZona(), terminar: () => terminarZona(), cancelar: () => salirDelDibujo(), quitar: () => quitarZona(),
    deshacer: () => { estado.dibujandoZona?.pop(); renderHerramientasZona(); pintarZona(); pistaMapa(); },
    ver: () => { if (celular()) plegarPanel(false); encuadrarZona(); },
  };
  document.addEventListener('click', (e) => {
    const boton = e.target.closest('[data-zona]');
    if (boton) { ACCIONES_ZONA[boton.dataset.zona]?.(); return; }
    if (e.target.id === 'ver-todos-zona') { estado.verTodosZona = true; renderPanel(); }
  });
  document.addEventListener('keydown', (e) => {
    if (!estado.dibujandoZona || e.target.closest('input, select, textarea, dialog')) return;
    if (e.key === 'Escape') { e.preventDefault(); salirDelDibujo(); }
    else if (e.key === 'Enter' && estado.dibujandoZona.length >= 3) { e.preventDefault(); terminarZona(); }
  });
  document.addEventListener('click', (e) => {
    const boton = e.target.closest('[data-reintentar]');
    if (boton) REINTENTOS[boton.dataset.reintentar]?.(boton.dataset.dato);
  });
  document.querySelectorAll('[data-operacion]').forEach((boton) => boton.addEventListener('click', () => {
    if (estado.operacion === boton.dataset.operacion) return;
    estado.operacion = boton.dataset.operacion;
    estado.moneda = estado.operacion === 'venta' ? 'USD' : 'ARS';
    estado.presupuesto = PRESUPUESTO[`${estado.operacion}-${estado.moneda}`];
    cambiarContexto();
  }));
  document.querySelectorAll('[data-modo]').forEach((boton) => boton.addEventListener('click', () => {
    if (estado.modo === boton.dataset.modo) return;
    estado.modo = boton.dataset.modo;
    cambiarContexto();
  }));
  $('#moneda').addEventListener('change', (e) => {
    estado.moneda = e.target.value;
    estado.presupuesto = PRESUPUESTO[`alquiler-${estado.moneda}`];
    sincronizarControles();
    recargar();
  });
  $('#presupuesto').addEventListener('input', (e) => {
    const valor = enteroDe(e.target.value);
    if (valor) { estado.presupuesto = valor; recargar(); }
  });
  $('#presupuesto').addEventListener('blur', (e) => {
    if (!enteroDe(e.target.value)) {
      const vigente = dinero(estado.presupuesto, estado.moneda);
      avisar(e.target.value.trim() ? `El presupuesto tiene que ser mayor que 0. Volvimos a ${vigente}.`
        : `El presupuesto quedó vacío. Volvimos a ${vigente}.`);
    }
    e.target.value = numero.format(estado.presupuesto);
  });
  $('#superficie').addEventListener('input', (e) => {
    const valor = enteroDe(e.target.value);
    if (valor) { estado.superficie = valor; recargar(); }
  });
  $('#superficie').addEventListener('blur', (e) => {
    if (!enteroDe(e.target.value)) {
      avisar(e.target.value.trim() ? `La superficie tiene que ser de al menos 1 m². Volvimos a ${estado.superficie} m².`
        : `La superficie quedó vacía. Volvimos a ${estado.superficie} m².`);
    }
    e.target.value = estado.superficie;
  });
  $('#ambientes').addEventListener('change', (e) => {
    estado.ambientes = parseInt(e.target.value, 10);
    estado.ambientesOMas = e.target.value.endsWith('+');
    recargar();
  });
  $('#filtros').addEventListener('submit', (e) => e.preventDefault());

  const importa = $('#importa');
  const abrirImporta = $('#abrir-importa');
  abrirImporta.addEventListener('click', () => {
    importa.hidden = !importa.hidden;
    abrirImporta.setAttribute('aria-expanded', !importa.hidden);
  });
  document.addEventListener('click', (e) => {
    if (!importa.hidden && !e.target.closest('.importa')) {
      importa.hidden = true;
      abrirImporta.setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && estado.colectivo && importa.hidden && !document.querySelector('dialog[open]')) {
      quitarColectivo();
      return;
    }
    if (e.key === 'Escape' && !importa.hidden) {
      importa.hidden = true;
      abrirImporta.setAttribute('aria-expanded', 'false');
      abrirImporta.focus();
    }
  });
  $('#preferencias').addEventListener('change', (e) => {
    const clave = e.target.value;
    if (e.target.checked) estado.prefs.add(clave); else estado.prefs.delete(clave);
    if (e.target.checked) estado.apagadas.delete(clave);
    else if (NECESIDADES.some((n) => estado.necesidades.has(n.clave) && n.capas.includes(clave))) {
      estado.apagadas.add(clave);
    }
    if (estado.seleccionado) {
      if (e.target.checked) estado.capas.add(clave); else estado.capas.delete(clave);
      renderChips();
      actualizarCapas();
    }
    sincronizarControles();
    $(`#preferencias [value="${clave}"]`)?.focus(); // la lista se vuelve a dibujar: el foco sigue en la casilla
    guardar();
    renderPanel();
    cargarParecidos();
  });
  $('#nivel').addEventListener('change', (e) => { cambiarNivel(e.target.value); });
  // Pestañas de la ficha: se muestran y ocultan sin volver a dibujar, así no se pierde lo que se escribió.
  const elegirPestana = (clave, foco = false) => {
    estado.pestana = clave;
    if (celular()) plegarPanel(true);
    document.querySelectorAll('[data-pestana]').forEach((t) => {
      const activa = t.dataset.pestana === clave;
      t.setAttribute('aria-selected', activa);
      t.tabIndex = activa ? 0 : -1;
      if (activa && foco) t.focus();
    });
    document.querySelectorAll('.pestana-panel').forEach((panel) => { panel.hidden = panel.id !== `panel-${clave}`; });
    const contenido = $('#contenido');
    const cabeza = $('#contenido .ficha-cabeza');
    contenido.scrollTop += cabeza.getBoundingClientRect().bottom - contenido.getBoundingClientRect().top
      + parseFloat(getComputedStyle(cabeza).marginBottom);
    recordarVista();
  };
  $('#contenido').addEventListener('click', (e) => {
    const tab = e.target.closest('[data-pestana]');
    if (tab) elegirPestana(tab.dataset.pestana);
    if (e.target.closest('[data-ir-alerta]')) {
      elegirPestana('alerta');
      ($('#mail-alerta') || $('#crear-alerta'))?.focus();
    }
    if (e.target.closest('[data-ver-alertas]')) abrirAlertas();
    if (e.target.closest('[data-copiar-enlace]')) copiarEnlace();
    if (e.target.closest('[data-abrir-opinion]')) abrirOpinion();
  });
  // Con mail, la casilla de consentimiento aparece y el botón espera a que se marque.
  $('#contenido').addEventListener('input', (e) => {
    if (e.target.matches('#mail-alerta')) e.target.removeAttribute('aria-invalid');
    if (e.target.matches('#mail-alerta, #consentimiento-alerta')) actualizarAlerta();
  });
  $('#contenido').addEventListener('change', (e) => {
    if (e.target.matches('#consentimiento-alerta')) actualizarAlerta();
    if (e.target.matches('[data-alerta-barrio]')) cambiarBarrioAlerta(e.target);
  });
  $('#contenido').addEventListener('keydown', (e) => {
    const tab = e.target.closest('[data-pestana]');
    if (!tab || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    const claves = PESTANAS.map(([c]) => c);
    const i = claves.indexOf(tab.dataset.pestana);
    const j = e.key === 'Home' ? 0 : e.key === 'End' ? claves.length - 1
      : (i + (e.key === 'ArrowRight' ? 1 : -1) + claves.length) % claves.length;
    elegirPestana(claves[j], true);
  });
  $('#necesidades')?.addEventListener('change', (e) => {
    const clave = e.target.value;
    if (e.target.checked) estado.necesidades.add(clave); else estado.necesidades.delete(clave);
    // Al marcar una necesidad que tiene orden propio, la lista y el mapa pasan a ese orden.
    if (e.target.checked && clave === 'tranquilo') { estado.ordenBarrios = 'ruido'; estado.ruido = 'nocturno'; }
    if (e.target.checked && clave === 'lugar_fijo' && estado.lugarFijo) estado.ordenBarrios = 'lugar';
    aplicarNecesidades();
    if (e.target.checked) avisar(textoNecesidadMarcada(clave));
  });
  $('#restablecer-necesidades')?.addEventListener('click', () => {
    const antes = { necesidades: [...estado.necesidades], apagadas: [...estado.apagadas], prefs: [...estado.prefs] };
    estado.necesidades.clear();
    estado.apagadas.clear();
    estado.prefs = new Set(['subte', 'verdes']);
    renderNecesidades();
    aplicarNecesidades();
    avisar('Se restablecieron tus elecciones de «Lo que me importa».', () => {
      estado.necesidades = new Set(antes.necesidades);
      estado.apagadas = new Set(antes.apagadas);
      estado.prefs = new Set(antes.prefs);
      renderNecesidades();
      aplicarNecesidades();
    });
  });
  $('#contenido').addEventListener('click', (e) => {
    if (!e.target.closest('[data-abrir-importa]')) return;
    e.stopPropagation();
    abrirPanelImporta();
    ($('#necesidades:not([hidden]) input') || $('#preferencias input'))?.focus();
  });

  let consultaEstacionamientos = 0;
  $('#contenido').addEventListener('submit', async (e) => {
    if (e.target.id !== 'buscar-estacionamientos') return;
    e.preventDefault();
    const output = $('#resultado-estacionamientos');
    const fields = new FormData(e.target);
    const params = new URLSearchParams({ barrio: estado.seleccionado, radio: fields.get('radio') });
    const request = ++consultaEstacionamientos;
    output.textContent = 'Buscando estacionamientos…';
    try {
      const point = await puntoDeBusqueda(fields.get('origen'), output);
      if (!output.isConnected || request !== consultaEstacionamientos) return;
      if (point) { params.set('lat', point.lat); params.set('lon', point.lon); }
      output.textContent = 'Buscando estacionamientos…';
      const data = await api('/api/estacionamientos?' + params);
      if (!output.isConnected || request !== consultaEstacionamientos) return;
      if (!data.disponible) { output.textContent = 'El inventario de estacionamientos todavía no está cargado.'; return; }
      output.innerHTML = `<p>${data.estacionamientos.length} estacionamientos en el inventario para esta búsqueda.</p>`
        + notaPrecision(point, Number(fields.get('radio')))
        + (data.estacionamientos.length ? '<ul>' + data.estacionamientos.map((r) => `<li>
          <strong>${esc(r.detalle)}</strong> · ${esc(r.barrio)}
          ${r.distancia_m == null ? '' : `· ${r.distancia_m} m en línea recta`}
          <button type="button" class="boton-texto" data-estacionamiento-lat="${r.lat}" data-estacionamiento-lon="${r.lon}" data-estacionamiento-texto="${esc(r.detalle)}">Ver en mapa</button>
          <a href="https://www.google.com/maps/dir/?api=1&amp;destination=${r.lat},${r.lon}" target="_blank" rel="noopener">Cómo llegar</a>
          </li>`).join('') + '</ul>' : '<p>La cobertura histórica puede ser incompleta.</p>')
        + `<p class="fuente">Fuente: <a href="${esc(data.fuente)}" target="_blank" rel="noopener">Buenos Aires Data</a>, ${esc(data.periodo)}. Las distancias no representan recorridos a pie.</p>`;
    } catch (error) {
      if (output.isConnected && request === consultaEstacionamientos) output.textContent = 'No se pudo completar la búsqueda. ' + error.message;
    }
  });
  let consultaCocheras = 0;
  $('#contenido').addEventListener('submit', async (e) => {
    if (e.target.id !== 'buscar-cocheras') return;
    e.preventDefault();
    const output = $('#resultado-cocheras');
    const fields = new FormData(e.target);
    const params = new URLSearchParams({ barrio: estado.seleccionado, radio: fields.get('radio'),
      moneda: fields.get('moneda'), presupuesto: fields.get('presupuesto') });
    const operacion = estado.operacion;
    const consulta = ++consultaCocheras;
    output.textContent = 'Buscando cocheras…';
    try {
      const punto = await puntoDeBusqueda(fields.get('origen'), output);
      if (!output.isConnected || consulta !== consultaCocheras) return;
      const aviso = punto?.aviso;
      if (punto) { params.set('lat', punto.lat); params.set('lon', punto.lon); }
      output.textContent = 'Buscando cocheras…';
      const data = await api('/api/cocheras?' + params);
      if (!output.isConnected || consulta !== consultaCocheras) return;
      if (!data.disponible) { output.textContent = 'El catálogo de cocheras está pendiente de incorporación.'; return; }
      output.innerHTML = data.avisos.length ? '<ul>' + data.avisos.map((r) =>
        `<li><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.direccion || r.barrio)}</a>
        · ${dinero(r.precio, r.moneda)} por mes
        · ${r.expensas == null ? 'Expensas no informadas' : `Expensas ${dinero(r.expensas, r.moneda_expensas)}`}
        ${r.distancia_m == null ? '' : `· aproximadamente ${r.distancia_m} m en línea recta`}
        · Captura ${esc(fechaCorta(r.capturado))}
        ${aviso && operacion === 'alquiler' ? costoMensual(aviso, r) : ''}</li>`).join('') + '</ul>'
        : 'Sin coincidencias en el catálogo para estos filtros.';
      output.innerHTML += notaPrecision(punto, Number(fields.get('radio')));
      if (punto) output.innerHTML += '<p class="fuente">Distancias aproximadas en línea recta desde el punto elegido hasta las ubicaciones publicadas.</p>';
    } catch (error) {
      if (output.isConnected && consulta === consultaCocheras) output.textContent = 'No se pudo consultar el catálogo. ' + error.message;
    }
  });

  $('#contenido').addEventListener('click', async (e) => {
    const colectivo = e.target.closest('[data-colectivo]');
    if (colectivo) { elegirColectivo(colectivo.dataset.colectivo); return; }
    if (e.target.closest('[data-quitar-colectivo]')) { quitarColectivo(); return; }
    const estacionamiento = e.target.closest('[data-estacionamiento-lat]');
    if (estacionamiento) {
      if (!mapa) return;
      const coords = [Number(estacionamiento.dataset.estacionamientoLon), Number(estacionamiento.dataset.estacionamientoLat)];
      mapa.flyTo({ center: coords, zoom: 17 });
      popupAviso.setLngLat(coords).setHTML(esc(estacionamiento.dataset.estacionamientoTexto) + '<p>Inventario sin fecha de relevamiento informada. Confirmá funcionamiento y cupos.</p>').addTo(mapa);
      if (celular()) plegarPanel(false);
      return;
    }
    const inmueble = e.target.closest('[data-inmueble]');
    if (inmueble) {
      estado.delitos.inmueble = inmueble.dataset.inmueble;
      estado.capas.add('delitos');
      estado.pestana = 'entorno';
      estado.delitosDatos = null;
      renderChips(); renderPanel();
      await actualizarCapas();
      const pin = estado.delitosDatos?.inmueble;
      if (pin) { if (celular()) plegarPanel(false); encuadrarPin(pin); }
      return;
    }
    const ubicar = e.target.closest('[data-ubicar]');
    if (ubicar) {
      const aviso = avisosEnMapa().find((a) => a.id === ubicar.dataset.ubicar);
      if (aviso?.ubicacion) {
        if (celular()) plegarPanel(false);
        encuadrarPin(aviso);
        abrirPin(claveUbicacion(aviso));
      }
      return;
    }
    const tipoLugar = e.target.closest('[data-lugares-tipo]');
    if (tipoLugar) {
      if (tipoLugar.dataset.lugaresTipo !== estado.lugares.tipo) {
        estado.lugares.tipo = tipoLugar.dataset.lugaresTipo;
        if (estado.lugares.fase === 'inicial') renderFicha(); else cargarLugares();
      }
      return;
    }
    if (e.target.closest('#cargar-lugares')) { cargarLugares(); return; }
    if (e.target.closest('#lugares-todos')) { estado.lugares.todos = true; renderFicha(); return; }
    if (e.target.closest('#lugares-menos')) { estado.lugares.minResenas = MIN_RESENAS_BAJO; renderFicha(); return; }
    const numero = e.target.closest('[data-radar-barrio]');
    if (numero) { detalleRadar(numero.dataset.radarBarrio, numero.dataset.radarTipo); return; }
    if (e.target.closest('[data-radar-fuentes]')) { detalleFuentesRadar(); return; }
    if (e.target.closest('[data-radar-sin-barrio]')) { detalleSinBarrio(); return; }
    if (e.target.closest('#activar-alerta')) { elegirBarrioAlerta(); return; }
    if (e.target.closest('#cancelar-alerta')) { estado.eligiendoAlerta = false; estado.interes = ''; renderLista(); return; }
    if (e.target.closest('[data-quitar-interes]')) { estado.interes = ''; e.target.closest('.interes-tanda')?.remove(); return; }
    const fila = e.target.closest('[data-barrio]');
    if (fila) { seleccionar(fila.dataset.barrio); return; }
    if (e.target.closest('#volver')) { seleccionar(null); return; }
    if (e.target.closest('[data-fuentes]')) { abrirFuentes(); return; }
    if (e.target.closest('#ver-todos')) { estado.verTodos = true; renderFicha(); }
  });
  $('#contenido').addEventListener('toggle', (e) => {
    if (e.target.matches('.radar-lista')) estado.radarAbierto = e.target.open;
  }, true);
  $('#contenido').addEventListener('mouseover', (e) => {
    const fila = e.target.closest('.fila');
    marcarHover(fila ? fila.dataset.barrio : null, 'lista');
  });
  $('#contenido').addEventListener('mouseleave', () => marcarHover(null, 'lista'));

  const clicCapa = (e) => {
    if (e.target.closest('[data-mas-capas]')) {
      estado.capasAbiertas = !estado.capasAbiertas;
      renderChips();
      $(`#${e.currentTarget.id} [data-mas-capas]`)?.focus({ preventScroll: true });
      return;
    }
    const chip = e.target.closest('[data-capa]');
    if (!chip) return;
    estado.capasTocadas.add(chip.dataset.capa);
    alternarCapa(chip.dataset.capa);
    renderChips();
    renderPanel();
    actualizarCapas();
    // El cajón se vuelve a dibujar: el foco sigue en la misma capa para poder seguir con el teclado.
    $(`#${e.currentTarget.id} [data-capa="${chip.dataset.capa}"]`)?.focus({ preventScroll: true });
  };
  $('#capas').addEventListener('click', clicCapa);
  $('#capa-controles').addEventListener('change', (e) => {
    const control = e.target.dataset.control;
    if (control === 'nivel') cambiarNivel(e.target.value);
    if (['anio', 'tipo', 'franja', 'radio'].includes(control)) { estado.delitos[control] = e.target.value; actualizarCapas(); }
  });
  $('#capa-controles').addEventListener('click', (e) => {
    if (e.target.closest('[data-quitar-colectivo]')) { quitarColectivo(); return; }
    if (e.target.closest('[data-quitar-inmueble]')) { estado.delitos.inmueble = ''; actualizarCapas(); encuadrar(estado.seleccionado); }
    const boton = e.target.closest('[data-ruido]');
    if (boton && boton.dataset.ruido !== estado.ruido) {
      estado.ruido = boton.dataset.ruido;
      renderControles();
      actualizarCapas();
    }
  });
  $('#leyenda').addEventListener('click', (e) => {
    if (e.target.closest('[data-fuentes]')) {
      if (dialogoMapa.open) dialogoMapa.close();
      abrirFuentes();
    }
  });

  $('#abrir-precios').addEventListener('click', abrirPrecios);
  $('#dialogo-precios').addEventListener('click', (e) => {
    const boton = e.target.closest('[data-anotarme]');
    if (boton) anotarse(boton.dataset.anotarme);
  });
  $('#abrir-alertas').addEventListener('click', abrirAlertas);
  $('#dialogo-opinion')?.addEventListener('submit', (e) => { e.preventDefault(); enviarOpinion(e.target); });
  $('#dialogo-opinion')?.addEventListener('change', (e) => {
    if (e.target.name !== 'operacion') return;
    const fila = e.target.form.querySelector('[name="precio"]').parentElement;
    fila.querySelector('[name="moneda"]').remove();
    fila.querySelector('.campo-unidad')?.remove();
    fila.insertAdjacentHTML('afterbegin', selectorMonedaOpinion(e.target.value === 'alquiler', e.target.value === 'alquiler' ? 'ARS' : 'USD'));
    $('#opinion-resultado').innerHTML = '';
  });
  $('#dialogo-opinion')?.addEventListener('click', (e) => {
    const ver = e.target.closest('[data-ver-barrio-opinion]');
    if (!ver) return;
    $('#dialogo-opinion').close();
    seleccionar(ver.dataset.verBarrioOpinion);
  });
  $('#dialogo-alertas').addEventListener('click', (e) => {
    const quitar = e.target.closest('[data-quitar-busqueda]');
    if (quitar) quitarBusqueda(quitar);
    const abrir = e.target.closest('[data-abrir-busqueda]');
    if (abrir) abrirBusqueda(abrir.dataset.abrirBusqueda);
    const deshacer = e.target.closest('[data-deshacer-quitar]');
    if (deshacer) deshacerQuitar(deshacer.dataset.deshacerQuitar);
  });
  $('#dialogo-alertas').addEventListener('close', () => { [...quitando.keys()].forEach((id) => confirmarQuitar(id)); });
  window.addEventListener('pagehide', () => { [...quitando.keys()].forEach((id) => confirmarQuitar(id, true)); });
  document.querySelectorAll('[data-cerrar]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
  $('#panel-asa').addEventListener('click', () => plegarPanel(!$('#panel').classList.contains('expandido')));
}

function cambiarNivel(nivel) {
  estado.nivel = nivel;
  guardar();
  sincronizarControles();
  renderPanel();
  actualizarCapas();
  if (capasQueImportan().includes('escuelas')) cargarParecidos();
  if (estado.seleccionado && explorador().cercania.includes('escuelas')) {
    cargarAvisos().then(renderPanel).catch(() => {});
  }
}

export { conectarEventos };
