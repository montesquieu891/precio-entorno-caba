"""Estado de la base, comparación de barrios, avisos de un barrio, barrios parecidos y lugares para comer."""

from collections import Counter
from dataclasses import dataclass
from statistics import median

from fastapi import HTTPException, Query

from .. import cercania, comparables, descripcion, entorno, lugares as lugares_google, parecidos as barrios_parecidos
from .. import ubicacion
from ..importing import usable_pin
from ..matching import matches
from .contexto import CURRENCIES, OFFICIAL
from .geo import barrio_shape


@dataclass(frozen=True)
class Filtro:
    """Lo que la persona pide: presupuesto, superficie mínima, ambientes y moneda."""
    presupuesto: int
    superficie: int
    ambientes: int
    moneda: str
    ambientes_o_mas: bool

    def acepta(self, listing):
        return matches(listing, self.presupuesto, self.superficie, self.ambientes, self.moneda, self.ambientes_o_mas)


def filtro(presupuesto: int = Query(110_000, ge=1, le=10**10), superficie: int = Query(40, ge=1, le=100_000),
           ambientes: int = Query(2, ge=1, le=50), moneda: str = Query('USD', max_length=3), ambientes_o_mas: bool = False):
    """Parámetros del filtro en la URL; se usa como dependencia de las rutas."""
    return Filtro(presupuesto, superficie, ambientes, moneda, ambientes_o_mas)


def state(ctx, modo, operacion):
    store = ctx.bases.store(modo, operacion)
    vigencia = ctx.bases.freshness(store, modo)
    listings = vigencia['avisos']
    crime_file, periods = ctx.bases.read(store, 'crime_periods')
    per_currency = Counter(i.get('currency') or 'USD' for i in listings)
    return {
        'modo': modo, 'operacion': operacion, 'monedas': CURRENCIES[operacion],
        'interpretar_preferencias': ctx.interprete.enabled,
        # Dónde guarda la web las búsquedas: en la base del servidor (local) o en el navegador (la web publicada).
        'busquedas': 'navegador' if ctx.busquedas_en_navegador else 'servidor',
        # «Dónde comer» usa datos de Google: solo con datos reales y clave configurada.
        'lugares': modo == 'real' and ctx.lugares.enabled,
        'catalogo': listings[0].get('source') if listings and listings[0].get('source') else None,
        'avisos': len(listings),
        # Avisos vigentes que no se volvieron a ver en los días previos a la última captura: no se muestran.
        'vigencia': None if modo == 'demo' else {k: vigencia[k] for k in ('dias', 'referencia', 'desde', 'ocultos')},
        'avisos_por_moneda': {c: per_currency[c] for c in CURRENCIES[operacion]},
        'capas': ctx.capas.data() is not None,
        'delitos': None if modo == 'demo' or not crime_file else {
            'archivo': crime_file['filename'], 'periodos': periods},
    }


def neighborhood_row(name, own, pedido, summary):
    found = [i['price'] for i in own if pedido.acepta(i)]
    return {'barrio': name, 'comuna': (summary.get(name) or {}).get('comuna'),
            'avisos': len(own), 'coincidencias': len(found),
            'mediana': int(median(found)) if found else None, 'entorno': summary.get(name)}


def neighborhoods(ctx, modo, operacion, pedido):
    ctx.check_currency(operacion, pedido.moneda)
    listings = ctx.bases.freshness(ctx.bases.store(modo, operacion), modo)['avisos']
    summary = (ctx.capas.data() or {}).get('resumen', {})
    by_barrio = {}  # una sola pasada por los avisos, no una por cada uno de los 48 barrios
    for i in listings:
        if (i.get('currency') or 'USD') == pedido.moneda:
            by_barrio.setdefault(i['neighborhood'], []).append(i)
    index = ctx.valuaciones.index(modo, operacion, pedido.moneda)
    rows = [neighborhood_row(name, by_barrio.get(name, []), pedido, summary) for name in OFFICIAL]
    for row in rows:
        row['indice'] = (index or {}).get('barrios', {}).get(row['barrio'])
    rows.sort(key=lambda r: (-r['coincidencias'], r['barrio']))
    return {'moneda': pedido.moneda, 'barrios': rows, 'indice_unidad': (index or {}).get('unidad')}


def listing_out(i, modo, location, comparacion, valuacion=None):
    """Un aviso para la web. `location`: calidad del punto publicado (`ubicacion.qualities`)."""
    return {
        'id': i['id'], 'precio': i['price'], 'moneda': i.get('currency') or 'USD',
        'superficie': i['covered_area'], 'superficie_total': i.get('total_area_m2'), 'ambientes': i['rooms'],
        'expensas': i.get('expenses'), 'capturado': i.get('captured_at'),
        'visto': i.get('last_seen') if modo == 'real' else None,
        'cocheras': i.get('garages'),
        'pin_utilizable': modo == 'real' and usable_pin(i),
        # Punto para el mapa: solo si es coherente con el barrio (ver precio_entorno/ubicacion.py).
        'ubicacion': location,
        'lat': i['latitude'] if location else None, 'lon': i['longitude'] if location else None,
        'enlace': i.get('url') if modo == 'real' else None,
        # Rasgos leídos del texto del aviso: 1 lo menciona, 0 el texto no lo menciona, None sin texto.
        'rasgos': {name: i.get(column) for name, column in descripcion.SPANISH_NAMES.items()},
        'antiguedad': i.get('age_years'), 'piso': i.get('floor'),
        'comparacion': comparacion[i['id']],
        # Referencia del modelo (`precio_entorno.valuaciones`), con su rango cuando el tipo de unidad lo cubre bien.
        'valuacion': valuacion}


