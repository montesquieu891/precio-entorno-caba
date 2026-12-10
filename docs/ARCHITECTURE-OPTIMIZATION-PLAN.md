# Architecture Optimization Plan

Plan de la revisión de arquitectura de largo plazo de Lüga. Lo arma y lo mantiene la skill `architecture-optimization`. Este archivo permite retomar el recorrido en otra sesión. Los encabezados quedan en inglés porque la skill los usa para ubicarse. El contenido va en español.

## Context

- **Inicio:** 8/12/2026.
- **Qué hace el sistema:** Lüga sigue este flujo: preferencias → comparación de barrios → búsqueda guardada → alerta por aviso nuevo.
  - Fuentes: catálogo autorizado de avisos vigentes y Mapa del Delito de CABA.
  - Partes: API FastAPI con web en Vercel (`precio_entorno/vercel_app.py`), Actor de alertas y Actor de analytics en Apify, Make como orquestador, y captura local con `actualizar.py` desde una tarea de Windows.
- **Alcance elegido:** el producto entero, con mirada de largo plazo.
  - La entrega para la docente (`montesquieu891/luga-actor-analytics`) ya da **8/8** en PatternTree (CI del 8/12/2026, corrida 47998329683).
  - El repositorio del producto da **5/8**:
    - C2: 202 hallazgos de datos fijos o archivos intermedios;
    - C3: 23 funciones con bucles anidados, todas en `web/app.js`, la peor `renderLeyenda` con O(n³);
    - C4: llamadas `.fit` fuera del Actor.
  - Esos tres criterios entran como deuda, no como objetivo de nota.
- **Qué se descartó:** no se vuelven a proponer
  - H1.9 (respaldo de `data/raw`): descartado el 7/12/2026;
  - New Relic u otra herramienta de monitoreo paga: descartado el 8/12/2026.
- **Dolor declarado:**
  - fallas de Apify o de Make;
  - nada concreto de velocidad: no hay quejas ni mediciones.
- **Evidencia disponible:**
  - historial de corridas de Apify y de ejecuciones de Make;
  - logs de Vercel;
  - suite de pruebas: 354 de Python y 50 de JS;
  - PatternTree en la CI.
  - No hay APM ni latencias medidas.
- **Carga:** decenas de usuarios esperados en los próximos meses. Todavía no hay números medidos.
- **Flujos críticos en alcance:**
  1. **Alertas:** Make (programado) → búsquedas activas de Sheets → Actor de alertas en Apify → correo por persona.
  2. **Web en Vercel:** arranque de instancia (copia unos 60 MB de bases a `/tmp`), comparación de barrios, alta de búsqueda guardada (webhook de Make).
  3. **Captura local:** `actualizar.py`, que actualiza las bases reales y vuelve a desplegar.
- **Antecedente:** `docs/auditoria-integral.md` (7/12/2026). Este plan parte de sus hallazgos y del roadmap de §6 y §8, y no los repite.
- **Modo:** skills-installed. Las skills de cada fase están disponibles.

## Phase Status
| Phase | Skill | Status | Artifact | Date |
|---|---|---|---|---|
| 1 | working-with-legacy-code | done | TESTING.md, TECH-DEBT.md, PERFORMANCE.md | 2026-12-08 |
| 2 | clean-architecture | done | ARCHITECTURE.md | 2026-12-08 |
| 3 | software-design-philosophy | done | TECH-DEBT.md | 2026-12-08 |
| 4 | refactoring-patterns | done | TECH-DEBT.md, TESTING.md | 2026-12-08 |
| 5 | system-design | done | PERFORMANCE.md, ARCHITECTURE.md, TECH-DEBT.md | 2026-12-09 |
| 6 | ddia-systems | done | ARCHITECTURE.md, PERFORMANCE.md, TECH-DEBT.md | 2026-12-10 |
| 7 | release-it | done | RELIABILITY.md | 2026-12-08 |
| 8 | pragmatic-programmer | done | PERFORMANCE.md, TECH-DEBT.md, TESTING.md, RELIABILITY.md | 2026-12-09 |
| Cierre | architecture-optimization | done | PERFORMANCE.md, ARCHITECTURE.md, RELIABILITY.md, TECH-DEBT.md | 2026-12-10 |
Statuses: pending · in-progress · awaiting-evidence · done · deferred: <reason> · skipped: <reason>

