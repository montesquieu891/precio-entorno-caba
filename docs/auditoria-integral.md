# Auditoría integral de Lüga · 7 de diciembre de 2026

## Contexto y entrega

Auditoría técnica y de producto crítica, sin validar por defecto lo que ya existe. No cambia código: el roadmap queda para ejecutarlo por iniciativas, cada una en su PR.

**Método.** Se leyeron el paquete `precio_entorno/` (12.130 líneas con `app.py`), `servidor/`, `web/`, `tests/`, `scripts/`, `.actor/`, `docs/` y `reports/`. Las bases reales se consultaron en solo lectura y se corrió la suite completa. Marcas usadas:
- **[C]** comprobado en código, datos o ejecución;
- **[R]** riesgo potencial, deducido de algo comprobado;
- **[I]** requiere investigación (dato que no está en el repo).

**Foto actual [C]**

| Indicador | Valor |
| --- | --- |
| Pruebas | 319 de Python, que pasan en 57 s, más 49 de JS (`node:test`) |
| Integración continua | No hay `.github/` |
| Historial | 145 commits, el último PR integrado es el #51 |
| Interfaz | `web/app.js`, un solo archivo de 3.706 líneas, sin framework |
| Servidor | FastAPI de 48 líneas más `servidor/` (975) |
| Base de venta (`real.sqlite3`) | 5.724 avisos, **todos `activo`** |
| Base de alquiler (`real-alquiler.sqlite3`) | 5.309 activos, 18 de baja |
| `data/` local | 628 MB, solo en OneDrive |

---

## 1. Diagnóstico del estado actual

### 1.1 Arquitectura y separación de responsabilidades

**A1. No hay una fuente única de verdad para búsquedas, alertas y avisos [C].** Conviven tres circuitos que no comparten estado:

| Circuito | Dónde vive la búsqueda | Dónde vive «ya avisado» | Sale un correo |
| --- | --- | --- | --- |
| `actualizar.py` (tarea de Windows) | SQLite local `searches` | SQLite `alerts` (7 en venta, 14 en alquiler) | No. Su escenario de Make está inactivo desde el 9/11 (`docs/arquitectura.md` §8.1) |
| Actor `precio-entorno-alertas` + Make | Google Sheets «Busquedas» | Almacén de Apify `precio-entorno-vistos` | Sí: es el único circuito real |
| Web (`POST /api/busquedas`) | SQLite en `/tmp` de la instancia de Vercel (`vercel_app.py:30-37`) más el alta en Make | — | Lo resuelve el circuito anterior |

- **Diagnóstico:** el producto real es Make + Sheets + Actor. La SQLite local y la de la web hacen de sombra. Dar de baja una alerta en la web no da de baja el correo (`servidor/busquedas.py:60`). «Mis alertas» en producción muestra lo que haya en el `/tmp` de esa instancia, no lo que existe de verdad.
- **Por qué es una debilidad:** cualquier funcionalidad por persona (cuentas, cobro, alertas con necesidades) se tendría que construir sobre tres estados que no coinciden.

**A2. La producción es una foto que se publica a mano [C].** `scripts/preparar_vercel.py --desplegar` empaqueta las bases y los CSV (unos 81 MB). Integrar a `main` no despliega. La frescura de los avisos en la web depende de que alguien corra el despliegue. [I] No hay registro en el repo de la fecha del último despliegue ni de qué datos lleva.

**A3. El paquete mezcla producto, ETL, análisis del capstone y código de una sola vez [C].**
- Análisis del capstone: `eda_colab`, `anova_barrios`, `auditoria_estadistica`, `benchmark_inmobiliario`, `etl_reporte` y `eda_avisos`.
- Código de una sola vez: `run_pilot` (piloto de un actor viejo), `apify_export` y `ecomscrape_export` (actor rechazado).
- Aun así, `run_pilot.apify_token(s)` es la dependencia que usan para leer los tokens `zonaprop_apify`, `osm_apify`, `apify_analytics` y `make_pipeline`.
- `zonaprop_apify` importa `BASES` de `actualizar`.
- Lo bueno: el commit `e9e44fa` dejó `api.py` como cáscara y separó las rutas, y `importing.py` concentra el contrato de datos.

**A4. Hay dos interfaces que calculan lo mismo [C].** `matching.compare_neighborhoods` (Streamlit) y `servidor/barrios.neighborhoods` hacen el mismo cálculo. Además, `app.py` reimplementa `bases.open_store`.

### 1.2 Datos, persistencia y flujo

**D1. La vigencia está rota en la práctica [C]. Es el hallazgo de producto más grave.**
- `scripts/actualizar.cmd` nunca pasa `--barrido-completo`, y las capturas son incrementales (los 200 avisos más recientes por sitio). Así, `apply_sweep` (`store.py:210-251`) no corre nunca en venta.
- Avisos `activo` que no se vieron desde antes del 23/11:

| Operación | Sin ver hace 14 días o más | Sobre el total activo |
| --- | ---: | ---: |
| Venta | 4.126 | 5.724 (72 %) |
| Alquiler | 3.688 | 5.309 (69 %) |

- Desglose de venta, entre los avisos activos:
  - RE/MAX: los 917 sin ver desde el 15/11, porque responde 403 desde el 17/11.
  - Clarín: los 18 sin ver desde el 8/11.
  - Zonaprop: 2.233 de 3.358.
- **Matiz:** «no visto» no prueba que el aviso esté dado de baja. La captura incremental no vuelve a leer los avisos viejos. Justamente por eso el sistema **no tiene ninguna señal confiable de vigencia**.
- **Consecuencias:** medianas por barrio, «frente a parecidos» y conteos calculados sobre un stock que puede estar vendido, y la persona contacta avisos muertos.

**D2. Las migraciones son ad hoc [C].** Corren en cada `Store.__init__`: `PRAGMA table_info`, `ALTER TABLE` y la reconstrucción de `searches` (`store.py:70-109`). No hay `schema_version`.

**D3. La misma lógica está implementada varias veces [C]:**
- La clave de «posible duplicado», 5 veces: `modelo.duplicate_groups`, `validacion_temporal.property_key`, `analytics/ETL.py:126`, `inmobiliarias.possible_duplicates` y `comparables._clave` (esta última sin el barrio).
- Las distancias planas, con constantes distintas: 110.574 m por grado en `modelo` y 111.320 en `cercania`.
- 3 o 4 lectores de `.env` hechos a mano.
- 2 clientes HTTP de Apify.
- El tope de USD 5 definido en 4 módulos.
- `CURRENCIES` y `OFFICIAL` duplicados.

**D4. Concurrencia en SQLite [C/R].**
- Sin modo WAL. La firma `-wal` de `contexto.py:89` nunca sirve.
- No hay `busy_timeout` explícito.
- No hay candado contra dos `actualizar` simultáneos.
- [I] La tarea «Actualizar avisos» se creó a mano y no se sabe si permite instancias superpuestas. La del radar sí lo controla con `IgnoreNew`.

**D5. Sin respaldo ni recuperación [C].**
- `data/raw` (476 MB) es la única fuente para reconstruir, y vive solo en OneDrive, junto con el `.env`.
- Hay dos `respaldo-2026111*` manuales.
- La tabla de delitos (130.418 filas) está copiada en cada base.

**D6. Datos ficticios y reales [C].** La separación está bien custodiada: `bases.py:37` y el rechazo de un segundo catálogo en `store.py:134`. Hay un punto de mezcla: `actualizar --probar-make` manda corridas ficticias al webhook de producción, y solo las distingue el catálogo `prueba-ficticia`.

### 1.3 Modelo

**M1. Lo que se predice en producción usa casi otras variables que las del entrenamiento [C].**
- El esquema SQLite y el ETL del Actor no tienen las variables de OSM ni de BA Data.
- Con los campos básicos, el modelo da MAE 616 frente a 627 de la línea de base de comparables.
- **Por eso las predicciones que van a Make, Sheets y Looker valen casi lo mismo que la línea de base.**

**M2. Se puntúan avisos con los que se entrenó [C].**
- `actualizar.py:93-97` predice sobre todo `store.listings()`, que incluye las filas de entrenamiento (MAE de entrenamiento 237).
- El artefacto publicado se reentrena con todo (`inferencia.py:94`), así que el MAE de prueba (442,7) no describe al modelo desplegado.
- La banda «debajo de la referencia» sale sesgada en los avisos viejos.

**M3. Las métricas no son comparables y la estabilidad es baja [C].**
- El benchmark da 402,6 y el modelo operativo 442,7: la docente lo marcó.
- La validación temporal da R² 0,19 y un sesgo de −122 USD/m², con una mediana de 11 variables faltantes sobre 21.
- El conjunto de prueba se miró durante la selección (`inferencia.py:91`).

**M4. La versión de scikit-learn se fija en un lado solo [C].**
- La raíz pide `scikit-learn>=1.4,<2`, el Actor fija 1.7.2, y `analytics/inference.py:32-39` rechaza otra versión.
- Entrenar con otra versión local produce un artefacto que el Actor rechaza [R].
- El artefacto no está en Git, así que no hay historial de modelos.

**M5. La web pública no usa el modelo [C].** «Frente a parecidos» es una regla por percentil (`comparables.py`). Eso es razonable, pero el relato del producto («modelo de referencia») y lo que ve la persona no coinciden.

### 1.4 Integraciones externas

