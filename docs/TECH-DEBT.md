# Technical Debt

Cola única de deuda técnica de Lüga para los recorridos sobre el código. Lo mantiene [ARCHITECTURE-OPTIMIZATION-PLAN.md](ARCHITECTURE-OPTIMIZATION-PLAN.md). Para el registro anterior (A1…, S1…, T1…), ver `docs/auditoria-integral.md` §5. Acá se suma lo nuevo y no se repite lo que ya está ahí.

## Debt Ledger

| Item | Location | Type | Risk | Effort | Priority | Status |
|---|---|---|---|---|---|---|
| **D1.** El flujo de alertas no funciona: el escenario «Alertas con Apify» (6964616) está inactivo, falló en 11 de 15 ejecuciones (9 por `validateInputJSON`, 2 por token inválido) y el Actor de alertas no corre desde el 9/11 | Make, escenario 6964616; cuenta 4 de Apify; `make_escenarios.alerts_blueprint` | Operación / integración | Alto: es la promesa del producto | M | 1 | **Resuelto el 8/12/2026.** Ver «D1: causas y arreglo» abajo. |
| **D2.** La ejecución real de los escenarios de Make no tiene pruebas: solo se prueba el blueprint generado | `make_escenarios.py`, `tests/test_make_escenarios.py` | Red de seguridad | Alto | M | 1 | **En parte.** Desde el 8/12 hay pruebas para las tres fallas que aparecieron: la imagen del Actor se importa sola, la entrada que llega de Make es válida y una corrida sin avisos no manda correo. Sigue sin probarse la ejecución real en Make (conexiones, filtros de Sheets): la cubre el chequeo de salud, que avisa si el escenario queda inválido o apagado. |
| **D3.** RE/MAX responde 403 en todas las capturas desde el 23/11: las corridas quedan `parcial` | `inmobiliarias.py`, adaptador `remax` | Integración | Medio: falta una fuente de las cuatro | S–M | 2 | **Mitigado el 7/12/2026** (`cefabf3`): RE/MAX salió de `DEFAULT_SITES` y las corridas programadas ya no quedan `parcial` por su 403. El lector sigue con `--sitios remax`. Ver auditoría, «RE/MAX, H1.2 y H1.8» |
| **D4.** El producto da 5/8 en PatternTree: C2 (202 datos fijos o archivos intermedios), C3 (23 funciones de la web, hoy en `web/js/`; `renderLeyenda` es O(n³)) y C4 (`.fit` fuera del Actor). La entrega da 8/8. | `web/app.js`, herramientas y análisis en `precio_entorno/` | Estructura | Bajo para la nota; medio para el mantenimiento | L | 3 | Aceptado como deuda, decisión de la entrevista. Las fases 2 a 4 y el cierre no cambiaron el puntaje: C3 sigue en 23 funciones. |
| **D5.** Una búsqueda guardada en Vercel vive solo mientras dure la instancia: se copia a `/tmp` y se pierde al reciclarse. El correo no depende de eso porque va por Make. | `vercel_app.writable_bases` | Diseño / datos | Medio con usuarios reales: la lista «mis búsquedas» se vacía. En la fase 6 apareció además un problema de privacidad: la tabla la compartían todos los visitantes de la instancia, y el paquete llevaba las búsquedas de quien despliega | M | 2 | **Resuelto en la fase 6 (10/12/2026):** en la web publicada cada navegador guarda sus búsquedas y el servidor solo calcula los avisos que encajan; el paquete ya no lleva las búsquedas locales. En producción desde el despliegue del 10/12/2026, verificado en vivo: `GET /api/busquedas` responde 404 y las coincidencias se calculan sin guardar nada. Desde el 14/12/2026 la web local hace lo mismo: el servidor ya no guarda búsquedas en ningún caso |
| **D6.** La duración y el costo del Actor de alertas no tienen alerta automática: se miden a mano con la API de Apify | `salud.py`; PERFORMANCE.md | Observabilidad | Bajo: el costo es fijo (USD 0,002 a 0,006 por corrida) y no crece con las búsquedas | S | 3 | **Duración resuelta en la fase 5 (9/12/2026):** `salud.py` avisaba si la última ejecución en Make pasaba 240 s. Desde el 14/12 Make no espera la corrida y esa alarma no aplica: el plazo de captura de 180 s acota la duración. El costo sigue manual. |
| **D8.** Una corrida de alertas que pasa los 300 s pierde sus alertas: Apify corta la espera sincrónica de Make, el Actor termina igual y marca los avisos como vistos, y Make nunca lee el dataset | `make_escenarios.alerts_blueprint` (`runSync`); `actor_main.publish` | Diseño / integración | Medio: hoy una corrida normal tarda 76 s; una de línea base, 211 s; en noviembre una llegó a 572 s | M | 2 | **Resuelto en el código en la fase 6 (10/12/2026):** el Actor corta la captura a los 180 s (`CAPTURE_BUDGET_S`) y los avisos del sitio que no llegó salen en la corrida siguiente. La línea de base no tiene plazo: no alerta, y cortarla haría pasar avisos viejos por nuevos. En vigor desde el build 0.1.9 (10/12/2026). Falta ver un corte real en producción. La primera corrida programada con el build nuevo, la del 10/12 17:58 UTC, la verifica una tarea programada. **Resuelto por diseño el 14/12/2026 (en el código; falta publicarlo en Make y Apify):** Make lanza el Actor sin esperarlo (`runSync: false`) y el resultado vuelve por un webhook de Apify a la ruta `corrida` del escenario de búsquedas, firmado con una clave. Ya no hay corte de 300 s; la alarma de 240 s se reemplaza por una que revisa el webhook y su última entrega. |
| **D7.** `run_pilot.apify_tokens` todavía lee el `.env` por su cuenta | `run_pilot.py` | Conocimiento duplicado | Bajo: es otro formato (varias cuentas, líneas `apify_api_` sueltas) y no corre en Actions | S | 3 | Anotado en la fase 8. El resto usa `ajustes.variable`. |