## Key Decisions
| Date | Phase | Decision | Rationale |
|---|---|---|---|
| 2026-12-08 | Intake | Alcance: el producto entero, con mirada de largo plazo. Los C2, C3 y C4 del producto quedan como deuda. | La entrega ya da 8/8 en PatternTree. Lo que falta es que el producto sea fácil de cambiar y estable. |
| 2026-12-08 | Intake | En esta etapa se hacen las fases 1 a 4. Las 5 a 8 quedan pendientes en el plan. | Primero dejar el código seguro de cambiar. No hay dolor de velocidad medido. |
| 2026-12-08 | Intake | Sin herramienta de APM. La medición de la fase 1 usa logs de Vercel, historial de Apify y Make, y mediciones locales. | New Relic se descartó el 8/12/2026. |
| 2026-12-08 | 1 | Flujos fijados: entrada del Actor de alertas, arranque en Vercel y fallos de `actualizar.py`. Hay 12 pruebas nuevas de caracterización, y la cobertura de los tres flujos pasa del 89 % al 92 %. | Eran los huecos medidos con coverage.py: `actor_main` y `vercel_app` estaban al 0 % y `actualizar` al 59 %. |
| 2026-12-08 | 1 | Se aprueban los límites de PERFORMANCE.md: arranque en frío ≤ 5 s, en caliente ≤ 0,5 s, servidor ≤ 150 ms, alertas OK ≥ 95 % y al menos una cada 48 h, Actor de alertas ≤ 10 min y ≤ USD 0,01. Ninguno bloquea la CI por ahora. | La velocidad no es un dolor; la confiabilidad de las alertas sí. |
| 2026-12-08 | 1 | El flujo de alertas caído (D1) se arregla en un cambio aparte, antes de la fase 2. No se mezcla con la reestructuración. | Es la promesa del producto y el dolor declarado. La regla de la fase 1 es anotar, no arreglar de paso. |
| 2026-12-08 | D1 | Se reinició la línea de base de vistos antes de reactivar el escenario: la primera corrida no mandó el atraso del 9/11 al 8/12. | Avisos de un mes, algunos ya dados de baja, no son «avisos nuevos» para quien los recibe. |
| 2026-12-08 | D1 | `sitios` queda sin valor por defecto en `input_schema.json`: el código (`DEFAULT_SITES`) es la única fuente. | El valor duplicado se desfasó y frenó todas las corridas. |
| 2026-12-08 | D1 → fase 2 | Las fallas 2 y 3 de D1 (dos archivos que deberían decir lo mismo y se separaron) entran a la fase 2 como patrón para buscar en todo el producto. | Es la causa raíz y no un caso aislado. |
| 2026-12-08 | 2 | Grafo medido: sin ciclos, 7/10 en clean-architecture. Se arreglan ahora los contratos entre archivos (cinco pruebas nuevas, entre ellas la cadena de Make de punta a punta) y el dominio de las alertas sale de `make_webhook` a `alertas.py`. V1, V3, V4, V5 y V6 quedan anotadas en ARCHITECTURE.md. | El dolor declarado son las fallas de Apify y Make; D1 vino de archivos desfasados. |
| 2026-12-08 | 2 | Ningún proveedor se envuelve detrás de una interfaz propia en esta pasada. | Make, Apify y scrapling ya están en un módulo cada uno. |
| 2026-12-08 | 2 | Regla: un valor que vive en dos archivos tiene una sola fuente o una prueba que compara los dos lados. | Es la causa raíz de D1. |
| 2026-12-08 | 3 | Se consolidan las monedas por operación (fuente única en el contrato y prueba contra la web), `money` y `Contexto`, que se parte en `Capas`, `Bases` y `Delitos`. Puntaje de 7,5 a 9/10. | Eran las dos preguntas que fallaban: un módulo sin descripción en una oración y una decisión filtrada. |
| 2026-12-08 | 3 | V1 queda aceptada: la inferencia sigue en `actores/analytics/src`. | Es la única fuente del modelo y C5 exige que el artefacto viva ahí. |
| 2026-12-08 | 4 | Alcance: Extract Method en `actor_alertas.run` y `actualizar.update`, y `renderLeyenda` partida con un golden master antes. Los bucles anidados de JS (C3) y las listas largas de parámetros quedan anotados. Puntaje de 7 a 8/10. | Son las funciones largas de los caminos críticos. C3 del producto es deuda decidida en la entrevista. |
| 2026-12-08 | 4 | La CI exige un 90 % de cobertura en los siete módulos críticos. | Hoy nada avisaba si una función nueva entraba sin pruebas. |
| 2026-12-08 | 5–7 | La fase 7 va antes que la 5 y la 6 (el usuario lo dejó a criterio de Claude). Las 5 y 6 siguen pendientes. | Las métricas de velocidad están dentro de su límite; el dolor declarado son las fallas de Apify y Make. |
| 2026-12-08 | 7 | Se arreglan dos cosas: `salud.py` avisa si las alertas no terminan bien en 72 h, y en Make un correo que falla avisa al equipo sin frenar la corrida (republicado y verificado). Puntaje de 2 a 3/8. | Son las dos formas en que el escenario murió en silencio (D1 y el 8/12). |
| 2026-12-08 | 7 | La fase se cierra sin métricas RED en producción: pasan a la fase 8. `salud.py` en GitHub Actions queda anotado. | Con decenas de usuarios y todo dentro del límite, medir a mano alcanza por ahora. |
| 2026-12-09 | 8 | La fase 8 va antes que la 5 y la 6. Claude siguió su recomendación: la pregunta se cortó y el usuario dijo «sigue». | Toma lo que dejó la fase 7 (salud en Actions, blueprints, métricas). |
| 2026-12-09 | 8 | Los límites de tiempo son alertas programadas (`sonda.yml` cada 6 h y `salud.yml` diario), no gates que bloqueen PRs. | La CI no tiene las bases reales ni las capas; con la demo, una prueba de tiempos no detecta nada. |
| 2026-12-09 | 8 | Se arregla el conocimiento duplicado: una sola lectura del `.env`, el ID del Actor en un lugar, las 72 h derivadas de la frecuencia de Make y la comparación diaria de los blueprints. Política de deuda: cada PR arregla lo chico o lo anota. Puntaje de 5/7 a 6/7. | El lector del `.env` de Make no miraba el entorno: era lo que impedía correr `salud.py` en Actions. |
| 2026-12-09 | 8 | El sitio de Vercel es público también en modo real desde el 8/12, por decisión del usuario. Se corrigió `despliegue-vercel.md`. | La auditoría lo encontró abierto y el documento decía lo contrario. |
| 2026-12-09 | 5 | Modelo de capacidad en PERFORMANCE.md. El primer cuello de botella son los créditos de Make Free, con unas 30 búsquedas; hay un tope fijo de 200; la web no limita en ningún escenario. Se agregan tres alarmas a `salud.py` al 80 % de cada tope (créditos, duración y búsquedas). Lo de 100 y 1.000 búsquedas solo se documenta. Puntaje de 5 a 9/10. | Las preguntas que fallaban eran requisitos, estimación y estrategia de datos. La redundancia (Make, Gmail y una sola cuenta) queda aceptada. |
| 2026-12-10 | 6 | Cada dato tiene su fuente de verdad documentada (ARCHITECTURE.md, Data & Storage Decisions). En la web publicada, «mis búsquedas» pasa al navegador (D5). La hoja de Make sigue siendo la fuente de las alertas por correo y el 200 se sube con Make Core. El Actor tiene un plazo de captura de 180 s (D8). Puntaje de 5,7 a 8,5/10. | Fallaban tres preguntas: una copia que se escribía sin estrategia de réplica (la de Vercel), la fuente de verdad mezclada con datos derivados, y la falla no probada (D8). Sigue sin probarse en producción el corte por plazo. |
| 2026-12-10 | Cierre | Lista de salida revisada. Se cumple salvo un punto: la lista de avisos de un barrio no tiene tope, y con el filtro más amplio de Palermo (522 avisos) tardaba 0,78 s en Vercel. Se optimiza sin cambiar el resultado: índice de parecidos por ambientes y superficie, comparación guardada por aviso y todos los puntos ubicados de una vez. En local baja de 553 a 101 ms. No se pagina. | Lo eligió el usuario. El tamaño de la lista lo pone el catálogo (unos 700 avisos por barrio como máximo), no la cantidad de usuarios. Paginar cambiaba la API y la interfaz. |
| 2026-12-10 | Cierre | Recorrido cerrado. Lo abierto pasa a TECH-DEBT.md y PERFORMANCE.md. La corrida de alertas del 10/12 la verifica una tarea programada a las 15:30. Si hace falta otro recorrido, se sugiere `remove-technical-debt` para D3 y D4. | La lista de salida de la skill pide que nada quede solo en el plan. |
| 2026-12-09 | 5 | El límite de duración de la corrida de alertas baja de 10 min a 240 s. Una corrida que pasa los 300 s pierde sus alertas: queda como TECH-DEBT D8. | Make espera al Actor en modo sincrónico, y Apify corta esa espera a los 300 s. |