**I1. Apify [C].**
- El único tope duro es `maxTotalChargeUsd` por corrida.
- Los controles mensuales por cuenta son blandos, y `osm_apify.check_plan` suma topes sin leer el gasto real.
- `zonaprop_apify` lee el dataset aunque la corrida terminara en FAILED.
- El bucle de build de `apify_analytics.py:131` no tiene plazo.
- `MAX_RUN_USD` no se usa.
- [I] El uso de varias cuentas lo permite `AGENTS.md`, pero conviene confirmar que los términos de Apify lo admiten.

**I2. Make [C].**
- El webhook no lleva clave de idempotencia: un reintento después de un timeout puede duplicar correos.
- `make_webhook.send` duerme 5 s dentro del hilo de la petición, así que un `POST /api/busquedas` fallido puede tardar unos 45 s.
- `make_pipeline.py:58-63` guarda el token de Apify en texto plano dentro del blueprint, en una cabecera HTTP.
- El plan Free admite 2 escenarios activos, y ya están ocupados. [I] Falta medir el consumo mensual de operaciones.

**I3. El Actor de alertas entrega a lo sumo una vez [C].** `actor_main.py:34-37` guarda los IDs vistos **antes** de `push_data`. Si falla entre los dos pasos, el aviso queda marcado como visto y nadie recibe la alerta.

**I4. Fragilidad de las fuentes [C].**
- RE/MAX da 403 desde el 17/11, y todas las corridas quedan `parcial` desde entonces.
- Un bloqueo a mitad de un sitio descarta lo que ya se había leído de ese sitio (`inmobiliarias.py:690`).
- El tope de 2.000 pedidos es común a todos los sitios.
- Las pruebas usan páginas sintéticas y no detectan un cambio de estructura real.

### 1.5 Seguridad y credenciales

La web es pública desde el 17/11, por decisión tuya.

**S1. Las búsquedas no tienen identidad [C].**
- `GET /api/busquedas` lista todo lo que guarda la instancia.
- `DELETE /api/busquedas/{id}` borra cualquier búsqueda, y el id es secuencial.
- El impacto hoy es bajo, porque la base está en `/tmp` y no guarda correos. Pero bloquea cualquier funcionalidad por persona.

**S2. Cualquiera puede suscribir cualquier correo [C/R].**
- `POST /api/busquedas` con `email` manda un alta a Make sin doble confirmación y sin límite de frecuencia.
- Riesgos [R]:
  - envío de alertas a terceros que no las pidieron;
  - que se agote el cupo de operaciones de Make Free;
  - reputación de la cuenta de Gmail que envía;
  - incumplimiento de la Ley 25.326 de datos personales [I].

**S3. Hay entradas sin acotar [C].**
- `tipo` en `/api/delitos` entra a una clave de `ctx.cache` que nunca expira (`servidor/delitos.py:22`): permite crecer la memoria sin límite.
- `nivel` en `/api/mapa/capas` es texto libre.
- `presupuesto` y `superficie` no tienen máximo: con más de 2⁶³ da un 500.
- `periods[0]` da IndexError si no hay períodos (`delitos.py:20`).
- `str(OSError)` llega al cliente con rutas absolutas (`delitos.py:73`).

**S4. Cabeceras y cadena de suministro [C].**
- No hay CSP, `nosniff` ni `X-Frame-Options`.
- MapLibre viene de unpkg sin SRI (`app.js:1539`, `index.html:14`).
- `href` se escapa, pero no se valida el esquema en los enlaces que no son avisos (radar, fuentes y lugares). [I] Falta rastrear si puede entrar un `javascript:`.
- `/_maqueta.html` y `/api/docs` quedan publicados.

**S5. Credenciales [C].**
- El `.env` no se registra en Git y la búsqueda de secretos en los archivos registrados dio limpia.
- Lo que falta:
  - el `.env` y las bases se sincronizan con OneDrive;
  - el `.env` repite la clave `APIFY_TOKEN` en varias líneas, una convención que rompe `dotenv` y las herramientas de Vercel;
  - `ML_*` sigue en el `.env` aunque `arquitectura.md` §11 dice quitarlo.
- [I] `arquitectura.md` pedía rotar tokens de Apify expuestos y no se sabe si se hizo.
- `.codex-attachments/` (una copia vieja del código) no está ignorada.
- `pickle.load` de `indice_delitos.pickle` (es el criterio C5 de PatternTree).

### 1.6 Errores, observabilidad y operación

**O1. Nadie se entera de las corridas fallidas [C].**
- `actualizar` registra `parcial` en `actualizaciones.jsonl` desde el 17/11, y el webhook de corridas va a un escenario inactivo.
- No hay alerta de «última corrida exitosa hace más de N días»: el escenario diario de corridas faltantes quedó como diseño (`arquitectura.md` §8).

**O2. El servidor no tiene logging configurado [C].**
- No hay manejador global de errores.
- `warm_up` traga toda excepción (`delitos.py:87`).
- En Vercel no hay precalentamiento: la primera petición en frío paga la carga del índice de delitos.

**O3. La tarea de Windows depende de la PC [C].** Corre solo con la sesión iniciada y usa una ruta de Python de Microsoft Store fija en los `.cmd` y en `launch.json`.

### 1.7 Rendimiento

A la escala actual no hay un cuello de botella que una persona note. Puntos concretos:
- `modelo.fill_amenity` y `fill_radius_crimes` cruzan avisos con puntos en Python: unas 5,7·10⁸ operaciones por entrenamiento [C]. Molesta al reentrenar, no a la web.
- `entorno.crime_cells` relee CSV de 17 a 20 MB por cada clave nueva, y la caché no expira [C].
- `parques.json` pesa 20 MB porque guarda cada vértice como un punto [C].
- `actualizar` lee todos los avisos y todas las alertas dos veces por corrida [C]: es lineal, y aguanta.
- Lo que ya está bien resuelto [C]: `cercania.py` con grilla, la caché de `Contexto` por mtime, y los ETag y `immutable` de `cache_http.py`.

### 1.8 Experiencia de usuario

**Fortalezas [C]:**
- Accesibilidad cuidada: enlace para saltar al contenido, `dialog` nativo, contraste verificado a 4,5:1, 6 tamaños de pantalla probados con Playwright y movimiento reducido.
- Estados de error, carga y vacío.
- Se cumplen las tres reglas de texto: precios de publicación, delitos como contexto con período y unidad, y separación de datos ficticios.

**Debilidades:**
- **U1 [C]:** se muestran avisos posiblemente vencidos como vigentes, sin fecha de última vista (D1).
- **U2 [C]:** la alerta no guarda las necesidades (ruido, lugar fijo, sin escaleras), que son el diferencial del explorador.
- **U3 [C]:** «Mis alertas» en producción no refleja la suscripción real (A1).
- **U4 [C]:** `index.html:30` llega con la opción «De ejemplo» marcada antes de que corra el JS, y las rutas de la API tienen `modo='demo'` por defecto, mientras la web usa `real`.

### 1.9 Testing y calidad

- **T1 [C]:** no hay CI. Las 368 pruebas solo corren si alguien se acuerda.
- **T2 [C]:** las pruebas de JS cargan `app.js` y le borran `iniciar();` con una regex, así que son frágiles.
- **T3 [C]:** Playwright no figura en `requirements.txt`, y el comando de las pruebas de JS no aparece en el README ni en `AGENTS.md`.
- **T4 [C]:** no hay pruebas de contrato con muestras reales grabadas de cada sitio, ni medición de cobertura.
- **T5 [C]:** `vercel_app.py` y `actor_main.py` no tienen prueba directa.

### 1.10 Documentación y reproducibilidad

**R1. `docs/arquitectura.md` está desactualizado [C]:**
- dice que la interfaz es Streamlit;
- cuenta 57 pruebas;
- dice que `api` tiene 250 líneas;
- afirma que el proyecto «no está bajo Git».

El README cuenta 308 pruebas y `entrega-12-11.md` cuenta 154.

**R2. Dependencias [C]:**
- no hay versión de Python declarada, ni lockfile, ni `pyproject`;
- las dependencias de la raíz son rangos;
- el mapa necesita descargas manuales de BA Data, así que un clon limpio arranca sin capas.

**R3. Higiene del repo [C]:**
- 175 MB de carpetas sin registrar y sin ignorar: `.taste-skill/` (143 MB), `.codex-attachments/` y `.agents/skills/ui-ux-pro-max/`;
- unos 20 MB de PNG y salidas de notebooks registrados en Git;
- `skills-lock.json` con todos los hashes vacíos.

---

## 2. Oportunidades de mejora

Cada mejora remite a un hallazgo de la sección 1.

### Optimización

| # | Mejora | Resuelve |
| --- | --- | --- |
| O-1 | Un módulo `precio_entorno/comun/` con la clave de duplicado, la distancia haversine o plana con una sola constante, el lector de `.env` y los topes de Apify | D3 |
| O-2 | Un solo cliente de Apify (`apify_client.py`) con plazo y reintento para 429 y 5xx | I1, D3 |
| O-3 | Precalcular en la construcción los agregados de delitos por barrio, período y tipo (JSON), en lugar de releer el CSV y armar `pickle` en ejecución | S3, rendimiento, C5 |
| O-4 | KD-tree (`scipy.spatial.cKDTree`, ya instalado) en `modelo.fill_*` | Rendimiento, C3 |
| O-5 | Simplificar `parques` a centroide más polígono simplificado | Rendimiento |
| O-6 | Sacar del paquete los análisis del capstone (`precio_entorno/capstone/` o `analisis/`) y los exportadores de una sola vez | A3 |