### D1: causas y arreglo (8/12/2026)

El escenario no tenía una sola falla. Tenía una cadena: cada arreglo destapaba la siguiente.

1. **Token vencido en la conexión de Make** «Apify cuenta 4» (12235451): de ahí salieron los errores del 19/11 y del 7/12. El token del `.env` funcionaba, pero Make guarda su propia copia del token. El usuario la reemplazó a mano. Después de guardarla, Make muestra `masked-api-token`, y eso es normal.
2. **La imagen del Actor no tenía `contrato.py`.** Desde el PR #57, `importing` lo importa y el Dockerfile no lo copiaba. El build 0.1.6 falló al arrancar. Arreglado en `3b07b75`, con una prueba que importa solo los archivos que se suben.
3. **El esquema de entrada ponía RE/MAX por defecto.** `cefabf3` lo sacó de `DEFAULT_SITES`, pero no de `input_schema.json`, y el Actor rechazaba toda corrida de Make. Arreglado en `ed4118c`, con una prueba que arma la entrada como llega en producción.
4. **Correo sin destinatario en una corrida sin avisos.** Con el dataset vacío, el módulo de Apify igual entrega un paquete. Arreglado en `e81996c` con los filtros «Hay avisos» y «Con mail», aplicado con `make_escenarios actualizar-alertas`.

Los errores de `validateInputJSON` (11 al 15/11) ya estaban resueltos desde `919c8dc` (15/11).

**Lección:**
- Las fallas 2 y 3 son la misma: dos archivos que deberían decir lo mismo (Dockerfile e imports, esquema y `DEFAULT_SITES`) se separaron sin que ninguna prueba lo notara. Es el tipo de hallazgo de la fase 2.
- La falla 4 es un camino que nunca se había ejecutado: una corrida con búsquedas activas y sin avisos nuevos.

