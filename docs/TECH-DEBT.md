# Technical Debt

Cola única de deuda técnica de Lüga para los recorridos sobre el código. Lo mantiene [ARCHITECTURE-OPTIMIZATION-PLAN.md](ARCHITECTURE-OPTIMIZATION-PLAN.md). Para el registro anterior (A1…, S1…, T1…), ver `docs/auditoria-integral.md` §5. Acá se suma lo nuevo y no se repite lo que ya está ahí.

## Debt Ledger

| Item | Location | Type | Risk | Effort | Priority | Status |
|---|---|---|---|---|---|---|
| **D1.** El flujo de alertas no funciona: el escenario «Alertas con Apify» (6964616) está inactivo, falló en 11 de 15 ejecuciones (9 por `validateInputJSON`, 2 por token inválido) y el Actor de alertas no corre desde el 9/11 | Make, escenario 6964616; cuenta 4 de Apify; `make_escenarios.alerts_blueprint` | Operación / integración | Alto: es la promesa del producto | M | 1 | Abierto: se arregla en un cambio aparte, antes de la fase 2 (decisión del 8/12/2026) |
| **D2.** La ejecución real de los escenarios de Make no tiene pruebas: solo se prueba el blueprint generado | `make_escenarios.py`, `tests/test_make_escenarios.py` | Red de seguridad | Alto | M | 1 | Abierto: junto con D1 |
| **D3.** RE/MAX responde 403 en todas las capturas desde el 23/11: las corridas quedan `parcial` | `inmobiliarias.py`, adaptador `remax` | Integración | Medio: falta una fuente de las cuatro | S–M | 2 | Abierto (ver auditoría, «RE/MAX, H1.2 y H1.8») |
| **D4.** El producto da 5/8 en PatternTree: C2 (202 datos fijos o archivos intermedios), C3 (23 funciones de `web/app.js`; `renderLeyenda` es O(n³)) y C4 (`.fit` fuera del Actor). La entrega da 8/8. | `web/app.js`, herramientas y análisis en `precio_entorno/` | Estructura | Bajo para la nota; medio para el mantenimiento | L | 3 | Abierto: fases 2 a 4 |
| **D5.** Una búsqueda guardada en Vercel vive solo mientras dure la instancia: se copia a `/tmp` y se pierde al reciclarse. El correo no depende de eso porque va por Make. | `vercel_app.writable_bases` | Diseño / datos | Medio con usuarios reales: la lista «mis búsquedas» se vacía | M | 2 | Fijado como está (`test_vercel_app.py`); se trata en la fase 6 |

## Smell Inventory

| Smell | Location | Refactoring | Status |
|---|---|---|---|

## Sprout / Wrap Register

Sin entradas. La fase 1 solo agregó pruebas y no tocó código de producción.

## Debt Budget & Broken-Windows Policy

Se define en la fase 8.

## Adopted Conventions

- Las pruebas de caracterización fijan lo que el código hace hoy. Si se encuentra un error, se fija tal como está, se anota acá y se corrige en un cambio aparte (decisión del 8/12/2026).