### Robustez

| # | Mejora | Resuelve |
| --- | --- | --- |
| R-1 | Vigencia confiable: un barrido completo programado (semanal) por fuente con `--barrido-completo`, y una regla de caducidad por tiempo: «sin ver hace más de N días» deja de mostrarse | D1, U1 |
| R-2 | En el Actor, guardar los vistos **después** de `push_data`, y aceptar duplicado antes que pérdida (al menos una vez, con clave de idempotencia `busqueda:aviso`) | I3 |
| R-3 | Clave de idempotencia en los webhooks de Make, y reintento fuera del hilo de la petición (responder 202 y enviar en segundo plano) | I2 |
| R-4 | Tabla `schema_version` y migraciones numeradas en `store.py` | D2 |
| R-5 | WAL, `busy_timeout` y un candado de archivo en `actualizar` | D4 |
| R-6 | Monitor de frescura: Make (o un cron) revisa la «última corrida ok» y avisa si pasaron más de 3 días o si una fuente lleva más de 2 corridas detenida | O1 |
| R-7 | Validar entradas: máximos en `presupuesto` y `superficie`, `Literal` en `nivel` y `tipo`, mensajes genéricos en los errores de disco, y caché acotada (LRU) en `ctx.cache` | S3 |
| R-8 | Al bloquearse un sitio a mitad de camino, conservar lo ya leído | I4 |
| R-9 | Respaldo: copia semanal comprimida de `data/raw` y de las bases a un almacenamiento externo con retención | D5 |

### Calidad del producto

| # | Mejora | Resuelve |
| --- | --- | --- |
| P-1 | Mostrar «visto por última vez hace N días» y ocultar los avisos vencidos | U1 |
| P-2 | Alertas con necesidades: guardar en la alta los criterios del explorador y evaluarlos en el Actor | U2 |
| P-3 | «Mis alertas» con enlace mágico por correo (el `id` aleatorio ya existe y sirve de token), en lugar de la lista local | U3, S1 |
| P-4 | Doble confirmación de la alta: correo con enlace de confirmación antes de activar la fila en Sheets | S2 |
| P-5 | Alerta de «bajó de precio»: `listing_prices` ya guarda los cambios y no se usa en la interfaz | Diferencial sin costo de datos |
| P-6 | «Publicado en N portales», con la agrupación de duplicados entre fuentes que ya existe | Confianza, D3 |

---

## 3. Escalabilidad y evolución arquitectónica

### 3.1 Qué se rompe primero en cada dimensión

| Dimensión | Primer límite real | Cuándo [R] | Cambio mínimo que evita reconstruir |
| --- | --- | --- | --- |
| Usuarios | Las escrituras van a `/tmp` por instancia (A1, S1). No hay identidad. | En cuanto haya cuentas o cobro | Usar Sheets o una base alojada como fuente de verdad de las búsquedas, y no la SQLite de la instancia |
| Usuarios (alertas) | Make Free: 2 escenarios y un cupo de operaciones | Unas decenas de búsquedas activas [I: medir operaciones por corrida] | Mover el cruce y el armado de correos al Actor, que ya lo hace, y dejar a Make solo el envío. Pasar a un plan pago cuando haya ingresos |
| Volumen de datos | El paquete de Vercel (unos 81 MB) lleva bases y CSV junto con el código | Con más operaciones, fuentes o años de delitos | Separar datos de código: los datos como archivos versionados en un almacenamiento de objetos o un CDN, con un manifiesto, y el código que los lee |
| Frecuencia | La PC con sesión iniciada | Ya pasa (O3) | Captura programada en la nube: el Actor de Apify ya corre los mismos adaptadores |
| Integraciones | Adaptadores en un módulo de 737 líneas, sin pruebas de contrato | Con la 6.ª o 7.ª fuente | Una interfaz `Fuente` (listar recientes, barrido completo, ficha) con un archivo por fuente y muestras grabadas |
| Complejidad funcional | `app.js` de 3.706 líneas con un estado global de unos 45 campos | Con un 2.º desarrollador o más de 5.000 líneas | Separar en módulos ES nativos por pantalla (mapa, lista, ficha, alertas), sin agregar un paso de build |
| Concurrencia | SQLite serializa las escrituras, y el pool de hilos de FastAPI alcanza | No es un problema por ahora | Nada hasta tener cuentas |

### 3.2 Alternativas evaluadas

| Alternativa | Decisión |
| --- | --- |
| Modularidad y desacoplamiento | **Sí.** Ya sigue la división que pide PatternTree: Actor de captura, Actor de inferencia, API y web, y entrenamiento. Make orquesta. Con O-6 y la interfaz `Fuente` alcanza. |
| Colas | **Todavía no.** El volumen es de cientos de avisos nuevos cada 2 días. El almacén de Apify más los reintentos idempotentes cubren lo necesario. Se reconsidera si hay alertas casi en tiempo real. |
| Caché y consultas | **Sí, en la construcción, no en la ejecución.** Casi todo es de solo lectura: precalcular JSON por barrio y operación y servirlo con ETag, que `cache_http.py` ya implementa. |
| Orquestación | **Make se queda** como orquestador visible del capstone. Lo que falta es el monitor de frescura (R-6), no otra herramienta. |
| Observabilidad | **Mínima y útil:** logs estructurados (JSON) en el servidor y los Actores, el registro de corridas en Sheets que ya existe, y una alerta por corrida faltante. Por ahora no hace falta APM. |
| Contenedores | **Ya existen donde corresponde** (los Actores). La web en Vercel no los necesita. |
| Backups | **Sí, ya** (R-9). Hoy perder la carpeta de OneDrive es perder `data/raw`. |
| Versiones y migraciones | `schema_version` en SQLite (R-4) y artefactos de modelo con versión y fecha en un almacenamiento externo. Alembic, solo si se migra a Postgres. |
| Escalado horizontal y vertical | **No es relevante** hasta tener cuentas. Vercel ya escala la lectura. |
| Base alojada (Postgres) | **Postergar.** Conviene recién al cobrar o con cuentas. Mientras tanto, Sheets es la fuente de verdad de las búsquedas, que es lo que ya usa Make. |

---

## 4. Implementaciones futuras

**Fundamentales (confiabilidad)**
- Vigencia confiable (R-1 y P-1).
- Una fuente de verdad para búsquedas y vistos (A1).
- Doble confirmación y límite de frecuencia en la alta (S2 y P-4).
- Entrega de alertas al menos una vez (R-2 y R-3).
- CI con las suites de Python y JS (T1).
- Entorno fijado: `pyproject` y lockfile (R2 y M4).
- Monitor de frescura (R-6).
- Respaldo (R-9).
- Higiene de secretos (S5).

**Estratégicas (escalar)**
- Captura programada en la nube, en lugar de la PC (O3).
- Datos separados del código en el despliegue, con publicación automática de datos frescos (A2).
- Interfaz `Fuente` con pruebas de contrato (I4 y T4).
- Un solo protocolo de evaluación, y un modelo servido con las mismas variables con que se entrenó (M1 a M3).
- Módulos ES en `app.js`.

**Diferenciales**
- Alertas con necesidades (P-2).
- «Bajó de precio» (P-5).
- «Publicado en N portales» (P-6).
- Días publicado, que solo vale si D1 está resuelto.
- «Frente a parecidos» dentro del correo de la alerta.

**Futuras (postergar)**
- Cuentas y pagos (después de validar la disposición a pagar).
- Postgres o PostGIS.
- Reentrenamiento automático.
- Panel para inmobiliarias.
- Interpretación de preferencias con IA (existe, apagada).
- Colas y escalado horizontal.

---

## 5. Registro de deuda técnica y riesgos

P = probabilidad, I = impacto (A alta, M media, B baja). La prioridad va de 1 a 4, donde 1 es lo más urgente.

