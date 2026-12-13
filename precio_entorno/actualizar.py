"""Actualización periódica: captura avisos nuevos, los importa y registra las alertas.

Pensado para correr cada dos o tres días desde el Programador de tareas. Cada corrida:
1. lee los IDs que ya están en la base real;
2. captura los avisos más recientes de cada inmobiliaria autorizada (en Migliorisi
   solo pide el detalle de los avisos que no conoce);
3. importa el lote en la base real, que genera una alerta por cada ID nuevo que
   coincide con una búsqueda guardada y guarda los cambios de precio de los conocidos;
   en los sitios que se recorrieron de punta a punta (--barrido-completo lo asegura),
   marca como no vistos o dados de baja los avisos que faltaron (docs/etl.md, sección 4 bis);
4. si MAKE_WEBHOOK_URL está configurada, envía a Make el resumen de la corrida, haya
   alertas o no, con las alertas agrupadas por búsqueda; si la corrida falla, envía el error;
5. agrega una línea a data/local/actualizaciones.jsonl con el resultado.

Termina con código 1 si la corrida falló, para que el Programador de tareas lo muestre.
"""

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from precio_entorno import make_webhook
from precio_entorno.alertas import dedupe
from precio_entorno.importing import import_listings
from precio_entorno.inmobiliarias import CATALOGS, DEFAULT_SITES, SITES, PoliteClient, run_capture
from precio_entorno.store import Store, freshness

ROOT = Path(__file__).resolve().parents[1]
BASES = {'venta': ROOT / 'data/local/real.sqlite3', 'alquiler': ROOT / 'data/local/real-alquiler.sqlite3'}
# Tope de un barrido completo por inmobiliaria: alto para recorrer todo el sitio, pero finito.
BARRIDO_MAX = 20_000


def _capture_and_import(store, out, sites, max_listings, client, echo, operation):
    # Los dados de baja también cuentan como conocidos: si reaparecen, el barrido los reactiva.
    known = {item['id'] for item in store.listings(include_inactive=True)}
    alerts_before = {(a['search_id'], a['id']) for a in store.alerts()}
    _, log = run_capture(sites, max_listings, out, client=client, known=frozenset(known), echo=echo,
                         operation=operation)
    report = import_listings(store, (out / 'avisos.json').read_bytes(), 'avisos.json', CATALOGS[operation], operation)
    vigencia = apply_sweeps(store, out / 'vistos.json', log['captura'], echo)
    new_alerts = [a for a in store.alerts() if (a['search_id'], a['id']) not in alerts_before]
    rows, repeated = dedupe([alert_fields(a, operation) for a in new_alerts], alerts_before,
                            _inmuebles(store, echo) if new_alerts else {})
    vigentes = freshness(store.listings())
    sites_status = {s: v['estado'] for s, v in log['sitios'].items()}
    return {
        'fecha': log['captura'],
        # Un sitio detenido o con error no frena la corrida, pero la marca como parcial.
        'estado': 'ok' if all(v == 'completo' for v in sites_status.values()) else 'parcial',
        'sitios': sites_status,
        'leidos': report.read, 'nuevos': report.added, 'repetidos': report.duplicates,
        'descartados': report.discarded, 'alertas_nuevas': report.alerts,
        'cambios_de_precio': report.price_changes, 'reactivados': report.reactivated,
        'no_vistos': sum(v['no_vistos'] for v in vigencia.values()),
        'bajas': sum(v['bajas'] for v in vigencia.values()), 'vigencia': vigencia,
        # Cuántos avisos vigentes no se ven hace más de DIAS_SIN_VER días: la web no los muestra.
        'frescura': {'vigentes': len(vigentes['avisos']) + vigentes['ocultos'], 'sin_ver': vigentes['ocultos'],
                     'dias': vigentes['dias'],
                     'porcentaje_sin_ver': round(100 * vigentes['ocultos'] / max(1, len(vigentes['avisos'])
                                                                                   + vigentes['ocultos']), 1)},
        'alertas': rows,
        # Alertas de un inmueble que la búsqueda ya había recibido, o repetido en otro portal en esta corrida.
        'alertas_repetidas_por_inmueble': repeated,
    }


