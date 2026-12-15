"""Amueblado y temporario de los avisos de Zonaprop anteriores al 15/12/2026, leídos del título que trae la URL.

Desde el 15/12/2026 las capturas leen esos dos rasgos del título y la descripción, como el resto
(`contrato.TRAITS`). Los avisos ya guardados no tienen el texto, pero en Zonaprop la URL lleva el título:
`/propiedades/clasificado/alclapin-monoambiente-amoblado-con-balcon-60756080.html`. Este comando lo lee de ahí,
completa solo los avisos que todavía no tienen el dato y no guarda el título.

Solo ve el título: un aviso que dice «amoblado» únicamente en la descripción queda en 0. Las inmobiliarias no
tienen el título en la URL y quedan sin dato hasta que una captura nueva las lea.

    python -m precio_entorno.rasgos_titulo --operacion alquiler
"""

import argparse
import re
from contextlib import closing

from precio_entorno.descripcion import RENT_MODEL_FIELDS, traits

SLUG = re.compile(r'/clasificado/[a-z]+-(.+)-\d+\.html')


def title_from_url(url):
    """Título del aviso en una URL de Zonaprop, con espacios en lugar de guiones; None si la URL no lo trae."""
    found = SLUG.search(str(url or ''))
    return found.group(1).replace('-', ' ') if found else None


def title_traits(url):
    """{rasgo: 1 o 0} de amueblado y temporario según el título de la URL; None si no hay título."""
    title = title_from_url(url)
    if title is None:
        return None
    found = traits(title)
    return {column: found[column] for column in RENT_MODEL_FIELDS}


def pending(db):
    """(id, url) de los avisos con URL de Zonaprop que todavía no tienen los rasgos de alquiler."""
    missing = ' OR '.join(f'{column} IS NULL' for column in RENT_MODEL_FIELDS)
    return db.execute(f"SELECT listing_id, url FROM listing_details WHERE url LIKE '%/clasificado/%' AND ({missing})")


def backfill(store):
    """Completa amueblado y temporario desde el título.

    Devuelve {'revisados', 'completados', rasgo: avisos de Zonaprop de la base que lo tienen, después de completar}.
    """
    with closing(store.connect()) as db:
        rows = pending(db).fetchall()
        found = [(listing_id, title_traits(url)) for listing_id, url in rows]
        updates = [{'id': listing_id, **values} for listing_id, values in found if values is not None]
        assignments = ', '.join(f'{column} = COALESCE({column}, :{column})' for column in RENT_MODEL_FIELDS)
        db.executemany(f'UPDATE listing_details SET {assignments} WHERE listing_id = :id', updates)
        db.commit()
        sums = ', '.join(f'COALESCE(SUM({column}), 0)' for column in RENT_MODEL_FIELDS)
        totals = dict(zip(RENT_MODEL_FIELDS, db.execute(
            f"SELECT {sums} FROM listing_details WHERE url LIKE '%/clasificado/%'").fetchone()))
    return {'revisados': len(rows), 'completados': len(updates), **totals}


def main(argv=None):
    from precio_entorno.actualizar import BASES
    from precio_entorno.store import Store

    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--operacion', choices=sorted(BASES), default='alquiler')
    args = parser.parse_args(argv)
    result = backfill(Store(BASES[args.operacion]))
    print(' · '.join(f'{k}: {v}' for k, v in result.items()))


if __name__ == '__main__':
    main()