**Estado después del arreglo:**
- escenario activo, cada 48 h; próxima corrida el 10/12/2026;
- Actor en el build 0.1.8;
- la línea de base de vistos se reinició; hay respaldo en `data/local/apify-vistos-respaldo-20261208.json`;
- corrida de verificación con Make en SUCCESS y Apify en SUCCEEDED, USD 0,0013, sin correos.

## Smell Inventory

Fase 3 (software-design-philosophy, 8/12/2026): puntaje 7,5/10 al entrar y 9/10 al salir. Fallaban dos preguntas. Contexto no se podía describir en una oración. Y no se podía cambiar una implementación sin tocar a quien la llama: las monedas estaban repetidas y `mapa.py` leía la versión interna de las capas. Para llegar a 10 faltan la validación HTTP en dos capas (V3) y las monedas que repite `preferencias.py`.

| Smell | Location | Refactoring | Status |
|---|---|---|---|
| Fuga de información: qué monedas acepta cada operación, escrito a mano en varios lugares | `contrato.py`, `servidor/contexto.py`, `web/app.js` (`PRESUPUESTO`), `salud.py` (`OPERATIONS`) | El servidor y la salud lo derivan del contrato; `test_reglas_compartidas` compara la web | hecho (`fb37f30`) |
| Función duplicada con otra firma | `money` en `panel/sesion.py` y `alertas.py` | El panel usa `alertas.money` | hecho (`ededbc9`) |
| Módulo que no se describe en una oración; una caché compartida cuyas claves se usaban desde afuera (`mapa.py` leía `'stamp'`; `delitos.py` y `seguridad.py` escribían las suyas) | `servidor/contexto.py` | `servidor/recursos.py` con `Capas`, `Bases` y `Delitos`, cada una con su regla de renovación; `Contexto` queda como raíz de composición (172 → 81 líneas) | hecho (`9761f80`) |
| Método que solo reenvía | `Contexto.listings` | Eliminado; se usa `ctx.bases.freshness(...)['avisos']` | hecho (`9761f80`) |
| Validación HTTP en dos capas | `rutas/` declara `Query`, pero también lo hacen `servidor/barrios.filtro` y `servidor/movilidad.cerca`, y la lógica lanza `HTTPException` | Es V3 (ARCHITECTURE.md): errores propios y un solo traductor | anotado, baja |
| Monedas repetidas en el intérprete de preferencias | `preferencias.py:102` (`'moneda': ('USD', 'ARS')`) | Derivar de `contexto.CURRENCIES` | anotado, baja |
| Constante repetida | `CATALOG` en `validacion_temporal.py` e `inmobiliarias.py` | Importarla sumaría scrapling a un script de entrenamiento | aceptado |

Fase 4 (refactoring-patterns, 8/12/2026): puntaje 7/10 al entrar y 8/10 al salir. Antes de empezar la suite estaba en verde, cada cambio tenía un smell con nombre, había un commit por transformación y no quedaban duplicados ni bucles anidados en Python. Faltan funciones cortas en la web (`conectarEventos`, `prepararMapa`, `renderFicha`) y las listas largas de parámetros.

| Smell | Location | Refactoring | Status |
|---|---|---|---|
| Long Method | `actor_alertas.run` (46 líneas) | Extract Method: `_capture_operation` (46 → 28) | hecho (`22109f6`) |
| Long Method con un try dentro de otro | `actualizar.update` (41 líneas) | Extract Method: `_infer`, `_send_to_make`, `_append_history` (41 → 19) | hecho (`40ee15a`) |
| Long Function y cadena if/else por tipo (el O(n³) de PatternTree) | `web/app.js` `renderLeyenda` (~146 líneas) | Decompose Conditional (`leyendaBarrios`, `leyendaAvisos`, `leyendaCapa`) y Replace Conditional with lookup (`ITEMS_LEYENDA`) | hecho (`249dffb`) |
| Long Parameter List | `actualizar.update` (12 parámetros) | Introduce Parameter Object | anotado, baja: lo llaman la CLI y las pruebas |
| Data Clump `(modo, operacion)` | todas las funciones de `servidor/` | Introduce Parameter Object | anotado, baja |
| Long Function | `web/js/`: `conectarEventos` (`eventos.js`), `prepararMapa` (`mapa.js`), `renderFicha` (`ficha.js`) | Extract Function, con un golden master antes, como en `renderLeyenda` | anotado, media |
| Bucles anidados (C3 del producto) | 22 funciones de la web (`web/js/`) | Aplanar con funciones o mapas | anotado: deuda decidida en la entrevista |
| Ramas que parecen inalcanzables | `ITEMS_LEYENDA`: el texto «sin cargar» o «ninguna» de cada capa (una capa vacía ya sale antes en `leyendaCapa`) | Remove Dead Code, como cambio de comportamiento aparte | anotado, baja |