def alert_fields(a, operation):
    """Lo que viaja de una alerta. `precio_usd` se conserva por compatibilidad con el escenario de Make; la
    moneda real va en `moneda`."""
    return {'operacion': operation, 'busqueda': a['search_id'], 'aviso': a['id'], 'barrio': a['neighborhood'],
            'precio': a['price'], 'moneda': a['currency'], 'precio_usd': a['price'],
            'expensas_ars': a.get('expenses'), 'superficie_m2': a['covered_area'], 'ambientes': a['rooms'],
            'url': a['url']}


def _inmuebles(store, echo):
    """{aviso: inmueble} con el emparejador de duplicados (`entrenamiento.entidades`), o {} si no está.

    El emparejador vive solo en esta máquina (`data/processed/entidades/emparejador.joblib`, fuera de Git). Sin él
    las alertas salen como antes, una por aviso.
    """
    try:
        import joblib
        import pandas as pd
        from entrenamiento import entidades
        bundle = joblib.load(entidades.MATCHER)
    except (ImportError, FileNotFoundError):
        return {}
    frame = pd.DataFrame(store.listings(include_inactive=True)).reindex(columns=entidades.COLUMNS)
    frame['agency'] = frame['id'].str.split(':').str[0]
    numeric = [c for c in entidades.COLUMNS if c not in ('id', 'agency', 'neighborhood')]
    frame[numeric] = frame[numeric].apply(pd.to_numeric, errors='coerce')
    try:
        return dict(zip(frame['id'], entidades.group_ids(frame, bundle)))
    except Exception as error:  # noqa: BLE001 - deduplicar es una mejora: si falla, las alertas salen igual
        echo(f'Sin deduplicar alertas por inmueble: {type(error).__name__}: {error}')
        return {}


def apply_sweeps(store, seen_path, captured_at, echo=print):
    """Aplica a la base los barridos completos de la corrida. Los sitios recorridos solo en parte no cambian
    ninguna vigencia: que falte un aviso entre los más recientes no significa que se haya dado de baja."""
    seen = json.loads(seen_path.read_text(encoding='utf-8')) if seen_path.exists() else {}
    result = {}
    for site, sweep in seen.items():
        if not sweep['barrido_completo']:
            continue
        result[site] = store.apply_sweep(site, sweep['ids'], captured_at)
        r = result[site]
        echo(f"{site}: vigencia {'aplicada' if r['aplicado'] else 'no aplicada: ' + r['motivo']}"
             f" · {r['no_vistos']} no vistos · {r['bajas']} bajas · {r['reactivados']} reactivados")
    return result


def sweep_due(history, operation, days, now=None):
    """Si toca un barrido completo: en los últimos `days` días no se pidió uno de `operation` (sin error)."""
    now = now or datetime.now(timezone.utc)
    if history is None or not history.exists():
        return True
    for line in history.read_text(encoding='utf-8').splitlines():
        try:
            entry = json.loads(line)
            when = datetime.fromisoformat(entry['fecha'])
        except (ValueError, KeyError, TypeError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if (entry.get('operacion') == operation and entry.get('barrido_pedido') and entry.get('estado') != 'error'
                and now - when < timedelta(days=days)):
            return False
    return True


def update(store, out, sites, max_listings, client=None, history=None, echo=print, webhook=None, post=None,
           operation='venta', infer=False, full_sweep=False):
    """Corre una actualización. Nunca lanza por un fallo de captura o importación: lo devuelve con estado
    `error`, lo registra en el historial y lo envía a Make, para que el fallo quede a la vista."""
    started = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    folder = str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out)
    try:
        entry = {'operacion': operation, 'carpeta': folder, 'barrido_pedido': full_sweep,
                 **_capture_and_import(store, out, sites, max_listings, client, echo, operation)}
        if infer:
            entry['inferencia'] = _infer(store, out, operation, echo)
    except Exception as error:  # noqa: BLE001 - el fallo se informa, no se oculta
        entry = {'fecha': started, 'operacion': operation, 'carpeta': folder, 'estado': 'error',
                 'error': f'{type(error).__name__}: {error}'[:300], 'alertas': []}
        echo(f"Error en la corrida: {entry['error']}")
    if webhook:
        entry['make'] = _send_to_make(entry, store, webhook, post, operation, echo)
    if history is not None:
        _append_history(history, entry)
    return entry


