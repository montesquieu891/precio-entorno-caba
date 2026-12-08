"""Panel de Streamlit de Lüga, para importar datos y probar la actualización.

Se ejecuta con `python -m streamlit run app.py`. Este archivo solo orquesta: cada sección de la página está
en `precio_entorno/panel/`, en el mismo orden en que aparece.
"""

from precio_entorno.panel import busquedas, comparacion, contexto, entorno_mapa, importar, referencia, sesion


def main():
    actual = sesion.abrir()
    eleccion = comparacion.mostrar(actual)
    entorno_mapa.mostrar(actual, eleccion)
    contexto.mostrar(actual, eleccion)
    searches = busquedas.guardar(actual, eleccion)
    importar.mostrar(actual, eleccion, searches)
    busquedas.alertas(actual)
    referencia.mostrar(actual, eleccion)


if __name__ == '__main__':
    main()
