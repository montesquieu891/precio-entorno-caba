# Performance

Estado medido de Lüga: líneas de base, límites, hallazgos y registro de antes y después. Lo mantiene el recorrido de [ARCHITECTURE-OPTIMIZATION-PLAN.md](ARCHITECTURE-OPTIMIZATION-PLAN.md). No hay APM: New Relic se descartó el 8/12/2026. Las mediciones salen de `curl`, de un script local con `TestClient` y de las APIs de Make y Apify, siempre en solo lectura.

## Baselines & Budgets

| Metric (p50/p95, throughput, cost) | Baseline (date) | Budget | Gate |
|---|---|---|---|
| Arranque en frío en Vercel: primer `GET /api/estado` después de un rato sin uso | 4,1 s (8/12/2026, 1 muestra desde Argentina); 4,72 s el 9/12 | ≤ 5 s | **Alerta:** `sonda.yml` cada 6 h; el límite vive en `sonda.py` (fase 8) |
| Respuesta en caliente en Vercel (`/api/estado`, `/api/barrios`, `/api/barrios/{b}/avisos`) | 0,32–0,37 s (8/12/2026, 8 muestras); 0,27–0,28 s el 9/12 (mediana de 5 por ruta). Peor caso: Palermo con el filtro más amplio (522 avisos), 0,78 s hasta el primer byte antes del cierre y 0,40 s después (10/12, mediana de 15; el piso de red es 0,30 s) | ≤ 0,5 s | **Alerta:** `sonda.yml` cada 6 h (fase 8) |
| Cálculo del servidor por ruta, en local, con las bases reales (mediana de 6) | `/api/mapa/barrios` 74 ms; `/api/barrios` 15 ms; el resto ≤ 6 ms (8/12/2026). `/api/barrios/Palermo/avisos` con el filtro más amplio (522 avisos): 553 ms, y 101 ms después del cierre (10/12/2026) | ≤ 150 ms | Manual, con el script de la sección de abajo. Sin gate en la CI: la CI no tiene las bases reales ni las capas, y con la demo no se detecta nada (fase 8) |
| Corridas de «Alertas con Apify» en Make terminadas bien | 4 de 15 (27 %). Escenario **inactivo**; ninguna corrida del Actor desde el 9/11 (8/12/2026). Después del arreglo de D1: activo, primera corrida sana el 8/12/2026 18:15 UTC. Desde el arreglo: 4 de 5 bien, todas lanzadas a mano el 8/12 (la que falló es la de línea base, de 211 s). La primera programada es la del 10/12 17:58 UTC (10/12/2026). | ≥ 95 %, y una corrida buena cada 48 h | **Alerta:** `salud.yml` todos los días (y `salud.py` en la PC) avisa si el escenario está apagado o inválido, si no hay una corrida buena en 72 h (la frecuencia más un día) o si lo publicado no coincide con `make_escenarios.py`. El porcentaje se mide a mano con la API de Make |
| Duración de la corrida de alertas en Make (incluye el Actor) | Actor: p50 64 s, máximo 572 s (6 corridas del 9/11). Make: 76 s en una corrida normal y 211 s en la de línea base (8/12/2026) | ≤ 240 s hasta el 14/12, por el corte de la espera sincrónica. Desde el 14/12 Make lanza el Actor sin esperarlo: el escenario termina en segundos y el plazo de captura (180 s) acota el Actor | **Alerta:** desde el 14/12, `salud.py` revisa el webhook de Apify que devuelve el resultado a Make, no la duración |
| Costo del Actor de alertas | ~USD 0,004 por corrida (USD 0,025 en 6 corridas); de USD 0,002 a 0,006 en las corridas del 8/12 | ≤ USD 0,01 por corrida | Manual con la API de Apify (TECH-DEBT D6): no crece con las búsquedas |
| Créditos de Make en 30 días (todos los escenarios) | 94 de 1.000 (9/12/2026): 64 de «Alertas con Apify», 6 de «Búsquedas» y el resto de escenarios apagados | ≤ 800, el 80 % del plan Free | **Alerta:** `salud.yml` y `salud.py` (fase 5) |
| Búsquedas activas | 2 (última corrida del Actor, 8/12/2026) | ≤ 160, el 80 % del tope de 200 | **Alerta:** `salud.yml` y `salud.py` (fase 5) |
| Actor de analytics (ETL, EDA, inferencia) | 12 de 13 bien; p50 8 s, p95 67 s; USD 0,064 en total (20/11 al 7/12) | Sin límite, por ahora | — |
| Captura local (`actualizar.py`) | 20 corridas del 7/11 al 7/12: 4 `ok`, 14 `parcial` (RE/MAX con 403 en todas desde el 23/11), 0 `error`; Make avisado en 19 de 20 | Sin `error`; las `parcial` se explican | Historial `data/local/actualizaciones.jsonl` |

