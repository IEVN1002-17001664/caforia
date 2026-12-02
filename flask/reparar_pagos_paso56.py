"""CAFORIA - Paso 56: habilitación académica y reparación del esquema de checkout.

Uso (CMD, desde C:\\IEVN1002\\caforia\\flask):
    .\\.venv\\Scripts\\python.exe reparar_pagos_paso56.py

Solo cambia dos claves del archivo .env (respaldándolo previamente) y agrega
columnas ausentes en `pedidos`. No borra datos, no crea compras ni acredita pagos.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dotenv import set_key
from sqlalchemy import inspect, text

BASE = Path(__file__).resolve().parent
ENV = BASE / '.env'
APP = BASE / 'app.py'
MODELS = BASE / 'models.py'
BACKUP = BASE / '.env.respaldo-paso56'

# Definiciones fijas: jamás interpolar nombres proporcionados por un usuario.
COLUMNAS_PEDIDO: tuple[tuple[str, str], ...] = (
    ('nombre_recoge', "VARCHAR(70) NOT NULL DEFAULT ''"),
    ('nota_cocina', "VARCHAR(180) NOT NULL DEFAULT ''"),
    ('correo_contacto', "VARCHAR(190) NOT NULL DEFAULT ''"),
    ('telefono_contacto', "VARCHAR(20) NOT NULL DEFAULT ''"),
    ('condiciones_aceptadas_en', 'DATETIME NULL'),
)


def verificar_codigo() -> None:
    if not APP.is_file() or not MODELS.is_file() or not ENV.is_file():
        raise RuntimeError('Falta app.py, models.py o .env en la carpeta flask.')
    app_source = APP.read_text(encoding='utf-8')
    model_source = MODELS.read_text(encoding='utf-8')
    requeridos = (
        'ACADEMIC_PAYMENTS',
        'CAFORIA_MODO_ESCOLAR',
        '/api/pedidos/mios',
        '/api/pedidos/<int:oid>/confirmar-pago-digital',
        '/api/pedidos/<int:oid>/registrar-transferencia',
        '/api/caja/operaciones',
    )
    ausentes = [nombre for nombre in requeridos if nombre not in app_source]
    if ausentes:
        raise RuntimeError(
            'El app.py instalado no corresponde al PASO 55. '
            'Faltan funciones de pedidos/pagos escolares. '
            'Antes de continuar, coloca el app.py completo del PASO 55.'
        )
    if any(nombre not in model_source for nombre, _ in COLUMNAS_PEDIDO):
        raise RuntimeError(
            'El models.py instalado no corresponde al PASO 55. '
            'Coloca el models.py completo del PASO 55 antes de continuar.'
        )


def configurar_modo_escolar() -> None:
    if not BACKUP.exists():
        shutil.copy2(ENV, BACKUP)
        print('Respaldo local de configuración creado: flask/.env.respaldo-paso56')
    set_key(str(ENV), 'CAFORIA_MODO_ESCOLAR', '1', quote_mode='never')
    set_key(str(ENV), 'ENABLE_REAL_PAYMENTS', '0', quote_mode='never')
    os.environ['CAFORIA_MODO_ESCOLAR'] = '1'
    os.environ['ENABLE_REAL_PAYMENTS'] = '0'
    print('Pagos internos del proyecto escolar: HABILITADOS')
    print('Pagos bancarios reales: DESACTIVADOS')


def columnas_faltantes(actuales: set[str]) -> list[tuple[str, str]]:
    return [(nombre, definicion) for nombre, definicion in COLUMNAS_PEDIDO if nombre not in actuales]


def verificar_y_migrar() -> None:
    # Solo importar después de configurar variables, pues app.py lee .env al inicio.
    from app import app, db, ACADEMIC_PAYMENTS, REAL_PAYMENTS, Pedido, order_json

    if not ACADEMIC_PAYMENTS or REAL_PAYMENTS:
        raise RuntimeError('Flask no activó el modo académico; revisa la configuración.')

    with app.app_context():
        inspector = inspect(db.engine)
        if 'pedidos' not in inspector.get_table_names():
            raise RuntimeError('No existe la tabla pedidos. Se suspendió la reparación.')
        actuales = {fila['name'] for fila in inspector.get_columns('pedidos')}
        faltan = columnas_faltantes(actuales)
        if faltan:
            print(f'Columnas nuevas a incorporar en pedidos: {len(faltan)}')
        else:
            print('La tabla pedidos ya tiene las cinco columnas del checkout.')

        for nombre, definicion in faltan:
            instruccion = f'ALTER TABLE pedidos ADD COLUMN {nombre} {definicion}'
            with db.engine.begin() as conexion:
                conexion.execute(text(instruccion))
            print(f'Columna agregada: pedidos.{nombre}')

        # Evita un falso positivo: SQLAlchemy debe poder leer pedidos históricos
        # con las nuevas columnas. No modifica ni confirma ninguna compra.
        db.session.expire_all()
        revisados = 0
        for pedido in Pedido.query.order_by(Pedido.id.desc()).limit(5).all():
            datos = order_json(pedido, include_qr=(pedido.estado_pago == 'pagado'))
            assert isinstance(datos['folio'], str)
            revisados += 1
        print(f'Lectura de pedidos históricos: CORRECTA ({revisados} revisados)')

        with app.test_client() as cliente:
            respuesta = cliente.get('/api/health')
            estado = respuesta.get_json() or {}
            if respuesta.status_code != 200 or not estado.get('pagos_academicos_habilitados'):
                raise RuntimeError('La ruta /api/health no reporta los pagos internos habilitados.')
            print('API /api/health: pagos_academicos_habilitados = true')


def main() -> int:
    print('\n=== CAFORIA | Reparación del checkout escolar (PASO 56) ===\n')
    try:
        verificar_codigo()
        configurar_modo_escolar()
        verificar_y_migrar()
    except Exception as exc:
        # No imprimir argumentos de excepción que puedan incluir credenciales DB.
        print(f'\nNO COMPLETADO: {type(exc).__name__}')
        print(str(exc) if isinstance(exc, (RuntimeError, AssertionError)) else
              'Consulta el mensaje de error completo en tu terminal de Flask. '
              'Comprueba MySQL, los archivos del PASO 55 y la migración.')
        print('No se ha creado, cobrado ni eliminado ningún pedido.')
        return 1
    print('\nCORRECCIÓN TERMINADA. Reinicia Flask y recarga Angular (Ctrl + F5).')
    print('El botón debe abrir el checkout y Mis pedidos debe recuperar el historial.\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
