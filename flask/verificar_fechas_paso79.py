"""CAFORIA PASO 79 | Consulta de solo lectura; no modifica MySQL."""
from datetime import date
from decimal import Decimal
from sqlalchemy import func
from app import app
from models import Pedido, Resena, Gasto, Corte, db
from caforia_fechas import hoy_negocio, rango_utc


def contar(inicio, fin):
    desde, hasta = rango_utc(inicio, fin)
    q = Pedido.query.filter(Pedido.pagado_en >= desde, Pedido.pagado_en < hasta,
                            Pedido.estado_pago == 'pagado')
    pedidos = q.count()
    ventas = db.session.query(func.coalesce(func.sum(Pedido.total), 0)).filter(
        Pedido.pagado_en >= desde, Pedido.pagado_en < hasta,
        Pedido.estado_pago == 'pagado').scalar()
    resenas = Resena.query.filter(Resena.creado_en >= desde, Resena.creado_en < hasta)
    gastos = db.session.query(func.coalesce(func.sum(Gasto.importe), 0)).filter(
        Gasto.creado_en >= desde, Gasto.creado_en < hasta).scalar()
    return pedidos, Decimal(str(ventas)), resenas.count(), Decimal(str(gastos))


if __name__ == '__main__':
    with app.app_context():
        hoy = hoy_negocio()
        mes = hoy.replace(day=1)
        print('CAFORIA | PASO 79 | Verificación SOLO LECTURA')
        print('Día local:', hoy, '| Zona: America/Mexico_City')
        for titulo, inicio, fin in [('Día de negocio', hoy, hoy), ('Mes en curso', mes, hoy)]:
            p, ventas, resenas, gastos = contar(inicio, fin)
            print(f'{titulo}: {inicio} a {fin} | pedidos pagados={p} | ventas=MX${ventas:.2f} | reseñas={resenas} | gastos=MX${gastos:.2f}')
        print('Cortes registrados:', Corte.query.count())
        print('No se modificaron registros.')
