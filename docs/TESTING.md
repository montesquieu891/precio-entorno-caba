# Testing

Red de seguridad de Lüga: qué comportamiento está fijado por pruebas y dónde quedan huecos. Lo mantiene el recorrido de [ARCHITECTURE-OPTIMIZATION-PLAN.md](ARCHITECTURE-OPTIMIZATION-PLAN.md). Los encabezados quedan en inglés porque la skill los usa para ubicarse.

## Test Strategy

- **Python:** `python -m unittest discover -s tests -v`. Al 8/12/2026, después de la fase 4: 379 pruebas, todas en verde.
- **JS:** `node --test tests/*.cjs`. Al 8/12/2026, después de la fase 4: 59 pruebas, todas en verde.
- **Sin red ni plataforma:**
  - los sitios de las inmobiliarias se reemplazan por funciones ficticias (`fake_site`, `site`);
  - el SDK de Apify, por un `Actor` ficticio (`tests/test_actor_main.py`);
  - el webhook de Make, por un `post` inyectado.
- **Caracterización:** las pruebas nuevas de la fase 1 fijan lo que el código **hace hoy**, no lo que debería hacer. Si una falla durante un refactor, el refactor cambió el comportamiento.
- **Cobertura de los tres flujos críticos:** 92 % de las sentencias (coverage.py, 8/12/2026). Antes de la fase 1 era 89 %.

## Safety Net Map

| Module | Pinned behaviors | Test files | Gaps |
|---|---|---|---|
| `actor_main.py` (entrada del Actor de alertas) | Entrada inválida: deja `OUTPUT` con el error y falla. Lee los vistos por operación (`None` en la primera corrida). Publica **antes** de guardar los vistos. Resumen en `OUTPUT` y mensaje de estado. Si `estado` es `error`, termina en FAILED sin publicar. | `test_actor_main.py` (nuevo) | Línea final `asyncio.run` (96 %) |
| `actor_alertas.py` (núcleo del Actor) | Validación de la entrada. Primera corrida como línea de base. Sitio bloqueado da `parcial`. Falla inesperada sin tocar los vistos. Entrega «al menos una vez». **Desde el 8/12:** la entrada como llega de Make (blueprint más valores por defecto del esquema) es válida. **Desde el 10/12:** con el plazo vencido, el sitio que no llegó queda detenido sin marcar vistos y sus avisos salen en la corrida siguiente; la línea de base no tiene plazo. | `test_actor_alertas.py` | 5 sentencias de validación (96 %) |
| Imagen del Actor de alertas (`.actor/`) | **Desde el 8/12:** los archivos que se suben a Apify se importan solos, sin el resto del repositorio | `test_apify_alertas.py` | `actor_main` no se importa ahí, porque necesita el SDK de Apify |
| Escenario de alertas en Make (blueprint) | Criterios sin mail, registro de cada corrida, aviso de falla. **Desde el 8/12:** sin correo cuando no hay avisos («Hay avisos», «Con mail»). | `test_make_escenarios.py` | La ejecución real en Make (TECH-DEBT, D2) |
| `inmobiliarias.py` (captura) | Adaptadores por sitio, `robots.txt`, bloqueo ante 403, ventana de recientes | `test_inmobiliarias.py`, `test_mob.py`, `test_clarin.py`, `test_robots.py` | 57 sentencias (89 %), sobre todo ramas de HTML raro |
| `make_webhook.py` y `alertas.py` | Cuerpo de la corrida, correo por búsqueda, reintento y resumen sin lanzar. **Desde el 8/12:** el dominio de las alertas vive en `alertas.py`; solo los enlaces http(s) absolutos se vuelven enlace. | `test_make_webhook.py`, `test_actualizar.py` | 5 sentencias (94 %) |
| Contratos entre archivos (fase 2) | Cadena web → Make → planilla → Actor → correo; esquema del Actor ↔ `parse_input`; imports de la web ↔ dependencias de Vercel; versiones del Actor ↔ producto; la imagen no lleva `make_webhook`. Ver ARCHITECTURE.md, «Contratos entre archivos». | `test_cadena_make.py`, `test_actor_alertas.py`, `test_vercel_app.py`, `test_apify_alertas.py` | Blueprints publicados en Make ↔ código |
| `vercel_app.py` (arranque en Vercel) | Copia a `/tmp` solo las bases que faltan, sin pisar la copia de la instancia. Sin bases de origen, no copia nada. App publicada sin `/api/docs` ni OpenAPI. `MPLCONFIGDIR` en `/tmp`. Crea la demo. **Desde el 10/12:** búsquedas en el navegador; el paquete de `preparar_vercel.py` no lleva las búsquedas locales. | `test_vercel_app.py`, `test_api.py` (búsquedas en el navegador), `test_web_busquedas.cjs` | — (100 %) |
| `servidor/` y `rutas/` (API) | Comparación, avisos, parecidos, delitos, mapa, movilidad, búsquedas, seguridad, caché HTTP | `test_api.py`, `test_movilidad.py`, `test_concentracion.py` y otras | `contexto.py` 8 sentencias, `delitos.py` 7 |
| `actualizar.py` (captura local) | Alertas solo por ID nuevo. Fallo de inferencia sin deshacer la importación. Barrido semanal. **Nuevo:** un fallo de captura vuelve con `estado: error`, se registra en el historial y se envía a Make. La inferencia en alquiler se informa como no admitida. Corridas ficticias para Make. La CLI se niega sin `--autorizacion-confirmada` y `--probar-make` sin webhook. | `test_actualizar.py` | `main()` con captura real (82 %) |
| `store.py` | Base SQLite, búsquedas, alertas, vigencia | `test_vigencia.py`, `test_api.py` y otras | — (100 %) |
| `salud.py` (monitor de salud) | Chequeos de frescura y de estado | `test_salud.py` | 24 sentencias (81 %), salida de la CLI |
| `web/app.js` | Comparación, delitos, mapa, necesidades, precios, zona. **Desde el 8/12:** leyenda con golden master de 84 estados. | `test_web_*.cjs`, `test_web_leyenda.cjs` + `leyenda_golden.json` | Las 23 funciones con bucles anidados que marca PatternTree (C3) no tienen todas una prueba directa |

