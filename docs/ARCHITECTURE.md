# Architecture

Estructura de Lüga y decisiones de arquitectura de la revisión de largo plazo. El detalle técnico de cada pieza (stack, base, Make, Apify) está en [arquitectura.md](arquitectura.md); este archivo registra la regla de dependencias, lo que la viola y lo que se decidió.

## System Context

Lüga compara barrios de CABA con precios de publicación y delitos registrados, guarda búsquedas y avisa por correo cuando aparece un aviso nuevo que encaja. Piezas:

- **Web** (FastAPI en Vercel): `vercel_app` → `api` → `servidor/` y `servidor/rutas/`. Lee las bases SQLite copiadas a `/tmp`.
- **Alertas**: la web manda el alta a Make; Make la guarda en la planilla; cada 48 h el escenario de alertas corre el Actor de Apify (`actor_main` → `actor_alertas`), que pide a la web la comparación de los avisos nuevos con sus parecidos (`POST /api/comparar`) y devuelve las alertas en su dataset; Make manda el correo.
- **Captura local**: `actualizar.py` captura, importa y avisa a Make.
- **Panel de Streamlit** (`app.py`, `panel/`): solo carga de datos (avisos, delitos, lote de la demo) y la referencia de precio del modelo. No compara barrios ni guarda búsquedas.

Carga: decenas de usuarios. Las cifras y los límites están en PERFORMANCE.md `## Load Reality` y `## Baselines & Budgets`.

## Layer Map & Dependency Rule

Medido el 8/12/2026 con un grafo de importaciones (`ast`) de `precio_entorno/` y `actores/`: **sin ciclos**.

| Capa | Módulos | Depende de |
|---|---|---|
| Dominio (sin red, sin framework) | `contrato`, `matching`, `importing`, `descripcion`, `alertas` | nada fuera del dominio |
| Persistencia | `store` (SQLite, biblioteca estándar) | `descripcion` |
| Proveedores | `inmobiliarias` + `robots` (scrapling), `make_webhook` (urllib), `apify_*`, `radar`, `badata_poi` (httpx) | dominio |
| Casos de uso | `actor_alertas`, `actualizar`, `servidor/{barrios,busquedas,delitos,mapa,movilidad}`, `servidor/recursos` (lo que el servidor guarda del disco) | dominio, persistencia, proveedores |
| Raíz de composición | `servidor/contexto` (Ce 10, I 0,59 desde la fase 3: depender de mucho es su trabajo) | todo lo anterior |
| Entrega | `actor_main` (SDK de Apify), `servidor/aplicacion` y `rutas/` (FastAPI), `vercel_app`, `panel/` (Streamlit) | casos de uso |

Los más estables (Ca alto, Ce bajo): `importing` (Ca 23, I 0,04), `store` (Ca 9, I 0,10), `contrato`, `matching` y `alertas` (Ce 0). Es la dirección correcta: lo que más se usa es lo que menos depende.

**Puntaje (clean-architecture): 7/10.** Se cumplen 4 de las 7 preguntas del diagnóstico: el dominio se prueba sin red ni framework, el grafo no tiene ciclos, SQLite está en un solo módulo y las dependencias se arman en el borde (`contexto`, `vercel_app`, `actor_main`). Fallan: dependencias hacia afuera (V1), casos de uso que nombran HTTP (V3) y el framework fuera del borde (V3). Con V1 y V3 resueltas sube a 9.

**Después de la fase 3 (8/12/2026): 8/10.** V1 se aceptó como dependencia hacia un paquete estable, así que la regla de dependencias se cumple. Sigue fallando V3, que afecta dos preguntas: casos de uso que nombran HTTP y framework fuera del borde.