## Load Reality

- **Usuarios:** decenas esperados en los próximos meses, según el usuario el 8/12/2026. No hay medición de tráfico: el sitio es público desde el 8/12/2026.
- **Datos:**
  - `real.sqlite3` pesa 9,8 MB y `real-alquiler.sqlite3`, 8,7 MB;
  - la carpeta desplegada pesa unos 95 MB (14/12/2026; eran unos 60 MB al medirlo), con capas, delitos y radar;
  - 3.806 avisos de venta y 3.271 de alquiler en la captura consolidada del 8/11.
- **Búsquedas guardadas:** las altas pasan por el escenario «Búsquedas» de Make, que tuvo 6 ejecuciones del 9/11 al 7/12, todas bien. Hay 2 activas el 9/12/2026.
- **Tráfico web:** una visita transfiere unos 0,16 MB desde Vercel (página, `app.js`, estilos, `/api/barrios` y `/api/mapa/barrios`, comprimidos) y hace unas 6 llamadas. Los mosaicos del mapa salen de otro servidor.
- **Umbral de escalamiento** (auditoría, Horizonte 4): cobro o más de unas 100 búsquedas activas. La fase 5 lo precisa: Make Free se agota con unas 30 (Capacity Model).

## Capacity Model

Estimación de la fase 5 (9/12/2026), con los consumos medidos en Make y Apify. Los límites de Vercel salen de su documentación. Los de Make Free salen de reseñas del plan: conviene confirmarlos en la página de precios de Make antes de cambiar de plan.

**Qué consume cada pieza:**

- **Make, corrida de alertas** (cada 48 h, unas 15 por mes): **5 + 3·H + A** créditos hasta el 14/12, donde H son las búsquedas con avisos nuevos y A, el total de avisos. Con el webhook se estima **7 + 3·H + A**: 3 al lanzar el Actor y 4 en la ruta `corrida` (webhook, respuesta, fila de «Corridas» y lectura del dataset). Hay que confirmarlo con la primera corrida real.
- **Make, «Búsquedas»:** 4 créditos por alta, 4 por confirmación, 4 por baja y 3 por aviso de salud. Una persona nueva con su alerta confirmada gasta 8.
- **Apify:** el Actor captura una vez por operación (venta y alquiler), hasta `maxAvisosPorSitio` (100) por sitio, sin importar cuántas búsquedas haya. Cruzar los avisos con las búsquedas cuesta casi nada. **El costo es fijo:** de USD 0,002 a 0,006 por corrida, unos USD 0,1 por mes.
- **Duración:** crece con los avisos nuevos que hay que abrir (como mucho 100 por sitio y por operación) y con los correos que manda Make, uno por módulo. No crece con las búsquedas en sí.
- **Web en Vercel:** unas 6 llamadas y 0,16 MB por visita. El cálculo del servidor es de 5 a 75 ms por llamada.

**Topes fijos:**

