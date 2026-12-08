"""Contornos de los barrios, hospitales, capas del mapa, radar de prensa y fuentes."""

import json

from fastapi import HTTPException, Response

from .. import colectivos, entorno, radar
from .geo import collection, point_features

LAYER_KEYS = ('subte', 'verdes', 'escuelas', 'salud', 'ruido', 'riesgo', 'estacionamiento', 'clubes', 'gimnasios',
              'colectivos', 'ciclovias', 'ecobici', 'bibliotecas', 'rampas', 'recreacion', 'universidades', 'trenes')
# Capas de puntos que cubren toda la ciudad, no solo el recuadro del barrio elegido.
CITYWIDE = {'estacionamiento': 'garaje', 'clubes': 'club', 'gimnasios': 'gimnasio'}
# Capas de puntos recortadas al barrio, con el tipo que lleva cada punto.
POINT_KINDS = {'ecobici': 'ecobici', 'bibliotecas': 'biblioteca', 'rampas': 'rampa', 'universidades': 'universidad',
               'trenes': 'tren'}


def neighborhood_shapes(ctx):
    return ctx.capas.required()['barrios']


def hospital_row(h):
    tooltip = h.get('tooltip') or ''
    return {'nombre': h['name'], 'barrio': h.get('barrio'), 'lon': h['lon'], 'lat': h['lat'],
            'especialidad': tooltip.split(' · ', 1)[1] if ' · ' in tooltip else None}


def hospitals(ctx):
    """Hospitales de toda la ciudad para elegir un lugar fijo. Se manda la lista completa: la elección de la
    persona (que puede revelar un tratamiento) queda en su navegador y no viaja en ningún pedido."""
    data = ctx.capas.required()
    rows = [hospital_row(h) for h in data['puntos'].get('hospitales', [])
            if h.get('lon') is not None and h.get('lat') is not None]
    return {'hospitales': sorted(rows, key=lambda r: r['nombre'])}


def available(features, present):
    return {**collection(features), 'disponible': present}


def noise_layer(data, barrio, ruido):
    """Solo las celdas asignadas al barrio, como punto en su centro: el mapa dibuja un brillo por celda."""
    return {**collection([
        {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
         'properties': {'tipico': typical, 'maximo': top}}
        for lon, lat, typical, top, cell_barrio in data['ruido'][ruido] if cell_barrio == barrio]),
        'celda_m': data['ruido']['celda_m'], 'umbral_dba': data['ruido']['umbral_dba'][ruido]}


def build_layer(data, name, barrio, bbox, nivel, ruido):
    """GeoJSON de una capa para el barrio."""
    points = data['puntos']
    if name in CITYWIDE:
        # Toda la ciudad: el mapa los muestra fuera del barrio al desplazarse.
        return available(point_features(points.get(name, []), CITYWIDE[name], None), name in points)
    if name in POINT_KINDS:
        return available(point_features(points.get(name, []), POINT_KINDS[name], bbox), name in points)
    if name == 'recreacion':
        # Cada punto lleva su tipo (cine, teatro, museo, cultural) para el color y la leyenda.
        return available(point_features(points.get(name, []), None, bbox), name in points)
    if name == 'subte':
        return collection(point_features(points['subte'], 'subte', bbox))
    if name == 'escuelas':
        return collection(point_features([s for s in points['escuelas'] if nivel in s['levels']], 'escuela', bbox))
    if name == 'salud':
        return collection(point_features(points['cesac'], 'cesac', bbox)
                          + point_features(points['hospitales'], 'hospital', bbox))
    if name == 'colectivos':
        lines = data.get('colectivos')
        return available(colectivos.barrio_features(lines or {}, barrio, bbox), lines is not None)
    if name == 'ciclovias':
        lanes = data.get('ciclovias')
        return {**(entorno.features_in(lanes, bbox) if lanes else collection([])), 'disponible': lanes is not None}
    if name == 'verdes':
        return entorno.features_in(data['verdes'], bbox)
    if name == 'riesgo':
        return entorno.features_in(data['riesgo_hidrico'], bbox)
    return noise_layer(data, barrio, ruido)


def cached_layer(ctx, data, name, barrio, bbox, nivel, ruido):
    """Una capa ya convertida a JSON. La variante dice de qué depende: las de toda la ciudad no dependen del barrio,
    y solo escuelas y ruido tienen opciones."""
    variant = (name, None if name in CITYWIDE else barrio, nivel if name == 'escuelas' else None,
               ruido if name == 'ruido' else None)
    return ctx.capas.rendered(variant, lambda: json.dumps(build_layer(data, name, barrio, bbox, nivel, ruido),
                                                          ensure_ascii=False, separators=(',', ':')))


def map_layers(ctx, barrio, capas, nivel, ruido):
    ctx.check_barrio(barrio)
    data = ctx.capas.required()
    bbox = entorno.bbox_of(data['barrios'], barrio)
    unknown = [name for name in capas if name not in LAYER_KEYS]
    if unknown:
        raise HTTPException(422, f'Capa desconocida: {unknown[0]}.')
    out = {name: cached_layer(ctx, data, name, barrio, bbox, nivel, ruido) for name in capas}
    body = '{' + ','.join(f'{json.dumps(name)}:{texto}' for name, texto in out.items()) + '}'
    return Response(content=body, media_type='application/json')


def news_radar(ctx, periodo):
    """Capa editorial: cobertura de prensa por barrio. No depende del modo ni de la operación."""
    return radar.boletin(ctx.radar_dir, periodo)


def sources(ctx):
    data = ctx.capas.data()
    return data['fuentes'] if data else {'generado': None, 'fuentes': []}
