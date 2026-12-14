"""Panel de Streamlit de Lüga, para importar datos y probar la actualización.

Se ejecuta con `python -m streamlit run app.py`. Comparar barrios, guardar búsquedas y ver alertas se hace en la
web (`python -m precio_entorno.api`): este panel carga datos y, con datos reales de venta, muestra la referencia
de precio del modelo (entrega de inferencia). Cada sección está en `precio_entorno/panel/`.
"""

from precio_entorno.panel import importar, referencia, sesion


def main():
    actual = sesion.abrir()
    importar.mostrar(actual)
    referencia.mostrar(actual)


if __name__ == '__main__':
    main()