| Tope | Valor | Qué pasa al llegar |
|---|---|---|
| Créditos de Make Free | 1.000 por mes | Make deja de correr los escenarios hasta el mes siguiente |
| Espera sincrónica de Apify | 300 s (ya no aplica desde el 14/12: Make no espera la corrida) | Make recibía un error y no leía el resultado. **Desde la fase 6** el Actor corta la captura a los 180 s (`actor_alertas.CAPTURE_BUDGET_S`): el sitio que no llegó queda detenido, sus avisos no se marcan vistos y salen en la corrida siguiente. Las alertas se demoran en vez de perderse (TECH-DEBT D8). Entra en vigor cuando se reconstruye el Actor |
| Ejecución en Make Free | 5 min | Make corta la corrida con los correos a medio mandar |
| Búsquedas por corrida | 200 (`actor_alertas.MAX_SEARCHES`, el mismo número en la búsqueda de Sheets de Make) | Sheets devuelve las primeras 200 y el resto queda sin alertas, sin ningún error. Es un resguardo propio, no un límite de Sheets: se sube al pasar a Make Core (ARCHITECTURE.md, Data & Storage Decisions) |
| Correos por día desde Gmail | unos 500 en una cuenta personal | Gmail rechaza los envíos y Make avisa al equipo por cada uno (bulkhead de la fase 7) |
| Vercel Hobby | 1 M de invocaciones, 4 h de CPU activa y 100 GB de transferencia por mes; **solo uso no comercial** | Se suspende la función hasta el mes siguiente |

**Escenarios.** Supuesto: en cada corrida, un 30 % de las búsquedas recibe avisos, 3 cada una.

| Búsquedas activas | Créditos de Make por mes | Web | Qué hacer |
|---|---|---|---|
| 10 | ~430 | Holgada | Nada |
| ~30 | ~1.000 | Holgada | **Primer cuello de botella:** pasar a Make Core (10.000 créditos, unos USD 10 a 16 por mes) o bajar la frecuencia. La alarma salta en 800 |
| 100 | ~3.600 | Holgada | Make Core. Una corrida con 30 correos y 90 filas se acerca a los 5 min de Make Free; con Core, el corte sube a 40 min |
| 160–200 | ~5.000–6.000 | Holgada | **Salta la alarma del tope de 200.** Rediseñar antes de llegar |
| 1.000 | ~27.000 | ~160.000 visitas por mes entran en Hobby | Rediseño: el Actor arma y manda los correos en un solo paso con un servicio de correo transaccional. Recién ahí conviene revisar si las búsquedas siguen en Sheets (fase 6: el almacén no es el cuello de botella). Si se cobra, Vercel Pro |

**Web:** no es un cuello de botella en ningún escenario. Con poco tráfico, casi toda visita cae en un arranque en frío (4,7 s, dentro del límite). Más usuarios lo mejoran, porque las instancias siguen tibias. No hace falta caché ni cambio de región.

Decidido el 9/12/2026: por ahora solo se documenta. Lo que se rompe con 100 o 1.000 búsquedas no se cambia mientras no haya usuarios; las alarmas de `salud.py` avisan antes de cada tope.

## Profile Findings

