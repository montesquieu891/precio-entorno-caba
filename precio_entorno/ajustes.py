"""Variables de configuración: primero el entorno, después el archivo `.env` de la raíz (fuera de Git).

Es la única lectura del `.env`. Esconde su formato: líneas `NOMBRE=valor`, con `export ` opcional, comillas
alrededor del valor y BOM de Windows al principio. El entorno gana para que lo mismo corra en la PC (con `.env`)
y en GitHub Actions (con secretos), sin cambiar nada.
"""

import os
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / '.env'


def variable(nombre, env=ENV):
    """Valor de `nombre`, sin espacios ni comillas alrededor, o cadena vacía si no está en ningún lado."""
    valor = os.environ.get(nombre, '').strip()
    if valor or not env.is_file():
        return valor
    for linea in env.read_text(encoding='utf-8-sig').splitlines():
        clave, sep, resto = linea.strip().partition('=')
        if sep and clave.strip().removeprefix('export ').strip() == nombre:
            valor = resto.strip().strip('"\'')
    return valor


def guardar(nombre, valor, env=ENV):
    """Escribe `nombre=valor` en el `.env`, reemplazando la línea anterior de esa variable si la había."""
    lineas = env.read_text(encoding='utf-8-sig').splitlines() if env.is_file() else []
    lineas = [l for l in lineas if l.strip().partition('=')[0].removeprefix('export ').strip() != nombre]
    env.write_text('\n'.join([*lineas, f'{nombre}={valor}']) + '\n', encoding='utf-8')
