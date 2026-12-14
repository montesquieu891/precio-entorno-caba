# Reliability

Estado de la resiliencia de Lüga ante sus dependencias externas. Lo arma la fase 7 de la revisión de arquitectura (`docs/ARCHITECTURE-OPTIMIZATION-PLAN.md`). Los encabezados quedan en inglés porque la skill los usa para ubicarse; el contenido va en español.

**Puntaje (release-it, 8/12/2026): de 2/8 a 3/8.** Fase 8 (9/12/2026): **4/8 desde el 10/12**, cuando `salud.yml` corrió en verde con sus secretos: los health checks ya no dependen de la PC.
- Pasan: timeouts en toda llamada saliente; despliegue sin corte (Vercel, y el Actor toma `latest`); bulkheads en los caminos de alertas (sitio, operación y, desde la fase 7, correo por búsqueda).
- Fallan: circuit breaker con medio abierto (el de Make no se cierra solo), correlación entre web, Make y Actor, prueba de carga y práctica de fallas.

## Integration-Point Audit

| Dependency | Timeout | Circuit breaker | Bulkhead | Retry policy | Status |
|---|---|---|---|---|---|
| Make «Alertas con Apify» (programado cada 48 h) → Actor de alertas | Actor: 900 s (`defaultRunOptions`); el Actor corta su captura a los 180 s y lo que falta sale en la corrida siguiente. **Desde el 14/12:** Make lanza el Actor sin esperarlo y el resultado vuelve por un webhook de Apify a la ruta `corrida` del escenario de búsquedas (D8, sin corte de 300 s) | `maxErrors: 3` apaga el escenario y no vuelve solo. **Desde la fase 7:** `salud.py` avisa si no hay una ejecución buena en 72 h; **desde el 14/12**, también si falta el webhook de Apify o falló su última entrega (Apify reintenta la entrega varias veces) | **Desde la fase 7:** el correo y la fila de Sheets de cada búsqueda tienen manejador «Ignorar»; un correo que falla avisa al equipo y no frena a las otras | Ninguno: la próxima corrida es a las 48 h | Arreglado el 8/12 (republicado y verificado: 14 módulos, válido, activo) |
| Conexión de Make con Apify (token) | — | — | — | — | Riesgo: venció en D1 sin aviso. Lo detecta el chequeo de 72 h; no hay forma de renovarlo automáticamente |
| Make «Búsquedas» (webhook de altas desde la web) | 8 s (`WEBHOOK_TIMEOUT_S`) | No hace falta con esta carga | — | Sin reintento: falla rápido y la web dice «Probá de nuevo más tarde» | Aceptado: el usuario ve el error y nada queda a medias |
| Portales (`inmobiliarias.py`, scrapling) | 30 s, 1 reintento | Un 401/403/407/429/503 detiene ese sitio en la corrida (`Blocked`); `salud.py` avisa si lleva 2 corridas detenido | Por sitio y por operación | 1 reintento de scrapling, tope de 2.000 pedidos | Bien. RE/MAX salió de la lista el 7/12 (403 desde el 17/11) |
| Aviso de `actualizar.py` a Make | 20 s | — | — | 1 reintento con espera | Bien (Make avisado en 19 de 20 corridas) |
| API de Make y de Apify desde scripts (`make_escenarios`, `apify_client`, `apify_analytics`) | 120 s, 40 s, 60–300 s | — | — | Sin reintento | Bien: son herramientas manuales |
| OpenAI (`preferencias.py`) | 10 s | — | — | Sin reintento; ante error vuelve a la interpretación local | Bien |
| Radar de notas (`radar.py`) | 30 s | — | — | Reintentos ante red, 429 y 5xx, con pausa por sitio | Bien |

## Query & Resource Findings

- [ ] IDs vistos del Actor de alertas (`vistos-{operación}` en el almacén de Apify): crecen sin tope porque se guardan también los descartados. Con unos 7.000 avisos y su recambio, el registro tarda años en acercarse al límite de 9 MB. Recortar a los vistos en los últimos N meses. (Claude; baja.)
- [x] Timeout del Actor de alertas (900 s) por encima del límite de PERFORMANCE.md (10 min). Resuelto en las fases 5 y 6: el límite pasó a 240 s y el Actor corta la captura a los 180 s, así que el timeout de 900 s ya no decide nada.
- La lista de avisos de un barrio no se pagina: la acota el catálogo, no los usuarios. Se optimizó en el cierre (PERFORMANCE.md, Optimization Ledger).
- Hoja «Alertas» y «Corridas» en Sheets: crecen una fila por alerta y por corrida. Sin acción mientras la carga sea de decenas de usuarios.

## Health Checks & Metrics

- `salud.py` (después de cada captura y los lunes con el radar), con aviso al equipo por Make:
  - historial de `actualizar`: corrida que termine bien en 3 días, sitios detenidos, avisos sin ver;
  - escenarios de Make activos y válidos;
  - **desde la fase 7:** el escenario de alertas terminó bien hace menos de 72 h (desde la fase 8, la frecuencia de Make más un día);
  - **desde la fase 8:** los blueprints publicados en Make coinciden con `make_escenarios.py` (tipo, mapeo y filtro de cada módulo).
- Correo al equipo cuando el Actor de alertas no termina en `SUCCEEDED`, y **desde la fase 7** cuando no sale el correo de una búsqueda.
- Registro de cada corrida (estado, mensaje, ID y costo) en la hoja «Corridas».
- [x] `salud.py` corría solo con la PC prendida. Desde la fase 8 también corre todos los días en GitHub Actions (`salud.yml`, `--sin-historial`). Los secretos `MAKE_API_TOKEN`, `MAKE_EQUIPO_EMAIL` y `APIFY_ALERTAS_TOKEN` se cargaron el 10/12/2026, y la corrida manual terminó «sin problemas».
- [ ] Sin correlación entre el alta en la web, la fila de Sheets y la corrida del Actor más allá del ID de búsqueda. Suficiente con esta carga. (Baja.)
- [x] Duración de la web en producción: `sonda.yml` mide cada 6 h el arranque en frío y la respuesta en caliente contra sus límites. Es una alerta por síntoma, no RED completo: tasa y errores por ruta siguen sin medirse, y con esta carga alcanza (fase 8).

## Deploy vs Release

- Web: Vercel publica cada despliegue de forma atómica y permite volver al anterior al instante.
- Actor de alertas: Make corre el build `latest`; un build roto se ve en la próxima corrida (correo al equipo). Volver atrás es reconstruir la versión anterior.
- Escenarios de Make: `make_escenarios actualizar-*` guarda el blueprint vigente en `data/local` antes de reemplazarlo (respaldo del 8/12: `make-alertas-20261208-1649.json`).
- Sin feature flags: con este tamaño no hacen falta.
