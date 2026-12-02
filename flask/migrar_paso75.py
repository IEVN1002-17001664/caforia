"""Crea solamente las DOS tablas nuevas. Idempotente y sin borrar historiales."""
from app import app
from models import db,AjusteSello,CancelacionPedido
with app.app_context():
    AjusteSello.__table__.create(bind=db.engine,checkfirst=True)
    CancelacionPedido.__table__.create(bind=db.engine,checkfirst=True)
    print('PASO 75: ajustes_sellos y cancelaciones_pedidos verificadas. Datos previos intactos.')
