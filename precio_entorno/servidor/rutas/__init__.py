"""Rutas de la API, una por tema. Cada archivo solo recibe el pedido y llama al módulo de su tema en `servidor/`."""

from . import barrios, busquedas, delitos, mapa, movilidad, portada

# Orden en que se suman a la aplicación. La portada va al final: después se monta la carpeta web/ en «/».
GRUPOS = (busquedas, barrios, movilidad, mapa, delitos, portada)
