# Tarjetas de los modelos y de los datos

Cada modelo que alimenta a Lüga tiene una tarjeta, al estilo de las *model cards* (Mitchell et al., 2019): qué es,
para qué sirve y para qué no, con qué datos, cuánto acierta con su IC, cómo cubre su rango, qué limitaciones tiene y
cómo se reproduce. La tarjeta de los datos sigue las *datasheets for datasets* (Gebru et al., 2021).

| Tarjeta | Qué cubre |
| --- | --- |
| [Modelo de venta](modelo-venta.md) | Precio de publicación esperado en USD/m², rango P10–P90 y alerta conformal |
| [Modelo de alquiler](modelo-alquiler.md) | Lo mismo en ARS/m² por mes, con la conversión de los avisos en dólares |
| [Emparejador de duplicados](emparejador.md) | Qué avisos son el mismo inmueble, con precisión y recall medidos |
| [Índice por barrio](indice-barrios.md) | La misma unidad estándar puesta en cada barrio, con IC y contracción hacia la media |
| [Datos](datos.md) | Fuentes, período, calidad por fuente, sesgos conocidos y reglas de exclusión |

Las cifras salen de los informes del entrenamiento y la evaluación: después de cada reentrenamiento se regeneran con

```powershell
python -m entrenamiento.tarjetas
```

y el [notebook de reproducción](../../notebooks/reproduccion.ipynb) comprueba que coincidan con las que se obtienen al
rehacer todo desde las bases. Ninguna tarjeta muestra ids, coordenadas ni contactos de avisos.
