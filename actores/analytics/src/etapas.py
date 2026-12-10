"""Etapas del Actor: qué produce cada operación, sin tocar Apify.

Cada etapa recibe el archivo de la entrada y devuelve un diccionario con lo que `main.py` publica:

- `pipeline`: registros para el almacén con nombre que comparten las etapas (el reporte del ETL).
- `registros`: registros de la corrida, `{clave: (valor, tipo de contenido)}`. `OUTPUT` es lo que
  devuelve `run-sync` a Make.
- `dataset`: filas para `push_data`.
- `estado`: el mensaje de estado de la corrida.
"""

from . import eda, entrada, inferencia, limpieza, negocio

CSV = 'text/csv; charset=utf-8'


def etl(content, filename, _etl_report):
    """Avisos crudos → CSV limpio en OUTPUT y reporte de calidad para el EDA."""
    clean, report = limpieza.etl(content, filename, inferencia.load()['delitos_barrio'])
    return {
        'pipeline': {'reporte_etl': report},
        'registros': {'REPORTE_ETL': (report, None), 'OUTPUT': (entrada.csv_text(clean), CSV)},
        'dataset': [limpieza.dataset_row(report)],
        'estado': f"ETL: {report['avisos']} avisos limpios de {report['filas_leidas']} filas",
    }


def dashboard(content, _filename, etl_report):
    """CSV limpio → tablas del dashboard en CSV y el cuerpo de Google Sheets en OUTPUT."""
    tables = eda.eda(entrada.read_clean(content), etl_report)
    registros = {f'{name}.csv': (entrada.csv_text(table), CSV) for name, table in tables.items()}
    registros['OUTPUT'] = (negocio.sheets_body(tables), None)
    return {'pipeline': {}, 'registros': registros, 'dataset': entrada.to_records(tables['barrios']),
            'estado': f"EDA: {len(tables['barrios'])} barrios"}


def references(content, _filename, _etl_report):
    """CSV limpio → referencia de publicación de cada aviso con el modelo ya entrenado.

    El dataset (que cobra por ítem) lleva solo la lista para revisar primero; la tabla completa va en
    `predicciones.csv` y en OUTPUT.
    """
    clean = entrada.read_clean(content)
    bundle = inferencia.load()
    predictions, skipped = inferencia.predict_clean(clean, bundle)
    table = negocio.compare_with_reference(clean, predictions, calibration=bundle.get('calibracion'))
    summary = negocio.summary(table, bundle, skipped)
    return {
        'pipeline': {},
        'registros': {'predicciones.csv': (entrada.csv_text(table), CSV), 'RESUMEN_INFERENCIA': (summary, None),
                      'OUTPUT': (negocio.predictions_body(table), None)},
        'dataset': entrada.to_records(negocio.to_review(table)),
        'estado': f"{summary['avisos_estimados']} referencias · {summary['debajo']} para revisar primero",
    }


STAGES = {'etl': etl, 'eda': dashboard, 'inferencia': references}


def run(operation, content, filename, etl_report=None):
    """Operación de la entrada → lo que la corrida publica."""
    return STAGES[operation](content, filename, etl_report)