| ID | Problema | Evidencia | Consecuencia si no se resuelve | P | I | Prio | Complejidad |
| --- | --- | --- | --- | :-: | :-: | :-: | --- |
| D1 | Vigencia rota | El 72 % de la venta está activa sin verse hace 14 días o más; `actualizar.cmd` no pasa `--barrido-completo` | Medianas y comparaciones sobre avisos vencidos, y pérdida de confianza | A | A | 1 | M |
| S2 | Alta sin doble confirmación ni límite | `POST /api/busquedas` → Make | Correos a terceros, cupo de Make agotado, reputación del remitente, riesgo legal | M | A | 1 | M |
| A1 | Tres estados de búsqueda y alerta | SQLite local, `/tmp` de Vercel, Sheets más el almacén de Apify | Toda funcionalidad por persona se construye sobre estados inconsistentes | A | A | 1 | M |
| I3 | Vistos guardados antes de `push_data` | `actor_main.py:34-37` | Alertas perdidas en silencio | B | A | 1 | B |
| O1 | Corridas fallidas sin alerta | Corridas `parcial` desde el 17/11; el escenario de corridas está inactivo | Datos viejos sin que nadie lo note | A | M | 1 | B |
| T1 | Sin CI | No hay `.github/` | Regresiones que llegan a `main` y de ahí a producción | M | M | 1 | B |
| S3 | Entradas sin acotar y caché sin expiración | `servidor/delitos.py:22`, `busquedas.py:18` | Consumo de memoria o 500 en la instancia pública | M | M | 2 | B |
| M1 | Variables distintas entre entrenamiento y uso | MAE 616 en el Actor contra 627 de la línea de base | Las «predicciones» de Looker y Sheets no aportan | A | M | 2 | M |
| M2 | Se puntúa sobre datos de entrenamiento y se reentrena con todo | `actualizar.py:93`, `inferencia.py:94` | Bandas «debajo de la referencia» sesgadas | A | M | 2 | B |
| M4 | scikit-learn no fijado en la raíz | `requirements.txt` frente a `actores/analytics/.actor/requirements.txt` | El Actor rechaza el artefacto | M | M | 2 | B |
| D5 | Sin respaldo de `data/raw` | Solo existe en OneDrive | Pérdida irrecuperable de capturas | B | A | 2 | B |
| A2 | Despliegue manual con datos dentro del paquete | `preparar_vercel.py`, unos 81 MB | Producción desactualizada y desplegar desde la rama equivocada borra trabajo | A | M | 2 | M |
| I1 | Topes de Apify blandos, y lectura de corridas FAILED | `osm_apify.check_plan`, `zonaprop_apify` | Gasto por encima de lo previsto o datos parciales tomados como completos | B | M | 2 | B |
| S4 | Sin CSP ni SRI, y la maqueta publicada | `index.html:14`, `app.js:1539` | Riesgo de cadena de suministro | B | M | 3 | B |
| D2 | Migraciones ad hoc | `store.py:70-109` | Una migración a medias rompe la base al abrirla | B | M | 3 | B |
| D3 | Lógica duplicada (5 claves, 2 clientes, 4 `.env`) | Ver D3 | Resultados distintos según el módulo, y correcciones que no llegan a todos lados | M | M | 3 | M |
| A3 | Producto mezclado con el capstone | 6 módulos de análisis y 3 de una sola vez | Más costo de mantener y peor nota en PatternTree | A | B | 3 | M |
| O3 | Tarea atada a la PC | `actualizar.cmd`, sesión iniciada | Corridas que se saltean | A | M | 3 | M |
| R1 | Documentación desactualizada | `arquitectura.md` | Decisiones tomadas sobre una foto falsa | A | B | 3 | B |
| R3 | 175 MB sin ignorar | `git status` | Un commit accidental de una copia vieja o de capturas | M | B | 3 | B |
| I4 | Adaptadores sin pruebas de contrato | Pruebas sintéticas; RE/MAX 403 | Capturas en 0 sin detectar el motivo | A | M | 3 | M |
| — | `app.js` monolítico | 3.706 líneas | Costo de cambio creciente | M | B | 4 | M |

**Decisiones que hoy funcionan pero se vuelven estructurales.** Hay tres:
- la SQLite copiada a `/tmp` como base de escritura de la web;
- Make Free como motor de alertas;
- los datos dentro del paquete de código.

Las tres andan con decenas de usuarios y bloquean las cuentas y el cobro.

---

## 6. Roadmap

El orden respeta las dependencias y el criterio de la devolución (C1 → C2 → C3 → C5; C1 ya está avanzado en `e9e44fa`). No se construye nada diferencial hasta cerrar el Horizonte 1.

### Horizonte 1 · Corto plazo (1 a 2 semanas): correcciones críticas de bajo costo

**H1.1 · CI mínima**
- **Objetivo:** que nada llegue a `main` sin pasar las pruebas.
- **Problema:** T1.
- **Solución:** GitHub Actions con Python 3.13, `pip install -r requirements.txt`, `unittest` y `node --test tests/*.cjs`.
- **Dependencias:** ninguna.
- **Complejidad:** B. **Impacto:** A.
- **Aceptación:** un PR con una prueba rota queda en rojo.

**H1.2 · Entorno fijado**
- **Problema:** M4 y R2.
- **Solución:** `pyproject.toml` con `requires-python = ">=3.13,<3.14"`, un lockfile (`pip-compile` o `uv`) y scikit-learn igual al del Actor. Playwright como extra de desarrollo.
- **Dependencias:** ninguna.
- **Complejidad:** B. **Impacto:** M.
- **Aceptación:** un clon limpio instala versiones idénticas, y la CI usa el lockfile.

**H1.3 · Alertas al menos una vez**
- **Problema:** I3 e I2.
- **Solución:** `push_data` antes de guardar los vistos; clave `busqueda:aviso` en los ítems; reintento del webhook fuera de la petición.
- **Dependencias:** H1.1.
- **Complejidad:** B. **Impacto:** A.
- **Aceptación:** una prueba simula una falla entre los dos pasos y el aviso se vuelve a entregar.

**H1.4 · Alta con doble confirmación y límite**
- **Problema:** S2.
- **Solución:** la alta crea la fila con `activa = pendiente`, Make manda un correo con un enlace de confirmación (el mismo patrón que la baja), y la API limita por IP (pocas altas por hora).
- **Dependencias:** ninguna.
- **Complejidad:** M. **Impacto:** A.
- **Aceptación:** sin clic en el enlace no sale ninguna alerta, y la 6.ª alta en una hora devuelve 429.

**H1.5 · Validación y endurecimiento de la API**
- **Problema:** S3 y S4.
- **Solución:** `Literal` y máximos en las entradas, LRU en `ctx.cache`, errores sin rutas, cabeceras de seguridad básicas, SRI en MapLibre (o copia local), `_maqueta.html` fuera de `web/` y `/api/docs` apagado en producción.
- **Dependencias:** H1.1.
- **Complejidad:** B. **Impacto:** M.
- **Aceptación:** las pruebas nuevas de `test_api` cubren cada entrada.

**H1.6 · Vigencia confiable**
- **Problema:** D1.
- **Solución:** una tarea semanal de barrido completo por fuente; caducidad por tiempo (`last_seen` mayor a 21 días pasa a `no_visto` y no se muestra); «visto hace N días» en la ficha.
- **Dependencias:** H1.1.
- **Complejidad:** M. **Impacto:** A.
- **Aceptación:** ningún aviso mostrado tiene `last_seen` de más de 21 días, y el porcentaje queda en el informe de la corrida.

**H1.7 · Monitor de frescura**
- **Problema:** O1.
- **Solución:** reactivar el registro de corridas en Sheets dentro del escenario de alertas y agregar una alerta si no hubo corrida ok en 3 días o si una fuente lleva 2 corridas detenida.
- **Dependencias:** ninguna.
- **Complejidad:** B. **Impacto:** M.
- **Aceptación:** apagar la captura dispara un correo en 3 días.

**H1.8 · Higiene**
- **Problema:** R1, R3 y S5.
- **Solución:** `.gitignore` para las tres carpetas; `arquitectura.md` y el README actualizados (FastAPI, Vercel, conteos); `.env` con nombres únicos (`APIFY_TOKEN_1` a `APIFY_TOKEN_4`); quitar `ML_*`; confirmar la rotación de tokens.
- **Complejidad:** B. **Impacto:** B.
- **Aceptación:** `git status` queda limpio y la documentación coincide con el código.

**H1.9 · Respaldo**
- **Problema:** D5.
- **Solución:** un script semanal que comprime `data/raw` y `data/local` en un almacenamiento externo (por ejemplo, Drive, que ya está en el flujo) con retención de 8 copias.
- **Complejidad:** B. **Impacto:** A.
- **Aceptación:** se restaura una copia en una carpeta vacía y las pruebas de importación pasan.

### Horizonte 2 · Mediano plazo (3 a 6 semanas): refactorizaciones estructurales

**H2.1 · Fuente de verdad única para las búsquedas**
- **Problema:** A1 y U3.
- **Solución:**
  - la web deja de escribir en SQLite y lee y escribe por Make (Sheets) con el `id` aleatorio;
  - «Mis alertas» se abre con un enlace mágico desde el correo;
  - el circuito local `searches` y `alerts` queda solo para análisis o se retira.
- **Dependencias:** H1.4.
- **Complejidad:** M. **Impacto:** A.
- **Aceptación:** dar de baja en la web corta el correo; no hay `searches` en el paquete de Vercel.

**H2.2 · Módulo común y limpieza del paquete**
- **Problema:** D3 y A3 (C2 y C3 de PatternTree).
- **Solución:**
  - `comun/` con la clave de duplicado, la distancia, `.env` y Apify;
  - el radar con `httpx` y datos fuera de las pruebas;
  - KD-tree en `modelo`;
  - el capstone en su propio subpaquete;
  - borrar los exportadores de una sola vez.
- **Dependencias:** H1.1.
- **Complejidad:** M. **Impacto:** M.
- **Aceptación:** la clave de duplicado está definida una sola vez (grep) y las pruebas siguen en verde.

**H2.3 · Delitos precalculados sin pickle**
- **Problema:** C5, S3 y rendimiento.
- **Solución:** `entorno` genera agregados JSON por barrio, celda, período y tipo, y el servidor solo los lee.
- **Dependencias:** H2.2.
- **Complejidad:** M. **Impacto:** M.
- **Aceptación:** no queda `pickle` en el repo y la capa responde en menos de 300 ms en frío.

**H2.4 · Modelo coherente**
- **Problema:** M1 a M4 (C4 de PatternTree).
- **Solución:**
  - el entrenamiento en una unidad separada que guarda un artefacto joblib versionado; la inferencia solo carga;
  - un único protocolo de evaluación;
  - las variables de entorno calculadas en el ETL del Actor a partir de las capas que ya existen;
  - no puntuar avisos de entrenamiento, o marcarlos.