## Characterization Backlog

- [x] `web/app.js`: `renderLeyenda` quedó fijada con un golden master de 84 estados antes de partirla (8/12/2026, fase 4).
- [ ] `web/app.js`: las otras funciones que marca C3, y `conectarEventos`, `prepararMapa` y `renderFicha`, antes de partirlas. Mismo método: golden master. Riesgo medio. Prioridad 3.
- [ ] `salud.py`: la salida de la CLI (líneas 166-185). Riesgo bajo. Prioridad 3.
- [ ] `actualizar.main()` con una captura real simulada de punta a punta. Riesgo bajo, porque `update()` ya está fijado. Prioridad 3.
- [x] Escenarios de Make: se fijaron las tres fallas de D1 (imagen, entrada y corrida sin avisos) el 8/12/2026. La ejecución real en Make sigue sin pruebas: la vigila `salud.py` (TECH-DEBT, D2).

## CI Gates

- `.github/workflows/pruebas.yml`: las dos suites en cada PR. Las pruebas de caracterización nuevas entran solas por `discover`.
- `tests/test_puntos_de_entrada.py` (C1), `tests/test_bucles_anidados.py` (C3) y `tests/test_codigo_muerto.py` (C8): controles estructurales.
- `.github/workflows/patterntree.yml`: el analizador de la docente. Es informativo, no bloquea.
- Piso de cobertura del 90 % en `actor_alertas`, `actor_main`, `alertas`, `contrato`, `matching`, `make_webhook` y `servidor/recursos` (`pruebas.yml`, desde la fase 4), y en `ajustes` desde la fase 8. `contrato` está justo en 90 %: una rama nueva sin prueba la hace fallar.
- **Alertas programadas (fase 8), no bloquean PRs.** Si un límite se rompe, el workflow falla y GitHub avisa por correo:
  - `.github/workflows/salud.yml`, todos los días a las 9:00: `salud.py --sin-historial` revisa los escenarios de Make, la corrida buena en 72 h, que los blueprints publicados coincidan con `make_escenarios.py` y, desde la fase 5, la capacidad: créditos de Make, duración de la corrida y búsquedas activas. Necesita los secretos `MAKE_API_TOKEN`, `MAKE_EQUIPO_EMAIL` y `APIFY_ALERTAS_TOKEN`.
  - `.github/workflows/sonda.yml`, cada 6 h: `sonda.py` mide el arranque en frío (≤ 5 s) y la respuesta en caliente (≤ 0,5 s) de Vercel.
  - Las prueban `test_salud`, `test_sonda`, `test_ajustes` y la prueba de `drift` en `test_make_escenarios`, sin red.
- Los tiempos del servidor (≤ 150 ms) no son un gate de la CI: la CI no tiene las bases reales ni las capas (decisión de la fase 8).