| Hotspot | Evidence (profiler/APM) | Suspected cause | Fix | Status |
|---|---|---|---|---|
| Arranque en frío de Vercel: 4,1 s | `curl`: la primera llamada tarda 4,1 s y las siguientes 0,33 s. En local, importar `precio_entorno.api` lleva 1,18 s y la copia más `create_app`, 0,13 s; la primera llamada a `/api/estado` lleva 0,44 s. | Arranque del runtime de Python en Vercel, más la importación de FastAPI, NumPy y Matplotlib, más el calentamiento de la primera llamada. La copia de las bases a `/tmp` pesa poco (0,13 s). | Importaciones diferidas y sacar Matplotlib de la ruta de arranque | **Cerrado sin cambio (fase 5):** dentro del límite en todos los escenarios; más tráfico baja la proporción de arranques en frío. `sonda.yml` avisa si pasa 5 s |
| Respuesta en caliente: 0,33 s | El cálculo del servidor es de 5 a 15 ms; el resto es red entre Argentina y la región de Vercel | Latencia de red, no código | Evaluar la región del despliegue | **Cerrado sin cambio (fase 5):** 0,27 s contra un límite de 0,5 s |
| `/api/mapa/barrios`: 74 ms | `TestClient` en local | Arma polígonos y agregados en cada pedido | Caché en memoria | **Cerrado sin cambio (fase 5):** 74 ms contra un límite de 150 ms; con 1.000 búsquedas el tráfico sigue lejos de pedirla |
| Escenario «Alertas con Apify» caído | API de Make: inactivo, 11 de 15 con error. 9 son `validateInputJSON` en `apify:runActorNew`; 2 son «API token is not valid». | Cuatro fallas encadenadas: token vencido en la conexión de Make, `contrato.py` ausente en la imagen, RE/MAX por defecto en el esquema y correo sin destinatario en una corrida sin avisos. Lo de `validateInputJSON` ya estaba resuelto desde el 15/11. | TECH-DEBT, «D1: causas y arreglo» | **Resuelto el 8/12/2026:** activo, Make en SUCCESS, Actor SUCCEEDED en 74 s y USD 0,0013 |
| Lista de avisos de un barrio sin tope: 0,78 s | `curl` a Vercel con Palermo y el filtro más amplio (522 avisos): 0,78 s hasta el primer byte. `cProfile` en local: 70 % en `comparables._parecidos`, que compara cada aviso con todos los del barrio, y 15 % en `ubicacion.quality`, que convertía el contorno a NumPy una vez por aviso. El resto es el serializador de FastAPI | Comparación O(n²) en cada pedido, aunque no depende del filtro | Índice de parecidos por ambientes y superficie, comparación guardada por aviso en `Bases` y `ubicacion.qualities` | **Resuelto en el cierre (10/12/2026):** de 553 a 101 ms en local. En Vercel, de 0,78 a 0,40 s hasta el primer byte (mediana de 15; el piso de red es 0,30 s) |

**Script de medición local** (para repetir la línea de base):

```python
import os, time, statistics, tempfile
os.environ['PRECIO_ENTORNO_TMP'] = tempfile.mkdtemp()
from precio_entorno import vercel_app
from fastapi.testclient import TestClient
c = TestClient(vercel_app.app)
for p in ['/api/estado', '/api/barrios', '/api/barrios/Caballito/avisos', '/api/mapa/barrios', '/api/busquedas']:
    t = []
    for _ in range(7):
        s = time.perf_counter(); c.get(p); t.append((time.perf_counter() - s) * 1000)
    print(p, round(t[0]), round(statistics.median(t[1:])))
```

## Optimization Ledger

| Change | Before | After | Verdict (keep/revert) | Date |
|---|---|---|---|---|
| Lista de avisos de un barrio: índice de parecidos, comparación guardada por aviso y todos los puntos ubicados de una vez (cierre) | Palermo con el filtro más amplio (522 avisos): mediana de 553 ms y primera llamada de 1.111 ms en local; 0,78 s hasta el primer byte en Vercel | Mediana de 101 ms y primera llamada de 296 ms en local. Mismo resultado: golden master sintético (`tests/comparables_golden.json`), los 13.495 avisos reales y las 96 respuestas de la ruta. En Vercel, 0,40 s hasta el primer byte (mediana de 15) | Keep | 2026-12-10 |
| Plazo de captura de 180 s en el Actor de alertas (D8) | Una corrida que pasaba los 300 s perdía sus alertas: Make no leía el dataset y los avisos ya estaban vistos | El sitio que no llega se detiene y sus avisos salen en la corrida siguiente; probado con un plazo vencido (`test_actor_alertas.py`). En producción desde el build 0.1.9 (10/12); todavía no cortó una corrida real | Keep | 2026-12-10 |
| «Mis búsquedas» en el navegador en la web publicada (D5) | Tabla compartida por todos los visitantes de una instancia, perdida al reciclarse | Ninguna escritura en Vercel; `/api/busquedas/coincidencias` reusa la lectura en caché de los avisos (una consulta por cambio de base) | Keep | 2026-12-10 |
| Alarmas de capacidad en `salud.py`: créditos de Make, duración de la corrida y búsquedas activas, al 80 % de cada tope | Los topes no estaban medidos, y la duración tenía un límite de 10 min que la plataforma no admite | 94 de 800 créditos, 76 s de 240 y 2 de 160 búsquedas (9/12/2026, en vivo) | Keep | 2026-12-09 |