- **Dependencias:** H1.2 y H2.2.
- **Complejidad:** M. **Impacto:** M.
- **Aceptación:** el MAE de servicio queda a menos de 10 % del MAE de prueba, con un solo número por modelo.

**H2.5 · Interfaz `Fuente` y pruebas de contrato**
- **Problema:** I4 y T4.
- **Solución:** un archivo por fuente con muestras reales grabadas (sin datos de contacto), conservar lo leído antes de un bloqueo y salud por fuente en el informe de cada corrida.
- **Dependencias:** H2.2.
- **Complejidad:** M. **Impacto:** M.
- **Aceptación:** un cambio de estructura simulado rompe una prueba concreta.

**H2.6 · Migraciones y SQLite robusta**
- **Problema:** D2 y D4.
- **Solución:** `schema_version`, WAL, `busy_timeout` y un candado en `actualizar`.
- **Complejidad:** B. **Impacto:** B.
- **Aceptación:** abrir una base vieja aplica las migraciones pendientes en orden.

### Horizonte 3 · Largo plazo (2 a 3 meses): nuevas capacidades

**H3.1 · Captura en la nube**
- **Problema:** O3.
- **Solución:** el Actor de captura, programado desde Make, hace las corridas incrementales y el barrido semanal y escribe en un almacenamiento de objetos. La PC queda solo para análisis.
- **Dependencias:** H1.6, H2.5 y H1.7.
- **Aceptación:** 4 semanas sin la PC encendida y con datos frescos.

**H3.2 · Datos separados del código**
- **Problema:** A2.
- **Solución:** el despliegue lee un manifiesto de datos (versión, fecha y hash) desde un almacenamiento externo, y una publicación de datos no requiere redesplegar el código.
- **Dependencias:** H3.1.
- **Aceptación:** producción muestra la fecha de los datos y tiene menos de 3 días de atraso.

**H3.3 · Diferenciales sobre la base ya sana**
- Alertas con necesidades (P-2), «bajó de precio» (P-5), «publicado en N portales» (P-6) y días publicado.
- **Dependencias:** H2.1 y H1.6.
- **Aceptación:** cada alerta respeta todos los criterios guardados, con prueba por criterio.

**H3.4 · `app.js` en módulos ES**
- **Dependencias:** H1.1.
- **Aceptación:** ningún archivo pasa de unas 800 líneas, y las pruebas de JS importan módulos sin el truco de la regex.

### Horizonte 4 · Escalamiento: solo cuando haya cobro o más de unas 100 búsquedas activas

**H4.1 · Cuentas y base alojada**
- Postgres administrado con migraciones (Alembic), identidad por enlace mágico (ya existe en H2.1) y cumplimiento de la Ley 25.326 (registro de la base y política de privacidad).
- **Dependencias:** H2.1.

**H4.2 · Plan pago de Make o motor de envío propio**
- Elegir según el consumo de operaciones medido en H1.7.
- **Aceptación:** costo por alerta conocido y menor al margen del precio.

**H4.3 · Observabilidad con métricas**
- Logs estructurados centralizados, latencia por ruta y tasa de avisos nuevos por fuente.

**H4.4 · Reentrenamiento programado**
- Con validación temporal como puerta: no publica un modelo que empeore.

**Orden crítico:**
- H1.1 → H1.2 → (H1.3, H1.4, H1.5, H1.6 en paralelo) → H1.7 → H2.1 → H2.2 → H2.3 y H2.4 → H2.5 → H3.1 → H3.2 → H3.3.
- H1.8 y H1.9 no tienen dependencias.

---

## 7. Evaluación final

**Madurez actual.** Es un prototipo funcional avanzado, nivel 2 de 5.
- **Lo que ya tiene:**
  - buena disciplina de pruebas (368, en verde);
  - un contrato de datos explícito;
  - una captura respetuosa de las fuentes;
  - una interfaz accesible y honesta con los datos.
- **Lo que le falta:** operación (CI, monitoreo y respaldo), consistencia de estado y frescura de datos. Hoy funciona porque una persona lo cuida a mano.

**Las cinco debilidades principales:**
1. La vigencia de los avisos no es confiable (D1).
2. Hay tres estados de búsqueda y alerta que no coinciden (A1).
3. La alta de alertas está abierta, sin confirmación ni límite (S2).
4. La operación depende de una PC y de despliegues manuales, sin monitor (O1, O3 y A2).
5. El modelo que se sirve no es el que se evalúa (M1 y M2).

**Decisiones arquitectónicas que conviene revisar:**
- la SQLite copiada a `/tmp` como base de escritura de la web;
- los datos empaquetados con el código;
- el circuito local de alertas en paralelo al del Actor;
- el entrenamiento dentro de la inferencia.

**Imprescindible antes de escalar:** H1.1, H1.3, H1.4, H1.6, H1.7, H1.9 y H2.1.

**Lo que no vale la pena optimizar todavía:**
- colas;
- Postgres;
- escalado horizontal;
- un framework de frontend;
- APM;
- el rendimiento del servidor, que ya tiene ETag y caché;
- mejorar el MAE del modelo antes de arreglar la diferencia de variables entre entrenamiento y uso.

**Camino más eficiente.**
1. Primero, que lo que ya existe sea confiable: CI, vigencia, alertas sin pérdida y alta segura.
2. Después, consolidar el estado en el circuito que ya funciona (Make, Sheets y el Actor), en vez de agregar infraestructura.
3. Recién entonces, mover la captura a la nube y separar los datos del código.

Todo se apoya en piezas que ya están: el Actor, `cache_http.py`, `listing_prices` y `id` aleatorio.

---

## A investigar (no verificable desde el repo)

1. Fecha del último despliegue en Vercel y qué datos lleva.
2. Consumo mensual de operaciones de Make, y el límite del plan Free.
3. Si los términos de Apify admiten varias cuentas por persona.
4. La configuración de superposición de la tarea «Actualizar avisos».
5. Si Google Places y la IA están encendidos en producción.
6. Si se rotaron los tokens de Apify.
7. Encuadre de la Ley 25.326 para guardar correos en Sheets.

## Actualización del 7/12/2026, después de aplicar H1.1, H1.3 y H1.4

- **Despliegue (punto 1 de «A investigar»):** el despliegue anterior en producción se había hecho ese mismo día desde `e9e44fa`. El nuevo sale de la rama `auditoria-h1`, que lo contiene.
- **Hallazgo nuevo, grave (O1):** el escenario «Alertas con Apify» estaba inactivo y Make lo había marcado como inválido.
  - Su conexión «Apify cuenta 4» tiene un token que Apify ya no acepta: «The API token is not valid.», el 19/11 y de nuevo el 7/12 al reactivarlo.
  - Desde el 17/11 no salió ningún correo de alertas.
  - El token de la cuenta 4 del `.env` sí funciona: con él se construyó el Actor (versión 0.1.4).
  - Arreglarlo requiere reautorizar la conexión en Make, y eso lo hace la persona dueña de la cuenta.
- **Make «Búsquedas»:** ya pide doble confirmación. El blueprint anterior quedó guardado en `data/local/`.

## H1.5 aplicado (7/12/2026): validación y endurecimiento de la API

- **Entradas acotadas (S3):**
  - `nivel` en `/api/mapa/capas` es una lista cerrada, como en las rutas de barrios.
  - `tipo`, `periodo` e `inmueble` tienen largo máximo, y `anio` va de 2000 a 2100.
  - Las listas de capas admiten hasta 20 elementos.
  - Presupuesto, superficie y ambientes tienen tope.
