"""Ayudas chicas que comparten varios módulos de Lüga, para no repetirlas dentro de cada bucle."""

from .importing import key


def joined(parts, sep=' · '):
    """Une las partes que no están vacías."""
    return sep.join(filter(None, parts))


def keyed(row):
    """La fila con los nombres de columna normalizados (`importing.key`), sin las columnas sin nombre."""
    names = [name for name in row if name]
    return dict(zip(map(key, names), map(row.get, names)))
