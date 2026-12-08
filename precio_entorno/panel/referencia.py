"""Referencia de precio publicado de venta (USD/m²) con el modelo ya entrenado del Actor de analytics."""

import pandas as pd
import streamlit as st


def evaluation_note(bundle):
    """Métricas de prueba del modelo publicado."""
    evaluation = bundle['report']
    c1, c2, c3 = st.columns(3)
    c1.metric('MAE de prueba (USD/m²)', f"{evaluation['modelo_prueba']['mae']:,.0f}")
    c2.metric('MAE baseline (USD/m²)', f"{evaluation['baseline_prueba']['mae']:,.0f}")
    c3.metric('Prueba dentro de ±20 %', f"{evaluation['dentro_20_pct_prueba']:.1%}")
    st.caption(f"Modelo {bundle['version']} · {evaluation['prueba']} observaciones de prueba · "
               f"Entrenado {evaluation['fecha_utc'][:10]}. Prueba histórica, sin validación temporal.")
    if 'prueba_solo_campos_importador' in evaluation:
        st.caption('Con los campos básicos del importador, sin enriquecimiento, el MAE de prueba es '
                   f"{evaluation['prueba_solo_campos_importador']['mae']:,.0f} USD/m².")


def references(bundle, predict, eleccion):
    """Referencias para los avisos en USD del barrio elegido, con descarga."""
    candidates = [r for r in eleccion.listings
                  if r['neighborhood'] == eleccion.neighborhood and r.get('currency') == 'USD']
    if candidates:
        frame = pd.DataFrame(candidates)
        frame['agency'] = frame['id'].str.split(':').str[0]
        prediction = predict(bundle, frame)
        st.dataframe(prediction, hide_index=True)
        st.download_button('Descargar referencias', prediction.to_csv(index=False),
                           'referencias_publicacion.csv', 'text/csv')
    st.caption('Referencia de publicación de venta en USD, no tasación ni precio de cierre. '
               'El modelo operativo fue reajustado con todo el corte histórico. '
               'Las variables faltantes se indican por aviso; su error puede superar al de prueba. '
               'Los delitos registrados se mantienen como contexto separado.')


def mostrar(sesion, eleccion):
    """Solo con datos reales de venta: el modelo se entrenó con avisos de venta en USD."""
    if sesion.demo or sesion.operation != 'venta':
        return
    from actores.analytics.src.inferencia import MODELO, load, predict

    st.subheader('Referencia de precio publicado')
    if not MODELO.exists():
        st.info('Todavía no se generó el modelo de referencia de publicación.')
        return
    try:
        bundle = load()
        evaluation_note(bundle)
        references(bundle, predict, eleccion)
    except (OSError, ValueError, KeyError) as error:
        st.error(f'No se pudo generar la referencia: {error}')