- **Caché de delitos:** un `tipo` que no existe en el archivo ya no crea entradas en `ctx.cache`, así que la caché queda acotada a barrios × períodos × tipos reales. Un archivo sin períodos ya no da IndexError.
- **Errores:** un error de disco en `/api/delitos/concentracion` responde 503 con un mensaje genérico y deja el detalle en el registro. Antes devolvía 422 con la ruta absoluta. El precalentado también deja constancia de su error en vez de descartarlo.
- **Cabeceras (S4):** `servidor/seguridad.py` suma a todas las respuestas `nosniff`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy` y una CSP.
  - El script en línea de `index.html` se autoriza por su hash, calculado del archivo.
  - Se comprobó en Edge que el mapa, las teselas, las etiquetas y la tipografía cargan sin violaciones.
- **Cadena de suministro:** MapLibre 4.7.1 (JS y CSS) se carga con hash de integridad (SRI). Si unpkg sirviera otro archivo, el navegador no lo ejecuta.
- **Superficie publicada:** la web publicada no sirve `/api/docs` ni el esquema OpenAPI (`create_app(documentacion=False)` en `vercel_app.py`). La maqueta pasó de `web/_maqueta.html` a `docs/maqueta.html`.
- **Pendiente:** Make sigue con la conexión de Apify inválida.

## H1.6 aplicado (7/12/2026): vigencia confiable

- **Regla de caducidad:** la API deja de mostrar los avisos vigentes que no se vieron en los 21 días previos a la última captura de la base. Se cuenta desde esa captura y no desde hoy, así una copia desplegada no se vacía sola. No se escribe nada en la base: si el aviso reaparece, vuelve.
- **Efecto con las bases del 7/12:**

| Operación | Se muestran | Quedan afuera |
| --- | ---: | ---: |
| Venta | 1.688 | 4.036 |
| Alquiler | 2.635 | 2.675 |

  - Con la búsqueda de la portada (USD 110.000, 40 m², 2 ambientes), los avisos que encajan bajan de 453 a 132.
  - Es lo que se puede afirmar hoy: no hay señal de que los demás sigan publicados.
- **En la interfaz:** cada aviso dice «Visto hoy», «Visto ayer» o «Visto hace N días». La portada, la pestaña de avisos y «Fuentes» explican cuántos quedan afuera y por qué.
- **Barrido semanal:** `actualizar.cmd` pasa `--barrido-cada-dias 7`. Century 21 y Migliorisi se recorren completos una vez por semana y recuperan los avisos que siguen publicados. RE/MAX sigue en 403, y Zonaprop, Mob y Clarín no tienen barrido: sus avisos viejos quedan afuera hasta que reaparezcan.
- **Informe de cada corrida:** `actualizaciones.jsonl` suma `barrido_pedido` y `frescura`, con los vigentes, los que están sin ver y el porcentaje.
- **Fuera de alcance:** el modelo y Streamlit siguen leyendo todos los vigentes (M2 queda para H2.4).
- **Primer barrido completo (7/12, a mano antes de desplegar):**
  - **Venta:** Century 21 sumó 2.110 avisos que la base no tenía, y 187 avisos pasaron a `no_visto` (96 de Century 21 y 91 de Migliorisi).
  - **Alquiler:** el freno de seguridad no aplicó el barrido de Century 21, porque faltaban 153 de 468 avisos (más del 30 %). Migliorisi sí se aplicó.
  - **Resultado en la web:** se muestran 4.509 avisos de venta (3.325 quedan afuera, 42 %) y 3.452 de alquiler (2.209 afuera, 39 %).
- **Despliegue:** H1.5 y H1.6 están en producción desde el 7/12. Se verificó:
  - la CSP y las cabeceras;
  - `/api/docs` y `/_maqueta.html` dan 404;
  - el SRI de MapLibre;
  - la vigencia que informa `/api/estado`;
  - en Edge, el mapa carga sin violaciones.

## H1.7 aplicado (7/12/2026): monitor de salud

- **Qué revisa:** `python -m precio_entorno.salud` lee el historial de corridas y el estado de los escenarios de Make. Detecta:
  - una operación que no terminó bien en 3 días;
  - una última corrida con error;
  - un sitio detenido en 2 corridas seguidas;
  - más del 50 % de avisos vigentes sin ver;
  - un escenario de Make apagado o inválido.
- **Aviso:** con `--avisar` manda el resultado al equipo por una ruta nueva («Salud») del escenario «Búsquedas», el único activo del plan Free.
  - Escribe cuando cambian los problemas, los recuerda cada 7 días y avisa una vez cuando se resuelven.
  - Termina con código 1 si hay problemas.
- **Cuándo corre:** al final de `actualizar.cmd`, después de cada captura, y de `radar.cmd`, los lunes. Si la tarea de avisos deja de correr con la PC prendida, el aviso llega igual.
  - Límite: con la PC apagada no corre nada. La alerta de que la propia PC no ejecuta tareas necesita una pieza en la nube (H3.1).
- **Prueba de punta a punta (7/12):**
  - Encontró 3 problemas reales: RE/MAX detenido en venta y en alquiler, y «Alertas con Apify» inválido.
  - El correo salió por Make (ejecución con estado 1, 3 operaciones) y llegó a la casilla del equipo.
  - El blueprint anterior de «Búsquedas» quedó en `data/local/make-busquedas-20261207-1548.json`.

## RE/MAX, H1.2 y H1.8 (7/12/2026)

- **RE/MAX fuera de la captura programada:** responde 403 desde el 17/11. Su lector queda disponible con `--sitios remax`. El Actor de alertas se reconstruyó sin RE/MAX (versión 0.1.5, cuenta 4).
- **H1.2, entorno fijado:**
  - `.python-version` fija 3.13.
  - `requirements.in` guarda las dependencias directas.
  - `requirements.txt` es el lock universal para Windows y Linux, generado con `uv` y alineado con el entorno local. Tiene 79 paquetes, con scikit-learn 1.7.2 y joblib 1.5.2 iguales a los Actores. La CI lo instala sin cambios.
- **H1.8, higiene:**
  - `.gitignore` excluye `.taste-skill/`, `.codex-attachments/` y `.agents/skills/ui-ux-pro-max/`. El resto de `.agents/` es del proyecto y sigue en Git.
  - `arquitectura.md` (indicadores, stack, Git) y el README están al día.
  - El `.env` usa nombres únicos, `APIFY_TOKEN_1` a `APIFY_TOKEN_5`. Se renombraron las claves sin tocar los valores, y se verificó que el orden de las cuentas no cambió.
  - Quedan dos decisiones de la persona dueña de las claves: borrar `ML_*` y confirmar la rotación de los tokens de Apify.

## 8. Devolución técnica de la docente (6/12/2026): criterios C1–C8

Carmen Cruzado evaluó el repositorio con un análisis estático automático. La nota fue **1/8**, con el rótulo «Rehacer la arquitectura». Esta sección incorpora sus lineamientos a la auditoría y reordena lo que falta del roadmap, porque los criterios C1 a C8 son los que se usan para volver a evaluar la entrega.

El informe aclara su alcance: «Se juzga el Actor y lo que importa». Además, lee el código sin ejecutarlo y no evalúa el modelo de datos ni los resultados de negocio.

### 8.1 Qué encontró, criterio por criterio

Las columnas «Informe» reproducen lo que encontró el análisis sobre `main`. La columna «Hoy en `auditoria-h1`» es una medición propia con el mismo criterio de conteo (ver 8.2).

| Criterio | Exigencia | Informe (sobre `main`) | Nota | Hoy en `auditoria-h1` [C] |
| --- | --- | --- | :-: | --- |
| C1 · Main solo orquesta | ≤30 líneas de lógica, ≤3 funciones, 1 nivel de bucle | `api.py`: 471 líneas de lógica, 19 funciones, bucles de profundidad 2 | −1 | `api.py` tiene 20 sentencias y 2 funciones (commit `e9e44fa`, **sin integrar a `main`**). `analytics/main.py` tiene 31 sentencias: se pasa por una. `app.py` (Streamlit) tiene 254 sentencias y 6 funciones. |
| C2 · Datos por el SDK | Entrada solo por `Actor.get_input` y salida por `push_data`, sin red, datos fijos ni archivos intermedios | 46 llamadas de red (la primera, `apify_analytics.py:54`), 4 URL escritas en el código y 191 datos fijos o archivos intermedios (el primero, `auditoria_estadistica.py:109`) | −1 | Sin cambios. El Actor de analytics ya lee con `get_input` y escribe con `push_data` y `set_value`. Las llamadas de red están en herramientas que **no** son el Actor. |
| C3 · Sin bucles anidados | Ninguna función con 2 niveles de bucle o más | 119 funciones. Las más profundas: `parks()`, `mentions()` y `rounded()`, con 3 niveles cada una | −1 | 123 funciones en el repo. Dentro de los Actores: 5 en analytics y 17 en alertas. |
| C4 · Sin entrenamiento | El Actor solo carga un modelo ya entrenado | 7 llamadas `.fit` (`benchmark_inmobiliario`, `comparar_modelos`, `inferencia`, `modelo`) | −1 | Sin cambios en el repo. El Actor de analytics no entrena. |
| C5 · Modelo verificable | Ruta anclada a la carpeta del Actor, `exists()`, `FileNotFoundError` explícito y formato `.joblib` o `.pkl` | Fallan las 4 cargas: nombre dinámico, ruta no anclada a `__file__`, 2 sin error explícito, y origen no admitido | −1 | Sin cambios. Hay 4 cargas: `app.py:359`, `inferencia.py:130`, `actualizar.py` y `analytics/inference.py`. Esta última usa `joblib.load(io.BytesIO(...))`, que es el «origen no admitido». Hay además un `pickle` en `concentracion.py:76`. |
| C6 · Sin secretos | Ninguna URL con token o webhook real | 11 URL con un id oculto, en `tests/test_api.py:124,161` y `tests/test_make_escenarios.py:17` | −0,5 | **Son marcadores.** El historial de Git solo contiene `hook.us2.make.com/x`, `…/abc123`, `…/abc`, `eu1/x` y `hook.ficticio.make.com/sin-id`. Aun así, el patrón del análisis los marca. |
| C7 · Tests reales | Al menos un test que importe código propio | 50 de 55 archivos | ✓ | 345 pruebas de Python y 50 de JS, con CI en cada PR. |
| C8 · Sin sobreingeniería | Sin funciones ni clases muertas | `ranking`, `crime_color`, `crime_legend` y `lineaEntorno` | −1 | Las 4 siguen sin uso (confirmado con grep). `mapa.py` sí se usa, desde `app.py` y desde las pruebas. |

### 8.2 Causa raíz

**1. Se evaluó `main`, no la rama corregida [C].**
- `main` está en `7dc6217`, y ahí `api.py` tiene 691 líneas.
- La rama `auditoria-h1` tiene 14 commits sin integrar, entre ellos `e9e44fa`, que ya vació `api.py`.
- Mientras no se integre, cualquier análisis nuevo vuelve a dar FAIL en C1.

**2. El análisis lee el repositorio entero como si fuera un Actor [C].**
- Contó 220 archivos y 1.362 funciones, y tomó `api.py` (FastAPI) como el main.
- Lüga es un monorepo con cinco unidades: la web y la API, dos Actores, la captura local, el análisis del capstone y el entrenamiento.
- Los Dockerfiles de los Actores ya copian solo lo que cada Actor usa (`.actor/Dockerfile:8`, `actores/analytics/.actor/Dockerfile:9-16`). Pero el análisis lee el código fuente, no el Dockerfile, así que no ve esa separación.

**3. El primer ejemplo de C2 no es el Actor [C].**
- `apify_analytics.py:54` es la herramienta que **sube y construye** el Actor desde la PC: es el despliegue, no el procesamiento.
- `auditoria_estadistica.py:109` escribe un manifiesto de un análisis del capstone.
- Las dos están en el mismo paquete que el código del Actor, y por eso cuentan.

**4. El conteo de C3 incluye las comprensiones [C].**
- Si se cuenta cada `for` de una comprensión como un nivel de bucle, se reproduce el número del informe: 126 funciones en `main`.
- Si se cuentan solo `for` y `while`, son 4.
- Ejemplos:
  - `parks()` es un `for` con una comprensión de 2 generadores adentro.
  - `rounded()` es lineal: recorre polígono → anillo → punto, así que cada vértice se toca una sola vez. Lo marca la forma del código, no el costo.
  - Los casos que sí son cuadráticos son `modelo.fill_amenity` y `fill_radius_crimes` (avisos × puntos, unas 5,7·10⁸ operaciones; ver §1.7).

**5. Es el mismo hallazgo A3 de esta auditoría, con otra prioridad.**
- La auditoría ya marcaba el producto mezclado con el capstone (A3, prioridad 3) y anotaba que bajaba la nota en PatternTree.
- La devolución lo vuelve **prioridad 1**: C1 y C2 en FAIL limitan la nota, y C2, C3, C4 y C8 vienen sobre todo de código que no es el Actor.

### 8.3 Medición por unidad [C]

Medición propia sobre `auditoria-h1`, con un analizador AST aproximado al de la docente que cuenta las comprensiones como niveles.

| Unidad | Archivos | Funciones | Con 2+ niveles | `.fit` | Red | Main |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Actor de analytics (`analytics/` + `importing`, `descripcion`, `eda_delitos`) | 11 | 60 | 5 | 0 | 0 * | 31 sentencias, 1 función |
| Actor de alertas (`actor_main` + 7 módulos) | 8 | 82 | 17 | 0 | ~11 (captura, por diseño) | 21 sentencias, 1 función |
| Resto del repositorio | ~200 | ~1.200 | ~100 | 7 | ~23 | `api.py` 20 · `app.py` 254 |

\* Las dos «URL» de `importing.py:135` son los esquemas `'https'` y `'http'` de una validación, no direcciones.

**Lectura:**
- El Actor de analytics está muy cerca de cumplir: le sobra una sentencia en el main, tiene 5 funciones para aplanar y le falta anclar la ruta del modelo.
- Casi toda la nota baja por código que no es el Actor.
- El Actor de alertas hace captura de sitios autorizados, así que la red es su función. Con este criterio no puede cumplir C2 tal como está diseñado.

### 8.4 Estrategia: una unidad evaluable por carpeta

Separar físicamente las unidades, para que «el Actor y lo que importa» sea una carpeta cerrada:

```
actores/analytics/    main.py (≤30, solo get_input → src → push_data)
                      src/ (limpieza, eda, inferencia)
                      modelo/modelo.joblib + evaluacion.json
                      .actor/
