"""CAFORIA: agrega únicamente dos columnas al historial de pedidos.

Antes: respaldo MySQL. Ejecutar una sola vez desde flask con .venv.
NO borrar tablas ni reinicializar BD.
"""
from sqlalchemy import inspect, text
from app import app, db

with app.app_context():
    inspector = inspect(db.engine)
    if 'pedidos' not in inspector.get_table_names():
        raise SystemExit('No existe la tabla pedidos. No se realizaron cambios.')
    columnas = {c['name'] for c in inspector.get_columns('pedidos')}
    for nombre, ddl in [
        ('nombre_recoge', "ALTER TABLE pedidos ADD COLUMN nombre_recoge VARCHAR(70) NOT NULL DEFAULT ''"),
        ('nota_cocina', "ALTER TABLE pedidos ADD COLUMN nota_cocina VARCHAR(180) NOT NULL DEFAULT ''")
    ]:
        if nombre not in columnas:
            with db.engine.begin() as conn:
                conn.execute(text(ddl))
            print('Columna añadida:', nombre)
        else:
            print('Columna ya existe:', nombre)
    print('Migración no destructiva completada.')