def _infer(store, out, operation, echo):
    """Estima la referencia de publicación de los avisos vigentes con el modelo de la operación, deja
    `predicciones.csv` en `out` y renueva las valuaciones que lee la web. Venta usa el modelo publicado en el Actor;
    alquiler, el de `data/processed/inferencia-alquiler` (no va al Actor), con la última cotización oficial guardada.
    Un fallo no invalida la importación ni sus alertas ya persistidas: se devuelve como estado `error`."""
    try:
        from actores.analytics.src.inferencia import load, predict
        from precio_entorno import valuaciones
        rent = operation == 'alquiler'
        if rent and not (valuaciones.RENT_MODEL / 'modelo.joblib').exists():
            raise ValueError('Todavía no hay modelo de alquiler: entrenalo con `python -m entrenamiento.entrenar`.')
        exchange = valuaciones.latest_exchange() if rent else None
        frame = valuaciones.frame_from(store, exchange['ars_por_usd'] if rent else None)
        bundle = load(valuaciones.RENT_MODEL if rent else None)
        predictions = predict(bundle, frame)
        predictions.to_csv(path_or_buf=out / 'predicciones.csv', index=False)
        # Lo mismo que lee la web: referencia de cada aviso vigente e índice por barrio (precio_entorno.valuaciones).
        valuaciones.write(valuaciones.build(store, bundle, exchange), valuaciones.OUT_DIR / f'{operation}.json')
        return {'estado': 'ok', 'avisos': len(predictions), 'version': predictions['modelo_version'].iloc[0]}
    except (OSError, ValueError, KeyError) as error:
        echo(f'Error en inferencia: {error}')
        return {'estado': 'error', 'error': str(error)[:300]}


def _send_to_make(entry, store, webhook, post, operation, echo):
    """Envía el resumen de la corrida a Make, con las búsquedas si hubo alertas. Devuelve el resultado del envío."""
    kwargs = {'post': post} if post else {}
    searches = store.searches() if entry['alertas'] else []
    sent = make_webhook.send(webhook, make_webhook.payload(entry, CATALOGS[operation], searches), **kwargs)
    echo(f"Make: {'enviado' if sent['enviado'] else 'error ' + str(sent.get('error'))}")
    return sent


def _append_history(history, entry):
    """Agrega la corrida al historial: una línea JSON por corrida."""
    history.parent.mkdir(parents=True, exist_ok=True)
    with history.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + '\n')


PRUEBAS = ('alertas', 'sin-novedades', 'error')