| # | Violación | Ubicación | Arreglo | Estado |
|---|---|---|---|---|
| V1 | El producto depende de la carpeta de un Actor | `actualizar.py` importa `actores.analytics.src.inferencia` (diferido) | Ninguno: `actores/analytics/src` es el paquete del modelo y la única fuente del artefacto (C5 exige que viva ahí). Es estable (I 0,14) y la dependencia va hacia lo estable | **Aceptada** (fase 3) |
| V2 | Dominio de las alertas dentro del cliente HTTP de Make; el Actor llevaba ese cliente en su imagen | `make_webhook.py` | `alertas.py` sin red ni proveedor; el Actor ya no copia `make_webhook` | **Hecho** (`db29f20`, `a9a1ae1`) |
| V3 | Casos de uso que lanzan `HTTPException` y declaran `Query` de FastAPI (22 líneas) | `servidor/{barrios,busquedas,contexto,delitos,mapa,movilidad}.py` | Errores propios del dominio y un solo traductor a HTTP en `aplicacion` | Anotado: baja. FastAPI no se va a cambiar; mejora el diseño, no un riesgo |
| V4 | Un módulo que conoce todo: Ce 12, I 0,63 | `servidor/contexto.py` | `servidor/recursos.py` con `Capas`, `Bases` y `Delitos`; `Contexto` queda como raíz de composición | **Hecho** (`9761f80`) |
| V5 | La web arrastra al arrancar `radar`, `radar_clasificar`, `entorno` (matplotlib) y `badata_poi` | clausura de `vercel_app` | Medir primero cuánto pesa en el arranque en frío | **Cerrada sin cambio** (fase 5): medido, el arranque en frío entra en su límite (PERFORMANCE.md, Profile Findings). **14/12:** matplotlib se carga recién al ubicar avisos (`entorno.inside`), no al arrancar: unos 0,17 s menos en local. Vercel recibe solo los 46 módulos de la clausura (`preparar_vercel.web_modules`) |
| V6 | `money` repetida con otra firma (sin moneda por defecto) | `panel/sesion.py` y `alertas.py` | Que el panel use `alertas.money` | **Hecho** (`ededbc9`) |

### Contratos entre archivos

El patrón que causó D1: dos archivos que tienen que decir lo mismo, sin una fuente única ni una prueba que los compare. Cada par tiene ahora su guarda:

| Par | Guarda | Estado |
|---|---|---|
| Dockerfile del Actor ↔ lo que importan sus módulos | `test_apify_alertas.test_the_uploaded_modules_import_alone` | Hecho (D1) |
| `input_schema.json` (`sitios`) ↔ `DEFAULT_SITES` | Sin valor por defecto en el esquema: una sola fuente | Hecho (D1) |
| Límites y valores por defecto de `input_schema.json` ↔ `parse_input` | `test_actor_alertas.test_schema_limits_and_defaults_match_the_code` | Hecho |
| Web → escenario de búsquedas → planilla → escenario de alertas → Actor → correo | `test_cadena_make` (resuelve las plantillas de los blueprints, sin red) | Hecho |
| Lo que carga la web al arrancar ↔ dependencias de Vercel | `test_vercel_app.DependenciasDeVercelTests` | Hecho |
| `.actor/requirements.txt` ↔ `requirements.txt` | `test_apify_alertas.test_shared_dependencies_have_the_same_version_…` | Hecho |
| Comparación del correo ↔ comparación de la ficha ↔ segunda opinión | Una sola fuente: el Actor y el diálogo «¿Está en línea el precio?» la piden a la web (`POST /api/comparar`, `comparables.comparar_todos`); `test_api.test_outside_listings_get_the_same_comparison_as_the_neighborhood_page` | Hecho (14/12/2026) |
| Blueprints publicados en Make ↔ `make_escenarios.py` | `salud.py` vigila que estén activos y válidos, no que sean iguales al código | Anotado: comparar en `salud.py` |

Regla para lo que venga: si un valor vive en dos archivos, o se deja una sola fuente o se agrega una prueba que los compare. Una prueba que solo mira un lado no cuenta.

## Bounded Contexts & Context Map

No se cubrió en esta pasada. Contextos visibles: mercado (avisos y comparables), entorno (delitos, transporte, servicios), búsquedas y alertas, radar editorial (separado por regla del proyecto).

## Domain Glossary (Ubiquitous Language)

No se cubrió en esta pasada.

## Data & Storage Decisions

Fases 5 y 6 (9 y 10/12/2026). Cada dato tiene una sola fuente de verdad, la que se escribe. Todo lo demás son copias o datos derivados que se pueden volver a armar desde esa fuente. Para el modelo de tablas, ver arquitectura.md §5.

