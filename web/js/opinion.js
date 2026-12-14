import { api } from './api.js';
import { estado } from './estado.js';
import { POSICIONES } from './ficha.js';
import { $, dinero, enteroDe, enumerar, esc, plural } from './formato.js';

// Segunda opinión: un aviso visto en otro portal frente a los avisos vigentes parecidos del mismo barrio. Es la misma
// comparación que la ficha y el correo (POST /api/comparar). No se lee el enlace del portal ni se guarda nada.
function formularioOpinion() {
  const barrios = [...new Set(estado.barrios.map((b) => b.barrio))].sort((a, b) => a.localeCompare(b, 'es'));
  const elegido = estado.seleccionado || '';
  const alquiler = estado.operacion === 'alquiler';
  return `<form id="form-opinion" class="opinion-form" novalidate>
      <p class="nota">Cargá los datos del aviso. Lo comparamos con los avisos vigentes parecidos del mismo barrio. No guardamos nada.</p>
      <div class="segmentado" role="radiogroup" aria-label="Operación">${[['venta', 'Venta'], ['alquiler', 'Alquiler']].map(([v, t]) =>
        `<label><input type="radio" name="operacion" value="${v}"${estado.operacion === v ? ' checked' : ''}> ${t}</label>`).join('')}</div>
      <label>Barrio <select name="barrio" required><option value="">Elegí el barrio…</option>${barrios.map((b) =>
        `<option${b === elegido ? ' selected' : ''}>${esc(b)}</option>`).join('')}</select></label>
      <label>Precio publicado <span class="opinion-fila">${selectorMonedaOpinion(alquiler, estado.moneda)}
        <input name="precio" type="text" inputmode="numeric" autocomplete="off" required></span></label>
      <label>Superficie cubierta <span class="opinion-fila"><input name="superficie" type="text" inputmode="numeric" autocomplete="off" required> m²</span></label>
      <label>Ambientes <select name="ambientes">${[1, 2, 3, 4, 5, 6].map((n) =>
        `<option${n === Math.min(estado.ambientes, 6) ? ' selected' : ''}>${n}</option>`).join('')}</select></label>
      <label>Antigüedad <span class="opinion-fila"><input name="antiguedad" type="text" inputmode="numeric" autocomplete="off"> años (opcional)</span></label>
      <button class="boton-primario" type="submit">Comparar</button>
    </form>
    <div id="opinion-resultado" role="status" aria-live="polite"></div>`;
}

function selectorMonedaOpinion(alquiler, moneda) {
  return alquiler
    ? `<select name="moneda" aria-label="Moneda">${['ARS', 'USD'].map((m) => `<option${m === moneda ? ' selected' : ''}>${m}</option>`).join('')}</select>`
    : '<input type="hidden" name="moneda" value="USD"><span class="campo-unidad">USD</span>';
}

// Lee el formulario; devuelve { aviso, operacion } o { error } con qué revisar.
function leerOpinion(campos) {
  const operacion = campos.operacion === 'alquiler' ? 'alquiler' : 'venta';
  const precio = enteroDe(campos.precio || '');
  const superficie = enteroDe(campos.superficie || '');
  if (!campos.barrio) return { error: 'Elegí el barrio del aviso.' };
  if (!precio) return { error: 'Escribí el precio publicado, solo con números.' };
  if (!superficie || superficie > 100000) return { error: 'Escribí la superficie cubierta en m², solo con números.' };
  const antiguedad = String(campos.antiguedad || '').trim() === '' ? null : Number.parseInt(campos.antiguedad, 10);
  if (antiguedad !== null && !(antiguedad >= 0 && antiguedad <= 300)) return { error: 'La antigüedad va en años, entre 0 y 300, o vacía.' };
  const moneda = operacion === 'venta' ? 'USD' : (campos.moneda === 'USD' ? 'USD' : 'ARS');
  return { operacion, aviso: { id: 'consulta', barrio: campos.barrio, moneda, precio, superficie,
    ambientes: Number(campos.ambientes) || 1, antiguedad } };
}

function renderOpinion(c, aviso, operacion) {
  const pie = `<p class="fuente">Compara precios de publicación de avisos vigentes de ${operacion === 'venta' ? 'venta' : 'alquiler'}: no es una tasación ni un precio de cierre.${
    estado.modo === 'demo' ? ' Datos de ejemplo: los avisos son ficticios.' : ''}</p>
    ${operacion === estado.operacion // con otra operación, el barrio se abriría con la búsqueda que no es
      ? `<button class="boton-texto" type="button" data-ver-barrio-opinion="${esc(aviso.barrio)}">Ver los avisos de ${esc(aviso.barrio)}</button>` : ''}`;
  if (!c?.posicion) {
    return `<p class="opinion-veredicto">Sin veredicto</p><p>${esc(c?.motivo || 'No se pudo comparar este aviso.')}</p>${pie}`;
  }
  const m = aviso.moneda;
  const signo = c.diferencia_pct > 0 ? '+' : c.diferencia_pct < 0 ? '−' : '';
  return `<p class="opinion-veredicto comparacion-${c.posicion}">${POSICIONES[c.posicion]}</p>
    <p>${dinero(c.precio_m2, m)}/m² frente a una mediana de ${dinero(c.mediana_m2, m)}/m² en ${c.n} ${plural(c.n, 'aviso parecido', 'avisos parecidos')}
      de ${esc(aviso.barrio)} (${signo}${Math.abs(c.diferencia_pct)} %). La mitad central publica entre ${dinero(c.p25_m2, m)} y ${dinero(c.p75_m2, m)} por m².</p>
    <p class="fuente">Parecidos: ${esc(enumerar(c.criterios))}.${c.sin_antiguedad ? ' Sin contar la antigüedad: no alcanzaban los parecidos que la declaran.' : ''}</p>
    ${pie}`;
}

function abrirOpinion() {
  const dialogo = $('#dialogo-opinion');
  if (!dialogo) return;
  $('#opinion-contenido').innerHTML = formularioOpinion();
  if (!dialogo.open) dialogo.showModal();
  ($('#form-opinion [name="barrio"]').value ? $('#form-opinion [name="precio"]') : $('#form-opinion [name="barrio"]')).focus();
}

async function enviarOpinion(form) {
  const salida = $('#opinion-resultado');
  const { error, aviso, operacion } = leerOpinion(Object.fromEntries(new FormData(form)));
  if (error) { salida.innerHTML = `<p class="estado error">${esc(error)}</p>`; return; }
  const boton = form.querySelector('[type="submit"]');
  boton.disabled = true;
  salida.innerHTML = '<p class="nota cargando">Comparando con los avisos parecidos…</p>';
  try {
    const r = await api(`/api/comparar?${new URLSearchParams({ modo: estado.modo, operacion })}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ avisos: [aviso] }),
    });
    salida.innerHTML = renderOpinion(r.comparaciones.consulta, aviso, operacion);
    salida.scrollIntoView({ block: 'nearest' });
  } catch (e) {
    salida.innerHTML = `<p class="estado error">No se pudo comparar. ${esc(e.message)}</p>`;
  } finally {
    boton.disabled = false;
  }
}

export { abrirOpinion, enviarOpinion, selectorMonedaOpinion };
