# Despliegue en Vercel

La interfaz web también corre en Vercel, en `https://precio-entorno-caba.vercel.app`, con los **datos reales**. **Desde el 8/12/2026 es pública:** se abre sin iniciar sesión, por decisión de la cuenta dueña del proyecto. Antes estaba protegida con Vercel Authentication, porque los permisos de las fuentes cubren la lectura de sus sitios y no mostrar sus avisos al público.

## Cómo está armado

- **Entrada:** `precio_entorno/vercel_app.py`, declarada en `[tool.vercel] entrypoint`. La raíz del repositorio tiene `app.py`, que es la app de Streamlit, y no se despliega.
- **Disco de solo lectura:** en Vercel solo `/tmp` admite escritura. Al arrancar, cada instancia copia las bases reales a `/tmp/precio-entorno/` y crea ahí la demo. **Una búsqueda guardada en Vercel dura lo que dura la instancia.** La base que cuenta sigue siendo la local, que actualiza `actualizar.py`. El alta con mail se manda a Make como en local, así que el aviso por correo no depende de esa copia.
- **Carpeta desplegada:** la arma `scripts/preparar_vercel.py` en `.vercel-build/` (ignorada por Git):
  - código de `HEAD` (`git archive`), no del árbol de trabajo, para no publicar cambios sin confirmar;
  - bases reales, capas del mapa (incluidos los garajes comerciales), catálogo de cocheras, CSV anuales del Mapa del Delito y radar (unos 60 MB);
  - `pyproject.toml` con solo FastAPI, NumPy, Matplotlib y httpx (lo usan «Dónde comer» y la interpretación de preferencias), `.python-version` y `vercel.json`.
  No se copian `.env`, crudos de captura ni la app de Streamlit.

## Desplegar o actualizar los datos

```bash
python scripts/preparar_vercel.py --desplegar
```

Sin `--desplegar`, el script solo arma la carpeta. La carpeta queda vinculada al proyecto en `.vercel-build/.vercel/`, y el script la conserva. Para que Vercel muestre avisos nuevos hay que volver a correr el comando después de `actualizar.py`.

**No desplegar con `vercel deploy` a secas desde `.vercel-build/`.** La carpeta está dentro del repositorio y la CLI adjunta el último commit. Vercel bloqueó un despliegue así («el autor del commit no tiene permiso para crear despliegues en este proyecto»). `--desplegar` corre la CLI sin acceso a Git.

## Acceso

- **Hoy:** el proyecto no tiene Deployment Protection. La URL de producción responde sin sesión.
- **Comprobarlo después de cada cambio de configuración**, sin sesión:

  ```bash
  curl -s -o /dev/null -w "%{http_code}\n" https://precio-entorno-caba.vercel.app/api/estado
  ```

  Pública, responde `200`. Protegida, responde `302` (redirección al inicio de sesión de Vercel).
- **Para volver a hacerla privada:** en la configuración del proyecto en Vercel, Deployment Protection → Vercel Authentication para todos los despliegues (`ssoProtection.deploymentType = "all"`). No hace falta volver a desplegar. Después, el `curl` de arriba tiene que dar `302`.
- **Lección del primer despliegue (13/11/2026):** la protección estándar de un proyecto nuevo cubre las URL generadas, pero no `precio-entorno-caba.vercel.app`. Además, el primer despliegue de un proyecto va directo a producción. Durante unos minutos esa URL respondió sin sesión, hasta que se pasó la protección a `all`. En un proyecto nuevo, activar la protección para todos los despliegues **antes** del primer despliegue.

## Secretos

- `MAKE_BUSQUEDAS_WEBHOOK_URL` se carga como variable sensible del entorno de producción, con `vercel env add MAKE_BUSQUEDAS_WEBHOOK_URL --environment production --sensitive` (el valor lo pega la persona dueña de la cuenta). Hace falta volver a desplegar para que tome efecto.
- Nunca se suben `.env` ni `.env.local`. Si la CLI crea un `.env.local` en `.vercel-build/` (token OIDC de desarrollo), el script lo borra en la siguiente preparación.