| Dato | Fuente de verdad (quién escribe) | Copias y derivados | Escala hasta | Después |
|---|---|---|---|---|
| Avisos, comparables y capas | SQLite local (`data/local/real*.sqlite3`). Escriben `actualizar.py` y la importación de Streamlit | Copia de solo lectura en cada instancia de Vercel (`/tmp`, unos 60 MB), armada por `preparar_vercel.py` sin las búsquedas locales | Holgado: lecturas de 5 a 75 ms; crece con la captura, no con los usuarios | Sin cambios previstos |
| Búsquedas con alerta por correo | Hoja «Búsquedas» de Make: alta `pendiente`, confirmación `si`, baja `no` | Entrada del Actor en cada corrida (solo criterios, sin mail) | 200 activas: un resguardo propio, el mismo número en Sheets y en `actor_alertas.MAX_SEARCHES`. Sheets soporta cientos de miles de filas y leerla cuesta 1 crédito sin importar cuántas filas devuelva. `salud.py` avisa con 160 | Sheets sigue siendo la fuente. El 200 se sube al pasar a Make Core, después de confirmar cuántas filas devuelve como máximo la búsqueda de Sheets en Make. Rediseño recién con unas 1.000 búsquedas y el correo fuera de Make (PERFORMANCE.md, Capacity Model) |
| «Mis búsquedas» (en local y en la web publicada) | `localStorage` de cada navegador (`precio-entorno-busquedas`), con `desde` | Avisos que encajan: los calcula el servidor en cada pedido (`POST /api/busquedas/coincidencias`) y no se guardan | Una persona, un navegador; hasta 50 por pedido | Sin cambios previstos. En otro dispositivo no aparecen: lo dice el diálogo |
| IDs de avisos ya vistos | Almacén con nombre del Actor en Apify, uno por operación. Se escribe **después** de publicar el dataset | — | Crece con los avisos, no con las búsquedas (245 IDs el 10/12) | Recortar los vistos viejos (RELIABILITY.md) |

**Consistencia entre las piezas:**
- **Web y Make no comparten el ID de una búsqueda.** El alta con mail se escribe dos veces, en el navegador (o en SQLite) y en la hoja de Make, sin una transacción que las una. Es a propósito: quitar una alerta en la web no da de baja los correos, y la web lo dice. La baja va por el enlace de cada correo, que es lo único que conoce el ID de Make.
- **Alertas «al menos una vez».** El Actor publica antes de marcar vistos. Si un paso falla entre los dos, la alerta se repite y no se pierde. Desde la fase 6, el Actor tampoco pierde alertas cuando tarda: corta la captura a los 180 s y lo que no llegó a capturar sale en la corrida siguiente (TECH-DEBT D8).
- **La copia de Vercel no se escribe.** Antes era una copia que se escribía por instancia, sin juntar nada después (D5). Ahora la web publicada no escribe en ella.

**Transacciones y listas (cierre, 10/12/2026):**
- SQLite deja escribir de a una escritura por base. Cada escritura de `store` empieza con `BEGIN IMMEDIATE`: toma el lock de escritura al empezar, y no a mitad de la transacción, donde podría chocar con otra escritura. Las lecturas ven la última escritura confirmada.
- La lista de avisos de un barrio no se pagina. Su tamaño lo pone el catálogo (unos 700 avisos vigentes por barrio como máximo, en Palermo), no la cantidad de usuarios. Con el filtro más amplio pesa 448 KB, y 30 KB comprimida. La comparación de cada aviso se guarda en `Bases` hasta que se renueva la vigencia.

## Decision Log

