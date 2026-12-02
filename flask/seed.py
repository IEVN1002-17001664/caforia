"""Datos originales V13 para catálogo, 24 insumos, 3 proveedores, 9 recetas.

Los postres de V13 están definidos por lotes de 10 porciones: aquí se
normalizan a ingredientes POR PORCIÓN para consumir correctamente por venta.
"""
import json
from decimal import Decimal
from pathlib import Path
from models import db, Proveedor, Insumo, Producto, RecetaLinea

IMAGES = {
    1: 'cafe-americano.png', 2: 'cafe-latte.png', 3: 'cafe-olla-latte.png',
    4: 'matcha-latte.png', 5: 'matcha-condensado.png',
    6: 'malteada-chocolate.png', 7: 'malteada-cajeta.png',
    8: 'pay-queso.png', 9: 'flan-napolitano.png',
}


def create_seed():
    data = json.loads(Path(__file__).with_name('v13_seed.json').read_text(encoding='utf-8'))
    if not Proveedor.query.first():
        for x in data['suppliers']:
            db.session.add(Proveedor(id=x['id'], nombre=x['name'], telefono=x.get('phone', ''),
                                     correo=x.get('email', ''), notas=x.get('note', '')))
        db.session.flush()
    if not Insumo.query.first():
        for id_, name, unit, stock, minimum, pack_qty, pack_cost, supplier_id in data['ingredients']:
            db.session.add(Insumo(id=id_, nombre=name, unidad=unit, existencia=stock, minimo=minimum,
                                  cantidad_paquete=pack_qty, precio_paquete=pack_cost,
                                  proveedor_id=supplier_id))
        db.session.flush()
    if not Producto.query.first():
        ingredients = {i.id: i for i in Insumo.query.all()}
        for x in data['products']:
            divisor = Decimal(str(x.get('batchSize') or 1))
            cost = sum((Decimal(str(q)) / divisor * Decimal(str(ingredients[iid].precio_paquete)) /
                        Decimal(str(ingredients[iid].cantidad_paquete)) for iid, q in x['recipe']), Decimal('0'))
            legacy = Decimal(str(x['price']))
            markup = ((legacy / cost - 1) * 100).quantize(Decimal('0.01')) if cost else Decimal('60')
            p = Producto(id=x['id'], nombre=x['name'], categoria=x['cat'], descripcion=x['desc'],
                         imagen='/imagenes/' + IMAGES[x['id']], precio=legacy, ganancia_pct=max(markup, 0))
            db.session.add(p)
            db.session.flush()
            for iid, q in x['recipe']:
                db.session.add(RecetaLinea(producto_id=p.id, insumo_id=iid,
                                           cantidad=Decimal(str(q)) / divisor))
    db.session.commit()
