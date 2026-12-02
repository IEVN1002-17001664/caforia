"""PASO 71 · Reconciliación segura de canjes YA pagados que no descontaron sellos.

Por defecto SOLO revisa. Para aplicar en la BD (con respaldo previo):
  python conciliar_sellos_paso71.py --aplicar
No modifica pedidos ni inventario. Es idempotente por uq_sello_pedido_tipo.
"""
import sys
from collections import defaultdict
from app import app, db
from models import Pedido, MovimientoSello


def ejecutar(aplicar=False):
    with app.app_context():
        pendientes = (Pedido.query.filter(Pedido.canje_sellos.is_(True),
                                         Pedido.estado_pago == 'pagado')
                      .order_by(Pedido.id).all())
        faltantes = [p for p in pendientes
                     if not MovimientoSello.query.filter_by(pedido_id=p.id, tipo='canje').first()]
        print('Pedidos pagados con canje:', len(pendientes))
        print('Canjes sin descuento histórico en movimientos_sellos:', len(faltantes))
        for p in faltantes:
            print('  Pedido', p.id, '-', p.folio, '- saldo a corregir: -9')
        if not aplicar:
            print('SOLO LECTURA. Si tienes un respaldo de MySQL y lo revisaste, usa --aplicar.')
            return
        try:
            for p in faltantes:
                # Se comprueba de nuevo la unicidad antes de insertar el histórico.
                if not MovimientoSello.query.filter_by(pedido_id=p.id, tipo='canje').first():
                    db.session.add(MovimientoSello(usuario_id=p.usuario_id, pedido_id=p.id,
                                                   tipo='canje', cantidad=-9))
            db.session.commit()
            print('COMPLETADO:', len(faltantes), 'movimientos conciliados. No se modificaron pedidos ni inventario.')
        except Exception:
            db.session.rollback()
            raise


if __name__ == '__main__':
    ejecutar('--aplicar' in sys.argv)
