"""CAFORIA PASO 76: seguimiento de reportes Cocina -> Almacén.
No elimina ni cambia pedidos, inventario ni historial anterior.
Respaldar caforia_db antes de ejecutar. MySQL debe estar encendido.
"""
from sqlalchemy import inspect, text
from app import app, db
from models import IncidenciaSeguimiento

COLUMNAS = {
    'responsable_id': 'INT NULL',
    'nota_atencion': "VARCHAR(500) NOT NULL DEFAULT ''",
    'atendido_en': 'DATETIME NULL',
    'atendido_por': 'INT NULL',
}

def main():
    with app.app_context():
        motor = db.engine
        if not inspect(motor).has_table('incidencias'):
            raise RuntimeError('No existe incidencias; verifica que usas caforia_db.')
        existentes = {x['name'] for x in inspect(motor).get_columns('incidencias')}
        for nombre, definicion in COLUMNAS.items():
            if nombre not in existentes:
                with motor.begin() as con:
                    con.execute(text(f'ALTER TABLE `incidencias` ADD COLUMN `{nombre}` {definicion}'))
                print('Agregada incidencias.' + nombre)
            else:
                print('Conservada incidencias.' + nombre)
        IncidenciaSeguimiento.__table__.create(bind=motor, checkfirst=True)
        print('Lista incidencia_seguimiento. Reportes anteriores conservados.')
        with motor.connect() as con:
            cuenta = con.execute(text("SELECT COUNT(*) FROM incidencias WHERE estado='pendiente'")).scalar()
        print(f'Avisos pendientes anteriores: {cuenta}')

if __name__ == '__main__': main()
