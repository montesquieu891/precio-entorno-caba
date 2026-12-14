import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from precio_entorno.descripcion import DESCRIPTION_FIELDS


# Columnas opcionales de listing_details: un aviso que no las trae se guarda sin dato.
# Los rasgos de la descripción valen 1 (lo menciona) o 0 (no lo menciona); sin texto quedan sin dato.
OPTIONAL_DETAILS = ('expenses', 'age_years', 'condition', 'garages', 'floor') + DESCRIPTION_FIELDS
TRAIT_COLUMNS = ', '.join(f'{column} INTEGER' for column in DESCRIPTION_FIELDS)
# Bases creadas antes de sumar alquileres o los datos del edificio: columnas que se agregan si faltan.
ADDED_COLUMNS = (('listing_details', 'expenses', 'REAL'),
                 ('listing_details', 'age_years', 'INTEGER'),
                 ('listing_details', 'condition', 'TEXT'),
                 ('listing_details', 'garages', 'INTEGER'),
                 ('listing_details', 'floor', 'INTEGER'),
                 ('listings', 'status', "TEXT NOT NULL DEFAULT 'activo'"),
                 ('listings', 'status_at', 'TEXT'),
                 ('listings', 'last_seen', 'TEXT'),
                 *(('listing_details', c, 'INTEGER') for c in DESCRIPTION_FIELDS))
DETAIL_COLUMNS = ('url', 'captured_at', 'currency', 'total_area_m2', 'latitude', 'longitude',
                  'location_accuracy_m') + OPTIONAL_DETAILS
INSERT_DETAILS = (f"INSERT INTO listing_details (listing_id, source, {', '.join(DETAIL_COLUMNS)}) "
                  f"VALUES (:id, :source, {', '.join(':' + c for c in DETAIL_COLUMNS)})")
EMPTY_DETAILS = dict.fromkeys(OPTIONAL_DETAILS)

# Vigencia de un aviso. `no_visto`: faltó en un barrido completo de su fuente, pero sigue contando
# (puede ser un error pasajero del sitio). `baja`: faltó en dos barridos completos seguidos.
# `reservado` queda definido para las fuentes que lo publiquen.
STATUSES = ('activo', 'no_visto', 'reservado', 'baja')
VIGENTES = ('activo', 'no_visto')
# Caducidad por tiempo. Las capturas programadas leen solo los avisos más recientes de cada fuente, así que un aviso
# viejo que se vendió nunca «falta» en ellas: sin barrido completo (RE/MAX bloquea, Zonaprop es pago) no hay otra
# señal de baja. Un aviso vigente que no se vio en los DIAS_SIN_VER días previos a la última captura de la base no
# se muestra. Se cuenta desde la última captura y no desde hoy, para que una copia publicada no se vacíe sola.
DIAS_SIN_VER = 21
# Si en un barrido completo falta más de esta proporción de los avisos vigentes de la fuente vistos hace poco (en los
# DIAS_SIN_VER días previos al barrido), se supone una falla del sitio o del lector y no se cambia ninguna vigencia.
# Solo cuentan los vistos hace poco: un aviso viejo que nunca se dio de baja no prueba nada, y contarlo hacía de la
# guarda un trinquete (cuanto más bloqueaba, más avisos viejos se acumulaban y más bloqueaba: C21 alquiler, 07/12).
MAX_FALTANTES = 0.3


SEARCH_COLUMNS = """
    id INTEGER PRIMARY KEY, neighborhood TEXT NOT NULL, budget INTEGER NOT NULL,
    min_area INTEGER NOT NULL, rooms INTEGER NOT NULL, currency TEXT NOT NULL DEFAULT 'USD',
    rooms_or_more INTEGER NOT NULL DEFAULT 0 CHECK (rooms_or_more IN (0, 1)),
    UNIQUE (neighborhood, budget, min_area, rooms, currency, rooms_or_more)
"""


