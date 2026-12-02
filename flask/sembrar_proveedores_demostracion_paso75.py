"""Datos FICTICIOS reservados para presentación escolar. No modifica proveedores reales.
Ejecutar manualmente sólo tras copia de seguridad. No se usa en app.py init.
"""
from app import app
from models import db, Proveedor

DATOS = [
    ('Proveedor de café (ejemplo)', 'Distribuidora de Café Escolar (ficticio)',
     '0000000000','cafe@proveedor.invalid','Café tostado y molido. Información creada para la demostración.'),
    ('Lácteos y abarrotes (ejemplo)', 'Lácteos y Abarrotes CAFORIA (ficticio)',
     '0000000000','lacteos@proveedor.invalid','Leches, huevos, azúcar y queso. Información ficticia.'),
    ('Insumos y empaques (ejemplo)', 'Empaques y Suministros CAFORIA (ficticio)',
     '0000000000','empaques@proveedor.invalid','Vasos, tapas y embalajes. Información ficticia.'),
]

with app.app_context():
    cambios = 0
    for nombre_original,nuevo,telefono,correo,notas in DATOS:
        p = Proveedor.query.filter_by(nombre=nombre_original).first()
        if p is not None:
            p.nombre = nuevo
            if not p.telefono or p.telefono == 'Por confirmar':p.telefono=telefono
            if not p.correo:p.correo=correo
            if not p.notas or p.notas in ('Café tostado','Leches, huevos, queso','Matcha, chocolate y envases'):
                p.notas=notas
            cambios += 1
        elif not Proveedor.query.filter_by(nombre=nuevo).first():
            db.session.add(Proveedor(nombre=nuevo,telefono=telefono,correo=correo,notas=notas))
            cambios += 1
    db.session.commit()
    print(f'Proveedores ficticios insertados/actualizados: {cambios}. Ningún proveedor real se modificó.')