Fase 8 (pragmatic-programmer, 9/12/2026): 5/7 al entrar y 6/7 al salir. Fallaba «cada regla en un solo lugar». Sigue sin aplicar la pregunta del aprendizaje semanal.

| Smell | Location | Refactoring | Status |
|---|---|---|---|
| Conocimiento duplicado que ya se había separado: el formato del `.env` en tres lectores, y el de Make no miraba el entorno (bloqueaba `salud.py` en Actions) | `lugares.py`, `make_webhook.py`, `make_escenarios.py` | Una sola lectura en `ajustes.py`, con el entorno primero | hecho (`33a6d5b`) |
| Constante repetida | El ID del Actor de alertas en `apify_alertas.py` y en `make_escenarios.py` | `make_escenarios` importa `ACTOR_ID` | hecho (`7bec1a6`) |
| Valor derivado escrito a mano | Las 72 h de `salud.py` frente a la frecuencia de 48 h de Make | `EVERY_TWO_DAYS` más `ALERT_GRACE_HOURS` | hecho (`7bec1a6`) |
| Dos fuentes del mismo escenario sin comparación | El blueprint publicado en Make y el que genera `make_escenarios.py` | `drift()` y `salud.check_blueprints`, todos los días | hecho (`5f38fe8`) |
| Lector propio del `.env` con otro formato | `run_pilot.apify_tokens` | — | anotado (D7) |

## Sprout / Wrap Register

Sin entradas. La fase 1 solo agregó pruebas y no tocó código de producción.

## Debt Budget & Broken-Windows Policy

Decidido en la fase 8 (9/12/2026):
- Cada PR arregla lo chico (esfuerzo S) que encuentra roto en lo que toca. Lo que no es chico entra al Debt Ledger con riesgo y prioridad, en el mismo PR.
- Ningún TODO en el código sin su fila en el ledger. Al 9/12 no hay ninguno.
- Al cerrar cada fase del recorrido se revisa la cola: se cierra lo resuelto y se reordena lo demás.
- Un aviso de `salud.yml` o de `sonda.yml` se atiende antes que la deuda nueva: o se arregla, o entra al ledger con la causa.

## Adopted Conventions

- Las pruebas de caracterización fijan lo que el código hace hoy. Si se encuentra un error, se fija tal como está, se anota acá y se corrige en un cambio aparte (decisión del 8/12/2026).
- Cada caché vive en la clase que sabe cuándo deja de valer. Ningún módulo lee ni escribe claves de caché de otro (fase 3).
- Una regla de negocio tiene su fuente en `contrato.py`. El resto la deriva o, si no puede importarla (la web), una prueba la compara (fase 3).
- Una función que solo reenvía sus argumentos se elimina, salvo en `servidor/rutas/`, donde declara el contrato HTTP (fase 3).
- El comentario de interfaz de un módulo dice qué esconde y cuándo se renueva lo que guarda (fase 3).
- La configuración se lee solo con `ajustes.variable`: primero el entorno, después el `.env`. Así el mismo código corre en la PC y en GitHub Actions (fase 8).
- Un límite de rendimiento vive en el código que lo controla (`sonda.py`, `salud.py`), y PERFORMANCE.md lo cita (fase 8).
- Lo que está publicado en Make sale de `make_escenarios.py`: no se edita a mano en Make. `salud.py` lo compara todos los días (fase 8).
