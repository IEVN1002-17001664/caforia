"""Migración idempotente y de ampliación para el Dashboard académico.
No modifica ni elimina pedidos, usuarios, stock ni movimientos existentes.
Ejecutar con Flask detenido y tras exportar caforia_db.
"""
from sqlalchemy import inspect
from app import app, db

NUEVAS = ('eventos_web','resenas','competencia','objetivos','analisis_dafo','mercado_referencias')
OBLIGATORIAS = ('usuarios','pedidos','pedido_lineas','movimientos_sellos','promociones','campanas')


def ejecutar():
    with app.app_context():
        existentes = set(inspect(db.engine).get_table_names())
        faltantes = [n for n in OBLIGATORIAS if n not in existentes]
        if faltantes:
            raise RuntimeError('Faltan tablas anteriores: '+', '.join(faltantes)+'. Ejecuta primero migrar_paso62.py.')
        if 'codigo_corto' not in {c['name'] for c in inspect(db.engine).get_columns('pedidos')}:
            raise RuntimeError('Falta pedidos.codigo_corto. Ejecuta antes migrar_clave_recoleccion_paso63.py.')
        db.create_all()  # CREATE TABLE solo para tablas que no existen.
        for n in NUEVAS:
            if not inspect(db.engine).has_table(n):
                raise RuntimeError('No se pudo crear '+n)
            print('[OK]',n)
        print('PASO 64 LISTO: seis tablas nuevas; sin alterar filas históricas.')

if __name__ == '__main__':
    ejecutar()