def columns_of(db, table):
    return {row['name'] for row in db.execute(f'PRAGMA table_info({table})')}


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self.connect()) as db:
            db.executescript(f"""
                CREATE TABLE IF NOT EXISTS listings (
                    id TEXT PRIMARY KEY, neighborhood TEXT NOT NULL,
                    price INTEGER NOT NULL, covered_area INTEGER NOT NULL, rooms INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'activo', status_at TEXT, last_seen TEXT
                );
                -- Precio publicado en cada momento en que se vio distinto: el primero y cada cambio.
                CREATE TABLE IF NOT EXISTS listing_prices (
                    listing_id TEXT NOT NULL REFERENCES listings(id), price REAL NOT NULL,
                    currency TEXT NOT NULL, seen_at TEXT
                );
                CREATE INDEX IF NOT EXISTS listing_prices_listing ON listing_prices (listing_id);
                CREATE TABLE IF NOT EXISTS listing_details (
                    listing_id TEXT PRIMARY KEY REFERENCES listings(id), source TEXT NOT NULL,
                    url TEXT NOT NULL, captured_at TEXT NOT NULL, currency TEXT NOT NULL,
                    total_area_m2 REAL, latitude REAL, longitude REAL, location_accuracy_m REAL,
                    expenses REAL, age_years INTEGER, condition TEXT, garages INTEGER, floor INTEGER,
                    {TRAIT_COLUMNS}
                );
                CREATE TABLE IF NOT EXISTS crime_file (
                    id INTEGER PRIMARY KEY CHECK (id = 1), filename TEXT NOT NULL, digest TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS crimes (
                    event_date TEXT NOT NULL, neighborhood TEXT NOT NULL, kind TEXT NOT NULL,
                    hour INTEGER, count INTEGER NOT NULL, event_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS searches (
                    {SEARCH_COLUMNS}
                );
                CREATE TABLE IF NOT EXISTS alerts (
                    search_id INTEGER REFERENCES searches(id), listing_id TEXT REFERENCES listings(id),
                    PRIMARY KEY (search_id, listing_id)
                );
            """)
            # Reemplazar la tabla padre sin cambiar los IDs de las búsquedas ni las alertas.
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute("BEGIN IMMEDIATE")
            if 'rooms_or_more' not in {row['name'] for row in db.execute('PRAGMA table_info(searches)')}:
                columns = {row['name'] for row in db.execute('PRAGMA table_info(searches)')}
                currency = 'currency' if 'currency' in columns else "'USD'"
                db.execute(f"CREATE TABLE searches_new ({SEARCH_COLUMNS})")
                db.execute(f"""
                    INSERT INTO searches_new (id, neighborhood, budget, min_area, rooms, currency)
                    SELECT id, neighborhood, budget, min_area, rooms, {currency} FROM searches
                """)
                db.execute("DROP TABLE searches")
                db.execute("ALTER TABLE searches_new RENAME TO searches")
            # Bases creadas antes de sumar alquileres o los datos del edificio: se agregan las columnas nuevas.
            for table, column, kind in ADDED_COLUMNS:
                if column not in columns_of(db, table):
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {kind}')
            # Bases anteriores a la vigencia: el aviso se vio por última vez en su captura y su primer
            # precio es el guardado. Solo completa lo que falta, así que repetirlo no cambia nada.
            db.execute("""
                UPDATE listings SET last_seen = (
                    SELECT captured_at FROM listing_details WHERE listing_id = listings.id)
                WHERE last_seen IS NULL
            """)
            db.execute("""
                INSERT INTO listing_prices (listing_id, price, currency, seen_at)
                SELECT l.id, l.price, COALESCE(d.currency, 'USD'), d.captured_at
                FROM listings l LEFT JOIN listing_details d ON d.listing_id = l.id
                WHERE NOT EXISTS (SELECT 1 FROM listing_prices p WHERE p.listing_id = l.id)
            """)
            db.commit()
            db.execute('PRAGMA foreign_keys = ON')

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def seed(self, listings):
        with closing(self.connect()) as db, db:
            db.executemany(self._insert_sql(), listings)

    @staticmethod
    def _insert_sql():
        return """INSERT OR IGNORE INTO listings (id, neighborhood, price, covered_area, rooms)
                  VALUES (:id, :neighborhood, :price, :covered_area, :rooms)"""

    def ingest(self, listings, *, source=None, stats=None):
        """Guarda los avisos nuevos y genera sus alertas. Un aviso ya conocido no se duplica: se anota que
        se volvió a ver, vuelve a `activo` si estaba dado de baja y, si cambió su precio publicado, se
        guarda el precio nuevo en el historial y se vuelve a comparar con las búsquedas (una baja de precio
        puede hacerlo entrar en un presupuesto). Si se pasa `stats`, se completa con esos conteos."""
        new_listings = new_alerts = price_changes = reactivated = 0
        with closing(self.connect()) as db, db:
            if source is not None:
                db.execute("BEGIN IMMEDIATE")
                catalog = db.execute("SELECT source FROM listing_details LIMIT 1").fetchone()
                if catalog and catalog['source'] != source:
                    raise ValueError('La base ya tiene avisos de otro catálogo autorizado.')
            for item in listings:
                seen_at = item.get('captured_at')
                currency = item.get('currency') or 'USD'
                if not db.execute(self._insert_sql(), item).rowcount:
                    changed, back = self._seen_again(db, item, seen_at, currency)
                    price_changes += changed
                    reactivated += back
                    if changed or back:
                        new_alerts += self._match(db, item, currency)
                    continue
                db.execute("UPDATE listings SET last_seen = ? WHERE id = ?", (seen_at, item['id']))
                db.execute("INSERT INTO listing_prices VALUES (?, ?, ?, ?)",
                           (item['id'], item['price'], currency, seen_at))
                if source is not None:
                    db.execute(INSERT_DETAILS, {**EMPTY_DETAILS, **item, 'source': source})
                new_listings += 1
                new_alerts += self._match(db, item, currency)
        if stats is not None:
            stats.update(cambios_de_precio=price_changes, reactivados=reactivated)
        return new_listings, new_alerts

    def complete_details(self, listings, fields=OPTIONAL_DETAILS):
        """Completa datos opcionales de avisos que ya están en la base, sin pisar lo que ya tienen.

        Sirve para sumar datos de una relectura (rasgos de la descripción, antigüedad) sin volver a
        importar. Los avisos que no están en la base se ignoran. Devuelve cuántos avisos cambiaron.
        """
        sets = ', '.join(f'{c} = COALESCE({c}, :{c})' for c in fields)
        missing = ' OR '.join(f'({c} IS NULL AND :{c} IS NOT NULL)' for c in fields)
        sql, empty = f"UPDATE listing_details SET {sets} WHERE listing_id = :id AND ({missing})", dict.fromkeys(fields)
        with closing(self.connect()) as db, db:
            return sum(db.execute(sql, {**empty, **item}).rowcount for item in listings)

    @staticmethod
    def _match(db, item, currency):
        # Una búsqueda solo recibe avisos publicados en su misma moneda, y cada aviso una sola vez. Su barrio puede
        # ser una lista («Almagro, Caballito», ver contrato.official_neighborhoods): el aviso tiene que estar en uno.
        return db.execute("""
            INSERT OR IGNORE INTO alerts (search_id, listing_id)
            SELECT id, :id FROM searches
            WHERE (neighborhood = :neighborhood OR ', ' || neighborhood || ', ' LIKE '%, ' || :neighborhood || ', %')
                AND budget >= :price AND min_area <= :covered_area
                AND (rooms = :rooms OR (rooms_or_more = 1 AND rooms < :rooms))
                AND currency = :currency
        """, dict(item, currency=currency)).rowcount

    @staticmethod
    def _seen_again(db, item, seen_at, currency):
        """Devuelve (cambió el precio, volvió de una baja) para un aviso que ya estaba en la base."""
        row = db.execute("""
            SELECT l.price, l.status, l.last_seen, COALESCE(d.currency, 'USD') AS currency
            FROM listings l LEFT JOIN listing_details d ON d.listing_id = l.id WHERE l.id = ?
        """, (item['id'],)).fetchone()
        # Una captura más vieja que la última vista no cambia nada (por ejemplo, al reimportar un archivo).
        if seen_at and row['last_seen'] and seen_at < row['last_seen']:
            return False, False
        back = row['status'] not in VIGENTES
        db.execute("""
            UPDATE listings SET last_seen = COALESCE(?, last_seen),
                status = 'activo', status_at = CASE WHEN status = 'activo' THEN status_at ELSE ? END
            WHERE id = ?
        """, (seen_at, seen_at, item['id']))
        changed = (item['price'], currency) != (row['price'], row['currency'])
        if changed:
            db.execute("UPDATE listings SET price = ? WHERE id = ?", (item['price'], item['id']))
            db.execute("UPDATE listing_details SET currency = ? WHERE listing_id = ?", (currency, item['id']))
            db.execute("INSERT INTO listing_prices VALUES (?, ?, ?, ?)", (item['id'], item['price'], currency, seen_at))
        return changed, back

    def apply_sweep(self, prefix, seen_ids, seen_at):
        """Aplica un barrido completo de una fuente (todos sus avisos, no solo los más recientes).

        Los avisos de la fuente (`prefix:...`) que se vieron quedan `activo`. Los vigentes que no se vieron
        pasan de `activo` a `no_visto` y de `no_visto` a `baja`: hace falta faltar en dos barridos seguidos.
        Solo se debe llamar con barridos completos: en una captura de los más recientes, faltar no
        significa que el aviso se haya dado de baja. La guarda contra fallas de la fuente mira solo los avisos vistos
        en los DIAS_SIN_VER días previos (ver MAX_FALTANTES).
        """
        pattern = prefix + ':%'
        cutoff = (datetime.fromisoformat(seen_at) - timedelta(days=DIAS_SIN_VER)).isoformat()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TEMP TABLE seen (id TEXT PRIMARY KEY)")
            db.executemany("INSERT OR IGNORE INTO seen VALUES (?)", ((i,) for i in seen_ids))
            marks = ','.join('?' * len(VIGENTES))
            counts = db.execute(f"""
                SELECT COUNT(*), SUM(id NOT IN (SELECT id FROM seen)),
                       SUM(last_seen IS NULL OR last_seen >= ?),
                       SUM((last_seen IS NULL OR last_seen >= ?) AND id NOT IN (SELECT id FROM seen))
                FROM listings WHERE id LIKE ? AND status IN ({marks})
            """, (cutoff, cutoff, pattern, *VIGENTES)).fetchone()
            vigentes, missing, recent, recent_missing = (n or 0 for n in counts)
            result = {'vigentes': vigentes, 'faltantes': missing, 'vigentes_recientes': recent,
                      'faltantes_recientes': recent_missing, 'no_vistos': 0, 'bajas': 0, 'reactivados': 0}
            if vigentes and not seen_ids:
                return {**result, 'aplicado': False, 'motivo': 'El barrido no vio ningún aviso: se supone una falla.'}
            if recent and recent_missing > MAX_FALTANTES * recent:
                return {**result, 'aplicado': False,
                        'motivo': f'Faltan {recent_missing} de {recent} avisos vistos en los últimos {DIAS_SIN_VER} '
                                  'días: se supone una falla de la fuente.'}
            result['reactivados'] = db.execute("""
                UPDATE listings SET status = 'activo', status_at = ? WHERE id LIKE ? AND status != 'activo'
                    AND id IN (SELECT id FROM seen)
            """, (seen_at, pattern)).rowcount
            db.execute("""
                UPDATE listings SET last_seen = ? WHERE id LIKE ? AND id IN (SELECT id FROM seen)
                    AND (last_seen IS NULL OR last_seen < ?)
            """, (seen_at, pattern, seen_at))
            result['bajas'] = db.execute("""
                UPDATE listings SET status = 'baja', status_at = ?
                WHERE id LIKE ? AND status = 'no_visto' AND id NOT IN (SELECT id FROM seen)
            """, (seen_at, pattern)).rowcount
            result['no_vistos'] = db.execute("""
                UPDATE listings SET status = 'no_visto', status_at = ?
                WHERE id LIKE ? AND status = 'activo' AND id NOT IN (SELECT id FROM seen)
            """, (seen_at, pattern)).rowcount
            db.execute("DROP TABLE seen")
            return {**result, 'aplicado': True}

    def save_search(self, neighborhood, budget, min_area, rooms, currency='USD', or_more=False):
        with closing(self.connect()) as db, db:
            return bool(db.execute("""
                INSERT OR IGNORE INTO searches (neighborhood, budget, min_area, rooms, currency, rooms_or_more)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (neighborhood, budget, min_area, rooms, currency, int(or_more))).rowcount)

    def delete_search(self, search_id):
        """Quita una búsqueda guardada y los avisos que le habían llegado. Devuelve si existía."""
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM alerts WHERE search_id = ?", (search_id,))
            return bool(db.execute("DELETE FROM searches WHERE id = ?", (search_id,)).rowcount)

    def listings(self, include_inactive=False):
        """Avisos vigentes (`activo` o `no_visto`). Con `include_inactive`, también los reservados y dados de baja."""
        where = '' if include_inactive else f"WHERE l.status IN ({','.join('?' * len(VIGENTES))})"
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                f"SELECT l.*, d.* FROM listings l LEFT JOIN listing_details d ON d.listing_id = l.id {where} ORDER BY l.id",
                () if include_inactive else VIGENTES)]

    def price_history(self, listing_id):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT price, currency, seen_at FROM listing_prices WHERE listing_id = ? ORDER BY rowid",
                (listing_id,))]

    def searches(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM searches ORDER BY id")]

    def alerts(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("""
                SELECT a.search_id, l.*, d.url, COALESCE(d.currency, 'USD') AS currency, d.expenses
                FROM alerts a JOIN listings l ON l.id = a.listing_id
                LEFT JOIN listing_details d ON d.listing_id = l.id
                ORDER BY a.search_id, l.id
            """)]

    def entries(self):
        """Todos los avisos, también los que ya no están publicados, con `entered_at`: la última vez que entraron
        con un precio nuevo (la primera captura o un cambio de precio). Es lo que mira una alerta guardada en el
        navegador: encaja si entró después de crearla, igual que `ingest` genera las alertas de la base."""
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("""
                SELECT l.*, d.url, COALESCE(d.currency, 'USD') AS currency, d.expenses, p.entered_at
                FROM listings l
                JOIN (SELECT listing_id, MAX(seen_at) AS entered_at FROM listing_prices GROUP BY listing_id) p
                    ON p.listing_id = l.id
                LEFT JOIN listing_details d ON d.listing_id = l.id
                ORDER BY l.id
            """)]

    def replace_crimes(self, events, filename, digest):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT digest FROM crime_file").fetchone()
            if previous and previous['digest'] == digest:
                return False
            db.execute("DELETE FROM crimes")
            db.executemany("INSERT INTO crimes VALUES (?, ?, ?, ?, ?, ?)", events)
            db.execute("INSERT OR REPLACE INTO crime_file VALUES (1, ?, ?)", (filename, digest))
            return True

    def crime_periods(self):
        with closing(self.connect()) as db:
            file = db.execute("SELECT filename, digest FROM crime_file").fetchone()
            periods = db.execute("""
                SELECT DISTINCT substr(event_date, 1, 7) AS period FROM crimes ORDER BY period DESC
            """)
            return dict(file) if file else None, [row['period'] for row in periods]

    def crime_summary(self, neighborhood, period):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("""
                SELECT kind, hour, SUM(count) AS count FROM crimes
                WHERE neighborhood = ? AND substr(event_date, 1, 7) = ?
                GROUP BY kind, hour ORDER BY kind, hour
            """, (neighborhood, period))]


def _moment(text):
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def freshness(listings, days=DIAS_SIN_VER):
    """Separa los avisos vistos en los `days` días previos a la última captura de los que no se volvieron a ver.

    Devuelve los avisos que se muestran, la fecha de la última captura, el límite y cuántos quedan fuera. Un aviso
    sin `last_seen` (no debería haber: la migración lo completa) se muestra.
    """
    seen = [_moment(i['last_seen']) for i in listings if i.get('last_seen')]
    if not seen:
        return {'avisos': list(listings), 'referencia': None, 'desde': None, 'dias': days, 'ocultos': 0}
    reference = max(seen)
    since = reference - timedelta(days=days)
    shown = [i for i in listings if not i.get('last_seen') or _moment(i['last_seen']) >= since]
    return {'avisos': shown, 'referencia': reference.isoformat(), 'desde': since.isoformat(), 'dias': days,
            'ocultos': len(listings) - len(shown)}
