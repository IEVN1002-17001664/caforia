"""Fechas de negocio CAFORIA: operaciones almacenadas en UTC sin tzinfo.
Para el proyecto (fechas 2026), los filtros se interpretan en America/Mexico_City.
No cambia fechas históricas, esquema ni conexiones de MySQL.
"""
from datetime import date, datetime, time, timedelta, timezone
try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZONA_NEGOCIO = ZoneInfo('America/Mexico_City')
    except ZoneInfoNotFoundError:
        # Windows sin base IANA: CDMX usa UTC−06:00 en 2026.
        ZONA_NEGOCIO = timezone(timedelta(hours=-6))
except ImportError:
    ZONA_NEGOCIO = timezone(timedelta(hours=-6))


def hoy_negocio():
    return datetime.now(ZONA_NEGOCIO).date()


def limite_utc(dia):
    """Medianoche local del día indicado → datetime UTC naive para MySQL."""
    if not isinstance(dia, date):
        raise TypeError('Se requiere una fecha')
    return datetime.combine(dia, time.min, tzinfo=ZONA_NEGOCIO).astimezone(timezone.utc).replace(tzinfo=None)


def rango_utc(inicio, fin_inclusivo):
    return limite_utc(inicio), limite_utc(fin_inclusivo + timedelta(days=1))


def fecha_negocio(valor):
    """Convierte fecha almacenada en UTC naive a fecha local (2026)."""
    if valor is None:
        return None
    if valor.tzinfo is None:
        valor = valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(ZONA_NEGOCIO).date()
