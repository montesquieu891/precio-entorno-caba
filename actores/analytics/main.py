"""Entrada del Actor «precio-entorno-analytics»: get_input → etapas → push_data.

Este archivo solo orquesta: lee la entrada con el SDK, llama a la etapa pedida (`src/etapas.py`) y
publica lo que devuelve. El Actor no entrena, no descarga nada y no crea el modelo: lo lee ya hecho
de su carpeta (`src/modelo/`), junto con el resumen de delitos por barrio (`src/referencias/`).

Make lo llama con `run-sync`, que devuelve el registro OUTPUT:

- `operacion: "etl"`: avisos crudos (base64) → OUTPUT con el CSV limpio.
- `operacion: "eda"`: CSV limpio → OUTPUT con el cuerpo de las seis pestañas de Google Sheets.
- `operacion: "inferencia"`: CSV limpio → OUTPUT con la pestaña `predicciones`.

Si algo falla, la corrida termina en FAILED y `run-sync` responde con error: Make corta el flujo.
"""

import asyncio

from apify import Actor

from src import entrada, etapas

PIPELINE_STORE = 'precio-entorno-pipeline'


async def main():
    async with Actor:
        operation, content, filename = entrada.read_input(await Actor.get_input() or {})
        pipeline = await Actor.open_key_value_store(name=PIPELINE_STORE)
        result = etapas.run(operation, content, filename, await pipeline.get_value('reporte_etl'))
        for key, value in result['pipeline'].items():
            await pipeline.set_value(key, value)
        for key, (value, content_type) in result['registros'].items():
            await Actor.set_value(key, value, content_type=content_type)
        await Actor.push_data(result['dataset'])
        await Actor.set_status_message(result['estado'])


if __name__ == '__main__':
    asyncio.run(main())