def test_run(kind, operation):
    """Corrida ficticia para probar cada ruta del escenario de Make. Nada de esto sale de una captura."""
    rent = operation == 'alquiler'
    currency, price = ('ARS', 750000) if rent else ('USD', 100000)
    entry = {'fecha': datetime.now(timezone.utc).replace(microsecond=0).isoformat(), 'operacion': operation,
             'estado': 'ok', 'sitios': {'ficticia': 'completo'},
             'leidos': 0, 'nuevos': 0, 'repetidos': 0, 'descartados': 0, 'alertas': []}
    searches = []
    if kind == 'error':
        entry.update(estado='error', error='Prueba: fallo ficticio', sitios={})
        for k in make_webhook.COUNTS:
            entry.pop(k)
    elif kind == 'alertas':
        searches = [{'id': 0, 'neighborhood': 'Caballito', 'budget': price * 1.1, 'min_area': 40, 'rooms': 2,
                     'currency': currency}]
        entry['alertas'] = [{'operacion': operation, 'busqueda': 0, 'aviso': f'prueba:ficticio-{n}',
                             'barrio': 'Caballito', 'precio': price - 5000 * n, 'moneda': currency,
                             'precio_usd': price - 5000 * n, 'expensas_ars': 90000 if rent else None,
                             'superficie_m2': 45, 'ambientes': 2,
                             'url': f'https://example.invalid/aviso-ficticio-{n}'} for n in (1, 2)]
        entry.update(leidos=2, nuevos=2)
    return entry, searches


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--max-avisos', type=int, default=200, help='Avisos más recientes por inmobiliaria')
    parser.add_argument('--barrido-completo', action='store_true',
                        help=f'Recorre todos los avisos de cada inmobiliaria (hasta {BARRIDO_MAX}) para detectar '
                             'bajas. Es más lento; conviene una vez por semana')
    parser.add_argument('--barrido-cada-dias', type=int, metavar='N',
                        help='Hace un barrido completo si no hubo uno de esta operación en los últimos N días '
                             '(la tarea programada usa 7)')
    parser.add_argument('--operacion', choices=sorted(BASES), default='venta')
    parser.add_argument('--base', type=Path, help='Por defecto, la base real de la operación')
    parser.add_argument('--sitios', nargs='+', choices=sorted(SITES), default=list(DEFAULT_SITES))
    parser.add_argument('--autorizacion-confirmada', action='store_true')
    parser.add_argument('--inferencia', action='store_true',
                        help='Tras importar, estima la referencia con el modelo publicado en actores/analytics')
    parser.add_argument('--probar-make', nargs='?', const='alertas', choices=sorted(PRUEBAS),
                        help='Envía a Make una corrida ficticia (alertas, sin-novedades o error), '
                             'sin capturar ni importar')
    args = parser.parse_args()
    try:
        webhook = make_webhook.webhook_url()
    except ValueError as error:
        parser.exit(1, f'Error: {error}\n')
    if args.probar_make:
        if not webhook:
            parser.exit(1, 'Error: falta MAKE_WEBHOOK_URL en el entorno o en .env.\n')
        test, searches = test_run(args.probar_make, args.operacion)
        result = make_webhook.send(webhook, make_webhook.payload(test, 'prueba-ficticia', searches))
        print(json.dumps(result, ensure_ascii=False))
        return
    if not args.autorizacion_confirmada:
        parser.exit(1, 'Error: falta --autorizacion-confirmada.\n')
    base = args.base or BASES[args.operacion]
    if not base.exists():
        parser.exit(1, f'Error: no existe la base {base}. Importá primero un catálogo en Datos reales.\n')
    suffix = '' if args.operacion == 'venta' else f'-{args.operacion}'
    out = ROOT / f"data/raw/inmobiliarias{suffix}-{datetime.now():%Y%m%d-%H%M}"
    history = base.parent / 'actualizaciones.jsonl'
    full = args.barrido_completo or (args.barrido_cada_dias is not None
                                     and sweep_due(history, args.operacion, args.barrido_cada_dias))
    if full and not args.barrido_completo:
        print(f'Barrido completo: no hubo uno en los últimos {args.barrido_cada_dias} días.', flush=True)
    max_listings = BARRIDO_MAX if full else args.max_avisos
    entry = update(Store(base), out, args.sitios, max_listings, client=PoliteClient(),
                   history=history, echo=lambda line: print(line, flush=True),
                   webhook=webhook, operation=args.operacion, infer=args.inferencia, full_sweep=full)
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    if entry['estado'] == 'error':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