def add_proximity(ctx, avisos, capas, nivel):
    """Distancias desde el punto publicado; un aviso sin ubicación usable queda sin distancia."""
    index = ctx.capas.proximity()
    located = [a for a in avisos if a['ubicacion']]
    values = index.calcular([a['lon'] for a in located], [a['lat'] for a in located], capas, nivel) if index else []
    for aviso in avisos:
        aviso['cercania'] = None
    for aviso, value in zip(located, values):
        aviso['cercania'] = value
    return {'disponible': index is not None, 'capas': capas, 'nivel': nivel,
            'metodo': 'Línea recta desde el punto que publica la fuente, sin precisión declarada; '
                      'redondeada a decenas de metros. No es un recorrido por calles.'}


def listings_for(ctx, barrio, modo, operacion, pedido, capas, nivel):
    ctx.check_barrio(barrio)
    ctx.check_currency(operacion, pedido.moneda)
    unknown = [name for name in capas if name not in cercania.CAPAS]
    if unknown:
        raise HTTPException(422, f"Sin distancias para la capa {unknown[0]}. Opciones: {', '.join(cercania.CAPAS)}.")
    store = ctx.bases.store(modo, operacion)
    own = [i for i in ctx.bases.freshness(store, modo)['avisos'] if i['neighborhood'] == barrio]
    found = sorted((i for i in own if pedido.acepta(i)), key=lambda i: (i['price'], -i['covered_area']))
    # Referencia: todos los avisos vigentes del barrio en la moneda, no solo los que encajan con el filtro.
    comparacion = ctx.bases.comparisons(store, modo, found, own)
    shape = barrio_shape(ctx.capas.data(), barrio)
    locations = ubicacion.qualities([(i.get('longitude'), i.get('latitude')) for i in found], shape)
    avisos = [listing_out(i, modo, location, comparacion, ctx.valuaciones.for_listing(i['id'], modo, operacion))
              for i, location in zip(found, locations)]
    if not capas:
        return {'avisos': avisos}
    return {'avisos': avisos, 'cercania': add_proximity(ctx, avisos, capas, nivel)}


METODO_COMPARACION = (
    'Precio publicado por m² cubierto frente a avisos vigentes del mismo barrio y moneda, con '
    f'±{comparables.TOLERANCIA_AMBIENTES} ambiente y ±{round(comparables.TOLERANCIA_SUPERFICIE * 100)} % de superficie '
    f'cubierta. Con menos de {comparables.MINIMO} parecidos no se compara. Precios de publicación, no tasaciones.')


def compare_listings(ctx, modo, operacion, avisos):
    """Cada aviso de afuera (por ejemplo, uno nuevo del Actor de alertas) frente a los parecidos vigentes de la base.

    Es la misma comparación que la ficha (`comparables`), así el correo y la web dicen lo mismo. Un aviso de un barrio
    o una moneda que la base no tiene vuelve sin posición, con su motivo.
    """
    listings = ctx.bases.freshness(ctx.bases.store(modo, operacion), modo)
    out = {}
    validos = []
    for aviso in avisos:
        if aviso.barrio not in OFFICIAL or aviso.moneda not in CURRENCIES[operacion]:
            out[aviso.id] = {'n': 0, 'posicion': None, 'motivo': 'Barrio o moneda fuera de la base.'}
            continue
        validos.append({'id': aviso.id, 'neighborhood': aviso.barrio, 'currency': aviso.moneda, 'price': aviso.precio,
                        'covered_area': aviso.superficie, 'rooms': aviso.ambientes, 'age_years': aviso.antiguedad})
    out.update(comparables.comparar_todos(validos, listings['avisos']))
    return {'referencia': listings['referencia'], 'metodo': METODO_COMPARACION, 'comparaciones': out}


def similar(ctx, barrio, modo, operacion, pedido, prefs, nivel):
    """Barrios con un entorno parecido, sin puntaje. Los precios se informan aparte, no se comparan."""
    ctx.check_barrio(barrio)
    rows = neighborhoods(ctx, modo, operacion, pedido)['barrios']
    return {'barrio': barrio,
            'parecidos': barrios_parecidos.parecidos(barrio, rows, [p for p in prefs if p in barrios_parecidos.CAPAS],
                                                     nivel)}


def places(ctx, barrio, tipo, modo):
    """Lugares más valorados en Google, consultados en vivo. La respuesta no se guarda ni se cachea."""
    ctx.check_barrio(barrio)
    if modo == 'demo':
        return {'disponible': False, 'motivo': 'demo', 'mensaje': 'En la demo no se consultan lugares reales.'}
    if not ctx.lugares.enabled:
        return {'disponible': False, 'motivo': 'config', 'mensaje': 'La consulta a Google no está configurada.'}
    data = ctx.capas.data()
    shape = barrio_shape(data, barrio)
    if shape is None:
        return {'disponible': False, 'motivo': 'capas', 'mensaje': 'Las capas no se generaron.'}
    try:
        result = ctx.lugares.buscar(barrio, shape, entorno.bbox_of(data['barrios'], barrio, margin_m=100), tipo)
    except lugares_google.ErrorLugares as error:
        return {'disponible': False, 'motivo': error.motivo, 'mensaje': str(error)}
    return {'disponible': True, 'tipo': tipo, 'fuente': 'Google Maps', **result}
