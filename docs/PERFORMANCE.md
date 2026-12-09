# Performance

Estado medido de Lüga: líneas de base, límites, hallazgos y registro de antes y después. Lo mantiene el recorrido de [ARCHITECTURE-OPTIMIZATION-PLAN.md](ARCHITECTURE-OPTIMIZATION-PLAN.md). No hay APM: New Relic se descartó el 8/12/2026. Las mediciones salen de `curl`, de un script local con `TestClient` y de las APIs de Make y Apify, siempre en solo lectura.

## Baselines & Budgets

| Metric (p50/p95, throughput, cost) | Baseline (date) | Budget | Gate |
|---|---|---|---|
| Arranque en frío en Vercel: primer `GET /api/estado` después de un rato sin uso | 4,1 s (8/12/2026, 1 muestra desde Argentina); 4,72 s el 9/12 | ≤ 5 s | **Alerta:** `sonda.yml` cada 6 h; el límite vive en `sonda.py` (fase 8) |
| Respuesta en caliente en Vercel (`/api/estado`, `/api/barrios`, `/api/barrios/{b}/avisos`) | 0,32–0,37 s (8/12/2026, 8 muestras); 0,27–0,28 s el 9/12 (mediana de 5 por ruta) | ≤ 0,5 s | **Alerta:** `sonda.yml` cada 6 h (fase 8) |
| Cálculo del servidor por ruta, en local, con las bases reales (mediana de 6) | `/api/mapa/barrios` 74 ms; `/api/barrios` 15 ms; el resto ≤ 6 ms (8/12/2026) | ≤ 150 ms | Manual, con el script de la sección de abajo. Sin gate en la CI: la CI no tiene las bases reales ni las capas, y con la demo no se detecta nada (fase 8) |
| Corridas de «Alertas con Apify» en Make terminadas bien | 4 de 15 (27 %). Escenario **inactivo**; ninguna corrida del Actor desde el 9/11 (8/12/2026). Después del arreglo de D1: activo, primera corrida sana el 8/12/2026 18:15 UTC. | ≥ 95 %, y una corrida buena cada 48 h | **Alerta:** `salud.yml` todos los días (y `salud.py` en la PC) avisa si el escenario está apagado o inválido, si no hay una corrida buena en 72 h (la frecuencia más un día) o si lo publicado no coincide con `make_escenarios.py`. El porcentaje se mide a mano con la API de Make |
| Duración del Actor de alertas | p50 64 s, máximo 572 s (6 corridas del 9/11) | ≤ 10 min | Manual con la API de Apify (sin alerta: TECH-DEBT D6) |
| Costo del Actor de alertas | ~USD 0,004 por corrida (USD 0,025 en 6 corridas) | ≤ USD 0,01 por corrida | Manual con la API de Apify (sin alerta: TECH-DEBT D6) |
| Actor de analytics (ETL, EDA, inferencia) | 12 de 13 bien; p50 8 s, p95 67 s; USD 0,064 en total (20/11 al 7/12) | Sin límite, por ahora | — |
| Captura local (`actualizar.py`) | 20 corridas del 7/11 al 7/12: 4 `ok`, 14 `parcial` (RE/MAX con 403 en todas desde el 23/11), 0 `error`; Make avisado en 19 de 20 | Sin `error`; las `parcial` se explican | Historial `data/local/actualizaciones.jsonl` |

## Load Reality

- **Usuarios:** decenas esperados en los próximos meses, según el usuario el 8/12/2026. No hay medición de tráfico: el sitio es público desde el 8/12/2026.
- **Datos:**
  - `real.sqlite3` pesa 9,8 MB y `real-alquiler.sqlite3`, 8,7 MB;
  - la carpeta desplegada pesa unos 60 MB, con capas, delitos y radar;
  - 3.806 avisos de venta y 3.271 de alquiler en la captura consolidada del 8/11.
- **Búsquedas guardadas:** las altas pasan por el escenario «Búsquedas» de Make, que tuvo 6 ejecuciones del 9/11 al 7/12, todas bien.
- **Umbral de escalamiento** (auditoría, Horizonte 4): cobro o más de unas 100 búsquedas activas.

## Profile Findings

| Hotspot | Evidence (profiler/APM) | Suspected cause | Fix | Status |
|---|---|---|---|---|
| Arranque en frío de Vercel: 4,1 s | `curl`: la primera llamada tarda 4,1 s y las siguientes 0,33 s. En local, importar `precio_entorno.api` lleva 1,18 s y la copia más `create_app`, 0,13 s; la primera llamada a `/api/estado` lleva 0,44 s. | Arranque del runtime de Python en Vercel, más la importación de FastAPI, NumPy y Matplotlib, más el calentamiento de la primera llamada. La copia de las bases a `/tmp` pesa poco (0,13 s). | Fase 5, si hace falta: importaciones diferidas y sacar Matplotlib de la ruta de arranque | Abierto (dentro del límite) |
| Respuesta en caliente: 0,33 s | El cálculo del servidor es de 5 a 15 ms; el resto es red entre Argentina y la región de Vercel | Latencia de red, no código | Fase 5: evaluar la región del despliegue | Abierto (dentro del límite) |
| `/api/mapa/barrios`: 74 ms | `TestClient` en local | Arma polígonos y agregados en cada pedido | Fase 5: caché en memoria | Abierto (dentro del límite) |
| Escenario «Alertas con Apify» caído | API de Make: inactivo, 11 de 15 con error. 9 son `validateInputJSON` en `apify:runActorNew`; 2 son «API token is not valid». | Cuatro fallas encadenadas: token vencido en la conexión de Make, `contrato.py` ausente en la imagen, RE/MAX por defecto en el esquema y correo sin destinatario en una corrida sin avisos. Lo de `validateInputJSON` ya estaba resuelto desde el 15/11. | TECH-DEBT, «D1: causas y arreglo» | **Resuelto el 8/12/2026:** activo, Make en SUCCESS, Actor SUCCEEDED en 74 s y USD 0,0013 |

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