actores/alertas/      main.py + src/ (captura y cruce) + .actor/
entrenamiento/        todo lo que hace .fit; guarda modelo.joblib y evaluacion.json con su sha256
analisis/             scripts y notebooks del capstone (ANOVA, auditoría estadística, benchmark, EDA)
herramientas/         despliegue y operación: subir Actores, escenarios de Make, pilotos
precio_entorno/       producto: API, web, captura local, base
```

**Reglas:**
- Un Actor importa solo de su `src/`. Si comparte un módulo con el producto, ese módulo tiene que cumplir los ocho criterios.
- El modelo se copia a `actores/analytics/modelo/` al construir, como ya hace `apify_analytics subir`. El binario sigue fuera de Git.
- Ninguna herramienta de red ni de despliegue queda dentro de un Actor.

**Qué entregar para evaluar [I].** No sabemos cómo elige el análisis el main ni qué alcance lee. Hay dos caminos:
- **(a)** Apuntar el enlace de entrega a `actores/analytics/`.
- **(b)** Publicar un repositorio de entrega solo con ese Actor y `entrenamiento/`.

La reestructura sirve para los dos, porque una carpeta cerrada se publica sola sin cambios. **Hay que preguntarle a la docente** antes de elegir (ver 8.8).

### 8.5 Correcciones, en el orden de la docente

| # | Criterio | Corrección | Cómo verificar | Se une con |
| :-: | --- | --- | --- | --- |
| 1 | C1 | Integrar `auditoria-h1` a `main` (trae `e9e44fa`). Recortar `analytics/main.py` a ≤30 sentencias. Pasar `app.py` (Streamlit) a orquestación y llevar su lógica a módulos, o sacarlo de la unidad evaluada. | Cada punto de entrada: ≤30 sentencias, ≤3 funciones, profundidad ≤1 | — |
| 2 | C2 | Mover `apify_analytics`, `apify_client`, `make_escenarios`, `make_pipeline`, `osm_apify`, `zonaprop_apify`, `run_pilot` y `verificar_cocheras` a `herramientas/`. Mover los análisis que escriben archivos a `analisis/`. Borrar los exportadores de una sola vez (`apify_export`, `ecomscrape_export`). Dentro del Actor, trabajar en memoria. Decidir si el resumen de delitos por barrio sigue empaquetado como artefacto, igual que el modelo, o entra por el input desde Make. | El Actor no tiene red, rutas de escritura ni datos fijos fuera de sus artefactos | A3, O-6, H2.2 |
| 3 | C3 | Primero los Actores (22 funciones), después `parks`, `mentions` y `rounded`, y luego el resto por módulo. Técnicas: diccionario o set de búsqueda, `itertools.chain`, regex combinadas, `merge` de pandas y KD-tree en `modelo.fill_*`. Las pruebas actuales son la red de seguridad. | 0 funciones con 2+ niveles en la unidad evaluada | O-4, H2.2 |
| 4 | C4 | Pasar todas las llamadas `.fit` a `entrenamiento/`: `benchmark_inmobiliario`, `comparar_modelos`, el entrenamiento de `inferencia` y `modelo`. La inferencia solo carga el artefacto. Con un solo protocolo de evaluación queda un único MAE por modelo, que es el pedido de la devolución de DS del 3/12. | Sin `.fit` fuera de `entrenamiento/` | M2, M3, H2.4 |
| 5 | C5 | Un único cargador por unidad: `MODELO = Path(__file__).parent / 'modelo' / 'modelo.joblib'`; si `not MODELO.exists()`, `FileNotFoundError` con un mensaje claro; después `joblib.load(MODELO)`. La verificación de sha256 y de la versión de scikit-learn se hace sobre el archivo, sin `BytesIO`. Hay que repetirlo en las 4 cargas. Cambiar el `pickle` de `concentracion.py` por agregados JSON precalculados. | Las 4 cargas ancladas, con `exists()` y error explícito, y sin `pickle` | H2.3 |
| 6 | C8 | Borrar `ranking`, `crime_color`, `crime_legend` y `lineaEntorno`. Sumar a la CI un control de código muerto (por ejemplo `vulture` con umbral alto). | La CI falla si aparece una función sin uso | T1 |
| 7 | C6 | Ya confirmado: son marcadores. Cambiarlos por un marcador sin forma de id (por ejemplo `<TU_WEBHOOK>`), o leerlos de una variable de entorno en las pruebas, para que el patrón no los marque. | Ninguna URL de webhook con id en el repo | S5 |

**Control propio antes de reenviar.** No tenemos el analizador de la docente.
- Se propone sumar `scripts/criterios.py` (el analizador aproximado de 8.3) como un paso más de la CI. Así cada PR muestra C1, C3, C4, C5 y C8 por unidad.
- No reemplaza al análisis oficial, pero evita reenviar con regresiones.

### 8.6 Roadmap reordenado

La devolución pasa adelante de lo que queda del Horizonte 1. Lo ya hecho (H1.1 a H1.8) no se toca.

| Paso | Contenido | Depende de |
| --- | --- | --- |
| **E1** | Integrar `auditoria-h1` a `main` y cerrar C1 (`analytics/main.py` y `app.py`) | — |
| **E2** | Reestructurar por unidades (8.4) y cerrar C2 y C4 | E1 |
| **E3** | C3, primero en los Actores | E2 |
| **E4** | C5, con el cargador único y los delitos en JSON (absorbe H2.3) | E2 |
| **E5** | C8, con el control de código muerto en la CI | E1 |
| **E6** | C6, con los marcadores | — |
| **E7** | Las reflexiones por escrito (8.7) y el reenvío | E1 a E6 |

**Después:**
- H1.9 (respaldo) y la reconexión de Make siguen pendientes, en paralelo.
- H2.2 queda absorbido en parte por E2 y E3, y H2.4 por E4 y el paso 4 de 8.5.
- Sigue valiendo la regla de §6: no se construye nada diferencial hasta cerrar esto.

### 8.7 Borradores de las reflexiones

**¿Qué parte de `api.py` es orquestación y cuál es lógica? ¿En qué módulos la separarían?**
- Orquestación es crear la app, montar la seguridad y la caché HTTP, registrar las rutas y servir la web. Eso es lo único que quedó en `api.py` después de `e9e44fa`: 20 sentencias.
- La lógica de negocio pasó a módulos con una sola responsabilidad cada uno:
  - `servidor/barrios.py`: comparación y filtros;
  - `servidor/delitos.py`: capas y celdas;
  - `servidor/busquedas.py`: altas y bajas;
  - `servidor/contexto.py`: datos y cachés;
  - `rutas/`: contratos HTTP.
- Así cada módulo se prueba sin levantar el servidor, y un cambio en un cálculo no toca el ruteo.
- Se hizo lo mismo con el main del Actor de analytics:
  - `main.py` tiene 10 sentencias y una función, y solo usa el SDK;
  - qué produce cada etapa se decide en `src/etapas.py`, y el cálculo, en los módulos de `src/`.
- El Actor se entrega en su propio repositorio, así que `app.py` (la app de Streamlit del producto) queda fuera de la unidad evaluada.

**¿Por qué el dato entra por una librería de red y no por el input del Actor? ¿Qué validación se saltean?**
- En el Actor de analytics, el dato ya entra por `get_input` y sale por `push_data`.
- Las llamadas de red del informe son herramientas de despliegue (`apify_analytics` sube el Actor) y de captura, que conviven en el mismo paquete.
- El Actor de alertas sí descarga, porque su tarea es leer sitios autorizados.
- Lo que se saltea cuando el dato no entra por el input:
  - el `input_schema.json`, con sus tipos, valores por defecto y límites, y la validación de la plataforma antes de arrancar;
  - el tope `maxTotalChargeUsd` y los reintentos de la plataforma;
  - el registro de la corrida: entrada, salida y logs quedan juntos y se pueden reproducir;
  - la separación de credenciales: con red propia, el token viaja en el código y no en la plataforma.
- Para que el análisis no mezcle unidades, el Actor se entrega solo en `luga-actor-analytics`. Ahí no hay herramientas de despliegue ni de captura, y el único dato que entra es el input.

**¿Cuánto tarda `rounded()` si los datos se multiplican por 10? ¿Qué estructura elimina el bucle interno?**
- `rounded()` recorre polígonos, anillos y vértices, y toca cada vértice una sola vez. Es lineal en la cantidad de vértices: con 10 veces más datos tarda unas 10 veces más.
- Los dos niveles reflejan la forma GeoJSON, no una comparación todos contra todos. Se aplana con `itertools.chain` o con una función por nivel, sin cambiar el costo.
- El caso cuadrático de verdad es `modelo.fill_amenity` y `fill_radius_crimes`. Con 10 veces más avisos y 10 veces más puntos tarda unas **100 veces más**.
- Ahí la estructura que elimina el bucle interno es un índice espacial: un KD-tree (`scipy.spatial.cKDTree`) o una grilla con diccionario por celda, como la que ya usa `cercania.py`. Eso lo deja en O((n + m)·log m).

**¿Por qué entrenar dentro del Actor encarece y vuelve impredecible cada corrida? ¿Cómo entregarían el modelo ya entrenado?**
- Por costo: cada corrida paga CPU y memoria para un ajuste que da el mismo resultado si los datos no cambiaron, y eso choca con el tope de USD 5 por cuenta.
- Por impredecible: el modelo depende de la muestra de esa corrida, de la semilla y de la versión de scikit-learn. Dos corridas con el mismo input pueden predecir distinto, y una métrica de prueba deja de describir al modelo que se usó.
- La entrega:
  1. `entrenamiento/` ajusta una vez, con un protocolo único;
  2. guarda `modelo.joblib` y `evaluacion.json` con la versión de scikit-learn, la fecha y el sha256;
  3. `apify_analytics empaquetar` verifica la huella y publica los dos archivos en `src/modelo/` de la carpeta del Actor, versionados en Git;
  4. el Actor verifica el archivo y solo hace `joblib.load`.
- Reentrenar es un paso aparte, que publica un modelo nuevo solo si no empeora (H4.4).

### 8.8 Preguntas para la docente

1. ¿Cómo elige el análisis el main y qué alcance lee? ¿El repositorio entero o la carpeta del Actor y sus importaciones? ¿Alcanza con apuntar el enlace a `actores/analytics/`, o prefiere un repositorio de entrega solo con el Actor?
2. El Actor de alertas captura sitios autorizados, así que la red es su función. ¿Se evalúa con C2, o solo se evalúa el Actor de inferencia?
3. ¿Un artefacto de datos ya procesado dentro de la carpeta del Actor (el resumen de delitos por barrio, con su sha256) cuenta como «dato fijo», igual que el modelo?
4. ¿Podemos volver a correr el análisis antes de la entrega, o recibir el script, para comparar después de cada corrección como pide el informe?

### 8.9 Avance al 7/12/2026 [C]

| Paso | Estado | Dónde |
| --- | --- | --- |
| E1 | Hecho: `auditoria-h1` integrada a `main` (PR #53), `api.py` y `analytics/main.py` como cáscaras. Después, `app.py` (Streamlit) pasó de 254 sentencias y 6 funciones a 10 sentencias y una función `main`: cada sección de la página está en `precio_entorno/panel/`. `api.py` arma la aplicación desde `servidor/aplicacion.py`. Con `streamlit.testing` se comparó la página antes y después en 13 escenarios de demo y datos reales, y quedó idéntica. `tests/test_puntos_de_entrada.py` controla los límites en la CI. | `main`, `producto-c1` |
| E2 | Hecho para el Actor de analytics. `actores/analytics/` es una carpeta cerrada: `main.py` más `src/`, y solo importa la biblioteca estándar, `apify`, pandas, numpy, joblib, scikit-learn y dos módulos del contrato de datos (`importing`, `descripcion`). El resumen de delitos por barrio entra como artefacto (`src/referencias/delitos_barrio.json`). Todo `.fit` vive en `entrenamiento/`. | `unidades`, b7ed3c6 |
| E3 | Hecho en todo el repositorio del producto: 0 funciones con 2+ niveles, contando los generadores de las comprensiones. Primero en el Actor (8ea46a9) y después en el resto del código (`entorno`, radar, inmobiliarias, modelo, scripts y demás). Las capas de `entorno`, el boletín del radar y la concentración de delitos dan resultados idénticos antes y después. `tests/test_bucles_anidados.py` lo controla en la CI. | `unidades`, `producto-c3` |
| E4 | Hecho en el Actor: `MODELO = Path(__file__).parent / 'modelo' / 'modelo.joblib'`, `exists()`, `FileNotFoundError` y `joblib.load(MODELO)` directo. Hay un solo modelo publicado y todo el producto lo carga por `inferencia.load()`. El índice de delitos de la web (`concentracion.py`) ya no usa `pickle`: se guarda en JSON (`indice_delitos.json`), así que leerlo nunca ejecuta código. Queda resuelto H2.3 en su parte de C5; los agregados precalculados por barrio siguen pendientes. | `unidades`, b7ed3c6 |
| E5 | Hecho: se borraron `crime_step`, `crime_color`, `crime_legend`, `lineaEntorno` y `datosEntorno`. `ranking` pasó al cuaderno del benchmark. `tests/test_codigo_muerto.py` corre en la CI. | `unidades`, cdae235 |
| E6 | Hecho: el webhook ficticio de las pruebas ya no tiene forma de webhook (`https://ficticio.make.com/marcador`). Las URL de `tests/test_api.py` ya no estaban. | `unidades` |
| E7 | En curso. Repositorio de entrega creado: [montesquieu891/luga-actor-analytics](https://github.com/montesquieu891/luga-actor-analytics), que es la carpeta del Actor exportada con `apify_analytics exportar` y responde la pregunta 1 de 8.8 sin depender del alcance. El Actor se reconstruyó en Apify (cuenta 2) y las tres etapas corren igual que en local: 3806 referencias, USD 0,012 en total. Las reflexiones de 8.7 están al día. Falta reenviar. | `unidades` |

**Medición propia del contenedor del Actor**, con los 11 archivos que copia el Dockerfile:

| Criterio | Antes (8.3) | Ahora |
| --- | --- | --- |
| Funciones | 60 | 52 |
| Funciones con bucles anidados | 5 | 0 |
| C1: `main` | 31 sentencias | 10 sentencias, 1 función, profundidad 1 |
| C4: `.fit` | — | 0 |
| C2 y C6: red, `pickle` y URL | — | 0 |

- El único import que se parece a red es `urllib.parse.urlsplit` en `importing.web_url`. Solo valida el texto de la URL del aviso y no abre conexiones.
- Las pruebas de `tests/test_actor_analytics.py` fijan estos límites. Si un cambio los rompe, la CI queda en rojo.

## Verificación de este informe

- Cada hallazgo [C] cita un archivo y una línea, o una consulta en solo lectura. Los conteos de vigencia salen de consultar `listings` por `status` y `last_seen < '2026-11-23'` en las dos bases reales.
- La suite `python -m unittest discover -s tests` da 319 OK el 7/12/2026 antes de los cambios, 332 OK después de H1.5 337 OK después de H1.6 y 345 OK después de H1.7. Con las correcciones de la devolución (§8.9) da 350 OK, más 50 de JS, 353 OK después de sacar los bucles anidados y el `pickle` del resto del producto, y 354 OK con el control de C1 en los puntos de entrada.
