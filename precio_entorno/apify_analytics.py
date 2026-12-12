"""Publica, sube, construye y prueba el Actor «precio-entorno-analytics» por la API de Apify, sin el CLI.

    python -m precio_entorno.apify_analytics empaquetar                     # o --candidato <versión> del ciclo
    python -m precio_entorno.apify_analytics exportar --destino ../luga-actor-analytics
    python -m precio_entorno.apify_analytics subir --account 2
    python -m precio_entorno.apify_analytics probar --account 2
    python -m precio_entorno.apify_analytics gasto --account 2

`empaquetar` publica en la carpeta del Actor (`actores/analytics/src/`) los artefactos ya hechos
fuera de él, con la huella verificada. `evaluacion.json` y el resumen de delitos van a Git; `modelo.joblib`
no, porque lleva coordenadas y USD/m² de los avisos de entrenamiento y el repositorio es público: vive en
disco y en el ZIP que `subir` deja en Apify. Tampoco hay que exportarlo a un repositorio público.

- `modelo/`: el modelo entrenado (`data/processed/inferencia/modelo.joblib`, que genera
  `python -m entrenamiento.entrenar entrenar`) y su `evaluacion.json`.
- `referencias/delitos_barrio.json`: el resumen por barrio de `data/raw/delitos_2025.csv`, con el
  SHA-256 del archivo oficial verificado.

`exportar` escribe en una carpeta exactamente lo que `subir` manda a Apify: es el repositorio de
entrega del Actor, que se evalúa sin el resto de Lüga.

`subir` crea el Actor (privado) si no existe, reemplaza su código por la carpeta `actores/analytics/`
tal como está (más los dos módulos del contrato de avisos que comparte con Lüga) y lo construye. No
sube nada de entrenamiento. Así el Actor no descarga nada ni carga el modelo desde un almacén.
`probar` corre ETL, EDA e inferencia con `run-sync`, igual que Make, y guarda las salidas en
`data/processed/pipeline-apify/`. Antes de cada operación paga se controla que la cuenta quede
debajo del tope de USD 5. El token nunca se imprime.
"""

import argparse
import base64
import hashlib
import hmac
import io
import json
import string
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from precio_entorno.run_pilot import apify_token

ROOT = Path(__file__).resolve().parents[1]
# Apify acepta hasta 3 MiB de código en línea por versión (sourceFilesTooLarge). Más grande, el código va en un
# ZIP dentro de un almacén de la misma cuenta y la versión lo referencia, como hace `apify push`.
INLINE_LIMIT_BYTES = 3 * 2**20
SOURCE_STORE = 'luga-actor-analytics-codigo'
NAME = 'precio-entorno-analytics'
VERSION = '0.1'
ACTOR_DIR = ROOT / 'actores/analytics'
# Módulos del contrato de avisos que el Actor comparte con el resto de Lüga.
SHARED_MODULES = ['__init__.py', 'contrato.py']
MODEL_DIR = ROOT / 'data/processed/inferencia'
CRIMES = ROOT / 'data/raw/delitos_2025.csv'
ACCOUNT_CAP_USD = 5.0
MARGIN_USD = 0.05  # Lo que puede costar una construcción o una prueba de ETL, EDA e inferencia.
RAW = ROOT / 'data/raw/venta-consolidada-20261108/avisos.json'


class Apify:
    def __init__(self, token):
        self.token = token

    def call(self, method, path, params=None, body=None, raw=None, content_type='application/json', timeout=60):
        url = f'https://api.apify.com/v2/{path}' + ('?' + urlencode(params) if params else '')
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        request = Request(url, data=data, method=method,
                          headers={'Authorization': f'Bearer {self.token}', 'Content-Type': content_type})
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = response.read()
                return payload, response.headers.get('Content-Type', '')
        except HTTPError as error:
            detail = error.read().decode('utf-8', 'replace')[:500]
            raise SystemExit(f'Apify respondió HTTP {error.code} en {path.split("?")[0]}: {detail}') from None

    def json(self, method, path, **kw):
        return json.loads(self.call(method, path, **kw)[0])['data']

    def usage_usd(self):
        data = self.json('GET', 'users/me/usage/monthly')
        return float(data.get('totalUsageCreditsUsdAfterVolumeDiscount') or 0), data['usageCycle']


