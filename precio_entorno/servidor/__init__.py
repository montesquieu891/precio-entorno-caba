"""Servidor de la interfaz web, partido por tema.

`api.py` solo arma la aplicación. La lógica vive en estos módulos, y las rutas en `servidor/rutas/`, que solo
reciben el pedido y llaman a la función que corresponde:

- `contexto.py`: rutas de archivos, bases abiertas, capas cargadas y cachés que comparten todas las rutas.
- `cache_http.py`: encabezados de caché, compresión y la portada con los archivos versionados.
- `barrios.py`: estado, comparación de barrios, avisos de un barrio, barrios parecidos y lugares.
- `movilidad.py`: estacionamientos, cocheras y colectivos.
- `mapa.py`: contornos de barrios, hospitales, capas del mapa, radar y fuentes.
- `delitos.py`: celdas de delitos y concentración alrededor de un aviso.
- `busquedas.py`: intérprete de preferencias y búsquedas guardadas con su alerta.
- `geo.py`: piezas de GeoJSON que usan varias rutas.
"""
