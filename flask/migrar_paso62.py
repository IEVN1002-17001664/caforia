"""CAFORIA: migración no destructiva V13.
Ejecutar una sola vez o repetir con seguridad desde la carpeta flask.
Respaldar caforia_db antes. No recrea pedidos, stock ni usuarios.
"""
from sqlalchemy import inspect, text
from app import app, db


COLUMNAS = {
    'usuarios': {'telefono': "VARCHAR(20) NOT NULL DEFAULT ''"},
    'productos': {
        'tipo': "VARCHAR(12) NOT NULL DEFAULT 'directo'",
        'rendimiento_lote': 'INT NOT NULL DEFAULT 1',
    },
    'pedidos': {
        'subtotal': 'DECIMAL(12,2) NOT NULL DEFAULT 0',
        'descuento_promo': 'DECIMAL(12,2) NOT NULL DEFAULT 0',
        'descuento_sellos': 'DECIMAL(12,2) NOT NULL DEFAULT 0',
        'promocion_id': 'INT NULL',
        'canje_sellos': 'BOOLEAN NOT NULL DEFAULT 0',
    }
}


def run():
    with app.app_context():
        print('CAFORIA | Migración segura de producción, clientes y promociones')
        conn = db.engine
        insp = inspect(conn)
        for table, missing in COLUMNAS.items():
            if not insp.has_table(table):
                raise RuntimeError(f'No existe {table}. Revisa que seleccionaste caforia_db.')
            cols = {c['name'] for c in inspect(conn).get_columns(table)}
            for name, definition in missing.items():
                if name not in cols:
                    with conn.begin() as tx:
                        tx.execute(text(f'ALTER TABLE `{table}` ADD COLUMN `{name}` {definition}'))
                    print(f'  Columna agregada: {table}.{name}')
        db.create_all()   # Crea solamente tablas NUEVAS; no elimina ni reescribe las existentes.
        with conn.begin() as tx:
            tx.execute(text("UPDATE productos SET tipo='lote', rendimiento_lote=10 "
                            "WHERE id IN (8,9) AND nombre IN ('Pay de queso','Flan napolitano')"))
            tx.execute(text('UPDATE pedidos SET subtotal=total WHERE subtotal=0 AND total>0'))
        for nombre in ('stock_terminado','producciones','promociones','campanas','movimientos_sellos'):
            if not inspect(conn).has_table(nombre):
                raise RuntimeError(f'No se creó la tabla {nombre}.')
        print('Migración completada. Pedidos, insumos y existencias anteriores conservados.')
        print('IMPORTANTE: las porciones terminadas empiezan en cero; registra lotes desde Producción.')


if __name__ == '__main__':
    run()