def actor_paths():
    """Archivos de la carpeta del Actor que se suben: `.actor/`, `main.py` y `src/` con sus artefactos."""
    paths = sorted(p for p in ACTOR_DIR.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    return [p for p in paths if p.relative_to(ACTOR_DIR).as_posix() != '__init__.py']


def source_files():
    """Código y artefactos del Actor, con nombres relativos a su carpeta, y el contrato de avisos."""
    files = [{'name': p.relative_to(ACTOR_DIR).as_posix(), 'format': 'BASE64' if p.suffix == '.joblib' else 'TEXT',
              'content': base64.b64encode(p.read_bytes()).decode() if p.suffix == '.joblib'
              else p.read_text(encoding='utf-8')} for p in actor_paths()]
    files += [{'name': f'precio_entorno/{m}', 'format': 'TEXT',
               'content': (ROOT / 'precio_entorno' / m).read_text(encoding='utf-8')} for m in SHARED_MODULES]
    return files


def package(model_dir=MODEL_DIR, crimes=CRIMES):
    """Publica en la carpeta del Actor el modelo entrenado y el resumen de delitos, con la huella verificada."""
    from actores.analytics.src import inferencia, limpieza
    from precio_entorno.eda_delitos import barrio_summary

    model = (model_dir / inferencia.MODELO.name).read_bytes()
    report_text = (model_dir / inferencia.EVALUACION.name).read_text(encoding='utf-8')
    if hashlib.sha256(model).hexdigest() != json.loads(report_text).get('artefacto_sha256'):
        raise SystemExit('La huella de modelo.joblib no coincide con evaluacion.json: no se publica nada.')
    summary = barrio_summary(crimes)
    if summary['calidad']['sha256'] != limpieza.CRIMES_SHA256:
        raise SystemExit(f'{crimes} no es el archivo oficial esperado (SHA-256 distinto): no se publica nada.')
    inferencia.MODELO.parent.mkdir(parents=True, exist_ok=True)
    inferencia.MODELO.write_bytes(model)
    inferencia.EVALUACION.write_text(report_text, encoding='utf-8')
    inferencia.DELITOS.parent.mkdir(parents=True, exist_ok=True)
    inferencia.DELITOS.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return [inferencia.MODELO, inferencia.EVALUACION, inferencia.DELITOS]


def export(target):
    """Escribe en `target` lo mismo que `subir` manda a Apify: es el repositorio de entrega del Actor."""
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for item in source_files():
        path = target / item['name']
        path.parent.mkdir(parents=True, exist_ok=True)
        if item['format'] == 'BASE64':
            path.write_bytes(base64.b64decode(item['content']))
        else:
            path.write_text(item['content'], encoding='utf-8', newline='\n')
        written.append(path)
    ignore = target / '.gitignore'
    ignore.write_text('__pycache__/\nstorage/\n.env\n', encoding='utf-8', newline='\n')
    return [*written, ignore]


def check_budget(api):
    used, cycle = api.usage_usd()
    print(f'Gasto de la cuenta en el ciclo {cycle["startAt"][:10]} a {cycle["endAt"][:10]}: USD {used:.3f}')
    if used + MARGIN_USD > ACCOUNT_CAP_USD:
        raise SystemExit(f'La cuenta quedaría cerca del tope de USD {ACCOUNT_CAP_USD}: no se corre nada.')
    return used


def find_actor(api):
    for actor in api.json('GET', 'acts', params={'my': 'true', 'limit': 100})['items']:
        if actor['name'] == NAME:
            return actor
    return None


def source_zip(files):
    """Los mismos archivos de `source_files`, en un ZIP con la estructura de la carpeta del Actor."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for item in files:
            content = base64.b64decode(item['content']) if item['format'] == 'BASE64' else item['content'].encode()
            archive.writestr(item['name'], content)
    return buffer.getvalue()


def source_version(api, files):
    """La versión del Actor: el código en línea si entra, si no un ZIP en un almacén privado de la cuenta."""
    version = {'versionNumber': VERSION, 'buildTag': 'latest'}
    if len(json.dumps(files).encode()) <= INLINE_LIMIT_BYTES:
        return {**version, 'sourceType': 'SOURCE_FILES', 'sourceFiles': files}
    packed = source_zip(files)
    store = api.json('POST', 'key-value-stores', params={'name': SOURCE_STORE})
    key = f'codigo-{hashlib.sha256(packed).hexdigest()[:16]}.zip'
    api.call('PUT', f'key-value-stores/{store["id"]}/records/{key}', raw=packed, content_type='application/zip',
             timeout=300)
    print(f'Código en un ZIP de {len(packed) / 2**20:.1f} MiB en el almacén {SOURCE_STORE} ({key})')
    # El almacén es privado: la construcción lo baja con una URL firmada que abre solo este registro.
    signature = record_signature(store['urlSigningSecretKey'], key)
    return {**version, 'sourceType': 'TARBALL',
            'tarballUrl': f'https://api.apify.com/v2/key-value-stores/{store["id"]}/records/{key}?signature={signature}'}


def record_signature(secret, key):
    """Firma de un registro de un almacén privado, igual que `apify_client` (HMAC-SHA256 truncado, en base62)."""
    number = int(hmac.new(secret.encode(), key.encode(), hashlib.sha256).hexdigest()[:30], 16)
    digits = string.digits + string.ascii_letters
    encoded = ''
    while number:
        number, rest = divmod(number, 62)
        encoded = digits[rest] + encoded
    return encoded or '0'


def upload(api):
    check_budget(api)
    version = source_version(api, source_files())
    actor = find_actor(api)
    if actor is None:
        actor = api.json('POST', 'acts', body={
            'name': NAME, 'title': 'Lüga · Analytics (ETL, EDA e inferencia)', 'isPublic': False, 'versions': [version],
            'defaultRunOptions': {'build': 'latest', 'timeoutSecs': 300, 'memoryMbytes': 1024}})
        print(f'Actor creado: {actor["id"]}')
    else:
        api.json('PUT', f'acts/{actor["id"]}/versions/{VERSION}', body=version)
        print(f'Código actualizado: {actor["id"]}')
    build = api.json('POST', f'acts/{actor["id"]}/builds', params={'version': VERSION, 'waitForFinish': 60})
    while build['status'] in ('READY', 'RUNNING'):
        time.sleep(5)
        build = api.json('GET', f'actor-builds/{build["id"]}', params={'waitForFinish': 30})
    print(f'Construcción {build["id"]}: {build["status"]}')
    if build['status'] != 'SUCCEEDED':
        log = api.call('GET', f'logs/{build["id"]}')[0].decode('utf-8', 'replace')
        raise SystemExit(log[-3000:])
    user = api.json('GET', 'users/me')['username']
    print(f'Para Make: https://api.apify.com/v2/acts/{user}~{NAME}/run-sync')
    return actor


def run_sync(api, actor_id, actor_input):
    payload, content_type = api.call('POST', f'acts/{actor_id}/run-sync', params={'timeout': 280},
                                     body=actor_input, timeout=300)
    return payload, content_type


def probe(api, out):
    check_budget(api)
    actor = find_actor(api)
    if actor is None:
        raise SystemExit('El Actor no existe: corré primero `subir`.')
    out.mkdir(parents=True, exist_ok=True)
    raw = RAW.read_bytes()
    start = time.monotonic()
    csv_bytes, kind = run_sync(api, actor['id'], {'operacion': 'etl', 'nombreArchivo': RAW.name,
                                                  'contenidoBase64': base64.b64encode(raw).decode()})
    (out / 'dataset_limpio.csv').write_bytes(csv_bytes)
    print(f'ETL: {len(csv_bytes):,} bytes ({kind}) en {time.monotonic() - start:.0f} s')
    start = time.monotonic()
    body, kind = run_sync(api, actor['id'], {'operacion': 'eda',
                                             'contenidoBase64': base64.b64encode(csv_bytes).decode()})
    (out / 'sheets_body.json').write_bytes(body)
    tabs = [d['range'] for d in json.loads(body)['data']]
    print(f'EDA: {len(body):,} bytes ({kind}) en {time.monotonic() - start:.0f} s · pestañas {tabs}')
    start = time.monotonic()
    body, kind = run_sync(api, actor['id'], {'operacion': 'inferencia',
                                             'contenidoBase64': base64.b64encode(csv_bytes).decode()})
    (out / 'sheets_predicciones_body.json').write_bytes(body)
    rows = len(json.loads(body)['data'][0]['values']) - 1
    print(f'Inferencia: {rows} referencias ({kind}) en {time.monotonic() - start:.0f} s')
    for run in api.json('GET', f'acts/{actor["id"]}/runs', params={'desc': 'true', 'limit': 3})['items']:
        detail = api.json('GET', f'actor-runs/{run["id"]}')
        print(f'Corrida {run["id"]}: {detail["status"]} · USD {detail.get("usageTotalUsd") or 0:.4f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('accion', choices=('empaquetar', 'exportar', 'subir', 'probar', 'gasto'))
    parser.add_argument('--account', type=int, help='Cuenta de Apify según el orden del .env')
    parser.add_argument('--salida', type=Path, default=ROOT / 'data/processed/pipeline-apify')
    parser.add_argument('--destino', type=Path, help='Carpeta del repositorio de entrega (exportar)')
    parser.add_argument('--candidato', help='Versión aprobada de data/processed/inferencia/candidatos/ (empaquetar)')
    args = parser.parse_args()
    if args.accion == 'empaquetar':
        model_dir = MODEL_DIR / 'candidatos' / args.candidato if args.candidato else MODEL_DIR
        if not model_dir.is_dir():
            raise SystemExit(f'No existe el candidato {model_dir}: corré `python -m entrenamiento.ciclo`.')
        for path in package(model_dir):
            print(f'Publicado: {path.relative_to(ROOT).as_posix()}')
        return
    if args.accion == 'exportar':
        if args.destino is None:
            parser.error('--destino es obligatorio para exportar')
        print(f'Exportados {len(export(args.destino))} archivos a {args.destino}')
        return
    if args.account is None:
        parser.error('--account es obligatorio para hablar con Apify')
    api = Apify(apify_token(args.account))
    if args.accion == 'subir':
        upload(api)
    elif args.accion == 'probar':
        probe(api, args.salida)
    else:
        check_budget(api)


if __name__ == '__main__':
    main()
