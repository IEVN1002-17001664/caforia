"""CAFORIA PASO 80 — auditoría de fidelidad anterior (SOLO LECTURA).

No modifica ni elimina movimientos. Identifica sellos históricos que fueron
acreditados por número de bebidas, no por pedido.
"""
from collections import defaultdict
from app import app
from models import db, Pedido, MovimientoSello, AjusteSello


def revisar():
    with app.app_context():
        pedidos = Pedido.query.all()
        movimientos = MovimientoSello.query.all()
        ajustes = AjusteSello.query.all()
        por_pedido = defaultdict(list)
        for m in movimientos:
            por_pedido[m.pedido_id].append(m)
        saldos = defaultdict(int)
        for m in movimientos:
            saldos[m.usuario_id] += int(m.cantidad)
        for a in ajustes:
            saldos[a.usuario_id] += int(a.cantidad)
        alertas = 0
        print('CAFORIA PASO 80 | Fidelidad por PEDIDO | SOLO LECTURA')
        print('No se modifican sellos, pedidos ni canjes. No se ejecuta COMMIT.')
        for p in sorted(pedidos, key=lambda x: x.id):
            rows = por_pedido[p.id]
            ganados = sum(int(m.cantidad) for m in rows if m.tipo == 'ganado')
            # No se acredita sello en el décimo pedido si ya utilizó la cortesía.
            esperado = int(p.estado == 'Entregado' and p.estado_pago == 'pagado' and not p.canje_sellos)
            if ganados != esperado:
                alertas += 1
                print(f'REVISAR pedido #{p.id}: registrado=+{ganados}, esperado=+{esperado}, diferencia={esperado - ganados}')
        print(f'Pedidos revisados: {len(pedidos)} | Diferencias: {alertas}')
        print('Saldos de fidelidad actualmente guardados:')
        for uid, saldo in sorted(saldos.items()):
            print(f'  Usuario #{uid}: {saldo} sellos')
        print('IMPORTANTE: no corregir registros antiguos a ciegas: revisar canjes y ajustes antes de conciliar.')
        print('FIN. SIN MODIFICACIONES.')


if __name__ == '__main__':
    revisar()
