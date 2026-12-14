"""Referencia de precio publicado de venta (USD/m²) con el modelo ya entrenado del Actor de analytics."""

import pandas as pd
import streamlit as st


def miles(value):
    """Número entero con punto de miles, como se escribe en la Argentina."""
    return f'{value:,.0f}'.replace(',', '.')


def evaluation_note(bundle):
    """Métricas del modelo publicado: validación cruzada anidada y, si la hay, la prueba hacia adelante."""
    evaluation = bundle['report']
    c1, c2, c3 = st.columns(3)
    c1.metric('MAE en validación cruzada (USD/m²)', miles(evaluation['mae_procedimiento_cv']))
    c2.metric('MAE de referencia (USD/m²)', miles(evaluation['mae_referencia_cv']))
    c3.metric('Dentro de ±20 %', f"{evaluation['dentro_20_pct_cv'] * 100:.1f} %".replace('.', ','))
    st.caption(f"Modelo {bundle['version']} · {evaluation['protocolo']} · {miles(evaluation['avisos_ajuste'])} avisos · "
               f"Entrenado {evaluation['fecha_utc'][:10]}.")
    adelante = (evaluation.get('hacia_adelante') or {}).get('procedimiento')
    if adelante:
        st.caption(f"Prueba hacia adelante desde el {evaluation['hacia_adelante']['corte']}: MAE "
                   f"{miles(adelante['mae'])} USD/m² en {miles(adelante['n'])} avisos.")


def references(bundle, predict, listings, neighborhood):
    """Referencias para los avisos en USD del barrio elegido, con descarga."""
    candidates = [r for r in listings if r['neighborhood'] == neighborhood]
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


def mostrar(sesion):
    """Solo con datos reales de venta: el modelo se entrenó con avisos de venta en USD."""
    if sesion.demo or sesion.operation != 'venta':
        return
    from actores.analytics.src.inferencia import MODELO, load, predict

    st.subheader('Referencia de precio publicado')
    if not MODELO.exists():
        st.info('Todavía no se generó el modelo de referencia de publicación.')
        return
    listings = [r for r in sesion.store.listings() if r.get('currency') == 'USD']
    neighborhood = st.selectbox('Barrio', sorted({r['neighborhood'] for r in listings}), key='referencia-barrio')
    try:
        bundle = load()
        evaluation_note(bundle)
        references(bundle, predict, listings, neighborhood)
    except (OSError, ValueError, KeyError) as error:
        st.error(f'No se pudo generar la referencia: {error}')