| Date | Decision | Why | Alternatives rejected |
|---|---|---|---|
| 2026-12-08 | En esta pasada se arreglan los contratos entre archivos y el dominio de las alertas; V1, V3, V4, V5 y V6 quedan anotadas | El dolor declarado son las fallas de Apify y Make, y D1 vino de archivos desfasados | Pasar `servidor/` a errores propios ahora: mejora el diseño sin bajar un riesgo real |
| 2026-12-08 | El dominio de las alertas pasa a `alertas.py`, sin urllib | El Actor no necesita hablar con Make: devuelve un dataset | Dejarlo en `make_webhook` y copiarlo igual en la imagen |
| 2026-12-08 | Ningún proveedor se envuelve detrás de una interfaz propia en esta pasada | Make, Apify y scrapling ya están en un módulo cada uno; una interfaz no agrega nada con un solo uso | Un puerto `Notificador` para Make |
| 2026-12-08 | Un valor que vive en dos archivos tiene una sola fuente o una prueba que compara los dos lados | Es la causa raíz de D1 | Revisarlo a mano en cada PR |
| 2026-12-08 | `Contexto` se parte en tres recursos (`Capas`, `Bases`, `Delitos`) en `servidor/recursos.py` | Una caché compartida cuyas claves leían otros módulos; cada recurso tiene su propia regla de renovación | Dejarlo entero y solo documentarlo |
| 2026-12-10 | En la web publicada, «mis búsquedas» se guarda en el navegador y el servidor solo calcula los avisos que encajan | Una instancia de Vercel la comparten todos los visitantes: cualquiera veía y podía borrar las búsquedas de otros, y la lista se vaciaba al reciclarse (D5) | Una base gratis externa (Turso, Supabase o Neon): suma otra cuenta, otra credencial y otro punto de integración, y obliga a identificar a cada persona |
| 2026-12-10 | La hoja «Búsquedas» de Make sigue siendo la fuente de las alertas por correo. El tope de 200 se sube con Make Core | El almacén no es el cuello de botella: los créditos y los correos llegan antes | Pasar ya a una base: no resuelve un límite real y suma un proveedor |
| 2026-12-10 | El Actor de alertas tiene un plazo de captura de 180 s; la línea de base no tiene plazo | Make deja de esperar a los 300 s y las alertas de esa corrida se perdían (D8). Con el plazo se demoran una corrida | Un acuse de Make (+1 crédito por corrida y un cambio de escenario); correr el Actor sin esperarlo (necesita un tercer escenario activo y Make Free permite 2) |
| 2026-12-10 | La lista de avisos de un barrio se optimiza y no se pagina. La comparación de cada aviso se guarda en `Bases` hasta que cambia la base | No depende del filtro del pedido, y `Bases` ya sabe cuándo cambia la base. Con el filtro más amplio de Palermo, la ruta pasaba el límite de 0,5 s | Paginar la API y la interfaz; aceptarlo y solo documentarlo |
| 2026-12-09 | Capacidad: se vigila con alarmas al 80 % de cada tope y no se rediseña antes de tener usuarios | El primer tope (Make Free) llega con unas 30 búsquedas y hoy hay 2; el rediseño para 1.000 cambia Make, Sheets y el correo | Preparar ahora el envío de correos en un solo paso, sin activarlo |
| 2026-12-09 | El tope de 200 búsquedas tiene una sola fuente: `actor_alertas.MAX_SEARCHES`, que usa también el blueprint de Make | Era el mismo número escrito en dos archivos (el patrón de D1), y pasarlo en uno solo dejaba búsquedas sin alertas en silencio | Una prueba que compare los dos números |
| 2026-12-14 | Una alerta puede seguir hasta 5 barrios en el mismo campo `barrio` («Almagro, Caballito»; `alertas.official_neighborhoods`). La web ofrece sumar los barrios en comparación y los parecidos | Quien busca casi nunca mira un solo barrio. El Actor captura por sitio y operación, no por barrio: más barrios no cuestan más en Apify. La planilla, los escenarios de Make y el correo ya tratan el barrio como texto y no cambian | Una columna o una tabla de barrios por búsqueda: obliga a cambiar la planilla y los dos escenarios de Make. Alertas por zona dibujada: la zona es privada y queda en el navegador, y el Actor tendría que recibir y cruzar polígonos |
| 2026-12-14 | La interfaz pasa de un `web/app.js` de 4.480 líneas a 21 módulos ES nativos en `web/js/` (mapa, ficha, lista, alertas, eventos, estado…), sin paso de build. `main.js` entra por `estado.js` y después por `inicio.js`. El servidor versiona la carpeta entera en la ruta (`/v/<hash>/js/…`): los `import` relativos heredan la versión, todo se guarda como inmutable (también en la CDN de Vercel) e `index.html` suma un `modulepreload` por módulo para pedirlos juntos. Las pruebas de JS arman un solo script en el orden de evaluación del navegador (`tests/ayudas/web_app.cjs`), y `test_web_modulos.cjs` controla que todo se enlace y se cargue sin errores y que ningún módulo reasigne un import | Un archivo de 4.480 líneas con un estado global encarecía cada cambio y mezclaba en un mismo diff partes que no tienen que ver (auditoría H3.4). Con módulos, cada archivo dice de qué depende | Un empaquetador (esbuild, Vite): suma un paso de build y dependencias de Node al despliegue, que hoy no tiene. Versionar cada módulo con `?v=`: los `import` relativos no llevan la consulta y una página podía mezclar versiones. Un import map con las versiones: es un script en línea más para la CSP |
| 2026-12-14 | El correo de alerta dice si cada aviso está más bajo, en línea o más alto que sus parecidos. El Actor se lo pide a la web publicada (`POST /api/comparar`) y, si la web no responde, el correo sale sin ese dato | Es el «momento de confianza» de la estrategia, y la web ya tiene el catálogo vigente y la misma comparación que la ficha: correo y web dicen lo mismo | Empaquetar en el Actor una referencia de parecidos: para dar lo mismo que la ficha tenía que llevar precio y superficie de cada aviso (publicar el catálogo en Git), y `comparables` en la imagen suma funciones que el Actor no usa (PatternTree C8). Una referencia por barrio y ambientes: el correo y la ficha podían contradecirse |
| 2026-12-14 | Las alertas dejan la espera sincrónica: Make lanza el Actor sin esperarlo y un webhook de Apify devuelve el resultado a una ruta nueva (`corrida`) del escenario de búsquedas, que registra la corrida y manda los correos. El aviso lleva una clave derivada de MAKE_API_TOKEN | Cierra D8 por diseño: no queda corte de 300 s que pierda alertas. Make sigue en el flujo (AGENTS.md) y siguen siendo dos escenarios activos, el tope de Make Free. No hace falta reconstruir el Actor | Unos 2 créditos más por corrida. Si el webhook falta o falla, el Actor corre y no sale ningún correo: `salud.py` lo vigila |
| 2026-12-14 | Vercel empaqueta solo los módulos que alcanza la web desde `vercel_app`, calculados siguiendo las importaciones (46 de 80). Los análisis del capstone no se mueven de carpeta | Los análisis (EDA, ANOVA, auditorías), Make, Apify y Streamlit dejan de viajar a producción sin cambiar sus comandos (`python -m precio_entorno.eda_avisos`…), los módulos compartidos con el Actor ni lo que mide PatternTree. Una prueba arranca la web con solo esos módulos | Un módulo que se carga por nombre en texto (`importlib`) no aparece en la clausura: la prueba de arranque lo detectaría |
| 2026-12-14 | Streamlit queda solo para cargar datos: se quitan sus secciones de comparación, mapa (`mapa.py`, pydeck), contexto de delitos y búsquedas. La referencia de precio del modelo sigue ahí, con su propio selector de barrio y las métricas de la CV anidada. El lote de la demo se importa con la hora como fecha de captura | Con las búsquedas en el navegador, Streamlit ya no podía mostrar alertas, y comparar barrios lo hace la web. Sin la fecha, la web no contaba el lote como nuevo y «Mis alertas» quedaba vacía | Una persona que solo tenga Streamlit no puede ver alertas: tiene que abrir la web |
| 2026-12-14 | «Mis búsquedas» se guardan siempre en el navegador, también en local: se quitan `GET /api/busquedas`, `DELETE /api/busquedas/{id}` y el modo `busquedas_en_navegador`. `POST /api/busquedas` solo valida y manda a Make el alta con mail | Dos caminos para lo mismo: la web local se comportaba distinto de la publicada, y cada cambio había que probarlo dos veces | Guardar también en el servidor en local: es justo la rama que se quería sacar. Las tablas `searches` y `alerts` de SQLite siguen para `actualizar.py` y Streamlit |
| 2026-12-08 | V1 se acepta: el producto importa la inferencia desde `actores/analytics/src` | Es la única fuente del modelo, el artefacto tiene que vivir ahí (C5) y el módulo es estable | Mover la inferencia al paquete: arriesga C5 y la nota 8/8 del Actor de analytics |
