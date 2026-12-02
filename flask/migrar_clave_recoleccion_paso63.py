"""CAFORIA | PASO 63: clave manual para recoger un pedido sin escanear.
No elimina pedidos, usuarios, movimientos, ni modifica sus estados.
Ejecutar con Flask DETENIDO, después de respaldar caforia_db.
"""
import secrets
from sqlalchemy import inspect, text
from app import app, db, CLAVE_ALFABETO


def generar(usados):
    for _ in range(200):
        valor = ''.join(secrets.choice(CLAVE_ALFABETO) for _ in range(8))
        if valor not in usados:
            usados.add(valor)
            return valor
    raise RuntimeError('No fue posible crear una clave única.')


def ejecutar():
    with app.app_context():
        motor = db.engine
        if not inspect(motor).has_table('pedidos'):
            raise RuntimeError('No se encontró la tabla pedidos. Revisa la configuración de .env.')
        columnas = {c['name'] for c in inspect(motor).get_columns('pedidos')}
        if 'codigo_corto' not in columnas:
            with motor.begin() as conexion:
                conexion.execute(text('ALTER TABLE `pedidos` ADD COLUMN `codigo_corto` VARCHAR(8) NULL'))
            print('Creada la columna pedidos.codigo_corto.')
        # Índice único separado para bases existentes. Compatible con MySQL de Laragon.
        indices = inspect(motor).get_indexes('pedidos')
        unicos = inspect(motor).get_unique_constraints('pedidos')
        ya_es_unico = any(i.get('unique') and 'codigo_corto' in i.get('column_names', []) for i in indices)
        ya_es_unico = ya_es_unico or any('codigo_corto' in c.get('column_names', []) for c in unicos)
        if not ya_es_unico:
            with motor.begin() as conexion:
                conexion.execute(text('ALTER TABLE `pedidos` ADD UNIQUE KEY `uq_pedidos_codigo_corto` (`codigo_corto`)'))
            print('Índice único de claves de recolección creado.')
        with motor.begin() as conexion:
            usados = set(v for v in conexion.execute(text('SELECT codigo_corto FROM pedidos WHERE codigo_corto IS NOT NULL'))
                         .scalars().all() if v)
            faltantes = conexion.execute(text("SELECT id FROM pedidos WHERE codigo_corto IS NULL OR codigo_corto = ''")) .scalars().all()
            for pedido_id in faltantes:
                valor = generar(usados)
                conexion.execute(text('UPDATE pedidos SET codigo_corto=:clave WHERE id=:id'),
                                 {'clave': valor, 'id': pedido_id})
        with motor.connect() as conexion:
            sin_clave = conexion.execute(text("SELECT COUNT(*) FROM pedidos WHERE codigo_corto IS NULL OR codigo_corto = ''")) .scalar()
            totales = conexion.execute(text('SELECT COUNT(*) FROM pedidos')).scalar()
        if sin_clave:
            raise RuntimeError('Quedaron pedidos sin clave. Revisa los mensajes anteriores.')
        print(f'RECOLECCIÓN LISTA: {totales} pedidos conservados; {len(faltantes)} claves agregadas.')
        print('No se han entregado, cobrado ni alterado pedidos. No se muestran claves privadas en consola.')


if __name__ == '__main__':
    ejecutar()
