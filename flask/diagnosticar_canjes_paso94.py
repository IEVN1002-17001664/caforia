"""CAFORIA · Diagnóstico de canjes reales en pedidos y movimientos de sellos.

Solo lectura. No modifica MySQL ni los saldos de sellos.
Uso: ejecutar con el Python del entorno virtual dentro de la carpeta flask.
"""
from collections import defaultdict
from decimal import Decimal
from app import app, db
from models import Pedido, MovimientoSello


def diagnosticar():
    with app.app_context():
        pedidos = (Pedido.query.order_by(Pedido.id.desc()).limit(60).all())
        ids = [p.id for p in pedidos]
        movimientos = (MovimientoSello.query
            .filter(MovimientoSello.pedido_id.in_(ids),
                    MovimientoSello.tipo.in_(('canje', 'reversion')))
            .order_by(MovimientoSello.id.asc()).all() if ids else [])
        por_pedido = defaultdict(list)
        for m in movimientos:
            por_pedido[m.pedido_id].append(m.tipo)
        print('\nCAFORIA: revision de los 60 pedidos mas recientes (SOLO LECTURA)')
        print('No se muestran nombres, correos ni datos de pago.\n')
        print('ID | Folio | Estado | Estado pago | Canje marcado | Descuento sellos | Movimientos | Fecha de pago UTC')
        encontrados = 0
        for p in pedidos:
            tipos = por_pedido[p.id]
            if not (p.canje_sellos or Decimal(str(p.descuento_sellos or 0)) > 0 or tipos):
                continue
            encontrados += 1
            print(f'{p.id} | {p.folio} | {p.estado} | {p.estado_pago} | '
                  f'{bool(p.canje_sellos)} | {p.descuento_sellos} | '
                  f'{",".join(tipos) or "SIN MOVIMIENTO"} | {p.pagado_en or "SIN PAGO"}')
        if not encontrados:
            print('No se encontraron pedidos de canje entre los ultimos 60 pedidos.')
        print('\nInterpretacion: un canje cuenta solo si el pedido esta PAGADO, no '
              'cancelado y conserva evidencia de descuento/canje sin reversion.')
        print('Si el pedido esta PENDIENTE o CANCELADO, no debe aumentar Analytics.')
        print('No se efectuaron cambios en la base de datos.')


if __name__ == '__main__':
    diagnosticar()