## Next Actions
- [x] Confirmar el plan de fases con el usuario (8/12/2026: confirmado; rama `arquitectura-largo-plazo`).
- [x] Fase 1: flujos fijados y línea de base medida (8/12/2026).
- [x] D1: escenario «Alertas con Apify» arreglado y activo (8/12/2026). Tenía cuatro fallas encadenadas; ver TECH-DEBT, «D1: causas y arreglo».
- [ ] Verificar que la corrida programada del 10/12/2026 termine bien en Make y en Apify. La lee la tarea programada `verificar-alertas-lugga-20261210` (10/12, 15:30, sin cambiar nada). Pasa a TECH-DEBT D8.
- [x] Fase 2 (clean-architecture): dependencias mapeadas, violaciones en ARCHITECTURE.md y contratos entre archivos con prueba (8/12/2026).
- [x] Reconstruir el Actor de alertas cuando se integre la rama: la imagen nueva copia `alertas.py` en vez de `make_webhook.py` (10/12/2026: build 0.1.9).
- [x] Que `salud.py` compare los blueprints publicados en Make con `make_escenarios.py` (9/12/2026: búsquedas, 13 módulos, y alertas, 14, sin diferencias).
- [x] Fase 3 (software-design-philosophy): monedas, `money` y `Contexto` consolidados; V1 aceptada (8/12/2026).
- [x] Fase 4 (refactoring-patterns): `run`, `update` y `renderLeyenda` refactorizadas, y piso de cobertura en la CI (8/12/2026).
- [x] Fases 1 a 4 terminadas (lo pactado en la entrevista). Decidido el 8/12: la fase 7 va primero. Se preguntaba si la fase 7 (resiliencia ante Apify y Make) va antes que la 5 y la 6, porque es donde está el dolor declarado (usuario).
- [x] Fase 7 (release-it): auditoría de los puntos de integración en RELIABILITY.md, aviso por 72 h sin alertas y correo aislado por búsqueda en Make (8/12/2026).
- [x] `salud.py` en un workflow programado de GitHub Actions (`salud.yml`, 9/12/2026).
- [x] Cargar `MAKE_API_TOKEN` y `MAKE_EQUIPO_EMAIL` como secretos del repositorio y correr «Salud de Make» a mano una vez (10/12/2026: corrida en verde, «sin problemas»).
- [x] Fase 8 (pragmatic-programmer): duplicados corregidos, alertas programadas, política de deuda y convenciones (9/12/2026).
- [x] Fase 5 (system-design): modelo de capacidad, alarmas de créditos, duración y búsquedas en `salud.py`, y tope de 200 con una sola fuente (9/12/2026).
- [x] Cargar el secreto `APIFY_ALERTAS_TOKEN` (el token de la cuenta 4 de Apify) para que `salud.yml` cuente las búsquedas activas (10/12/2026).
- [x] Fase 6 (ddia-systems): fuentes de verdad, D5 y D8 resueltos en el código, Sheets confirmado como almacén (10/12/2026).
- [x] Reconstruir el Actor de alertas en la cuenta 4 (`python -m precio_entorno.apify_alertas subir --account 4`) para que entre en vigor el plazo de 180 s (10/12/2026: build 0.1.9, SUCCEEDED).
- [x] Desplegar en Vercel (`python scripts/preparar_vercel.py --desplegar`) para que «mis búsquedas» pase al navegador y el paquete deje de llevar las búsquedas locales (10/12/2026: verificado en vivo).
- [x] Cierre del recorrido (10/12/2026): lista de salida revisada y lista de avisos de un barrio optimizada. Lo abierto quedó en TECH-DEBT.md (D3, D4, D6, D7, D8) y en RELIABILITY.md (recortar los vistos).
- [x] Desplegar el cierre en Vercel y medir el peor caso de la lista de avisos en producción (10/12/2026: de 0,78 a 0,40 s, dentro del límite de 0,5 s).
- [ ] Cerrar el PR #60, que sigue abierto (usuario).
