"""CAFORIA API Flask: usuarios, catálogo, recetas, inventario, pedidos y pagos.

Uso local: python app.py init ; python app.py
No usar Flask development server en producción.
"""
import os
import io
import json
import re
import uuid
import hmac
import hashlib
import secrets
import time
import threading
from collections import defaultdict
from datetime import datetime, timedelta, date, timezone
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
from pathlib import Path
from urllib.parse import quote_plus

import jwt
import qrcode
import requests
import stripe
from dotenv import load_dotenv
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from PIL import Image, UnidentifiedImageError
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from caforia_fechas import hoy_negocio, rango_utc, fecha_negocio

from models import (db, now, Usuario, Proveedor, Insumo, Producto, RecetaLinea,
                    Pedido, PedidoLinea, Movimiento, Compra, CompraLinea,
                    Incidencia, IncidenciaSeguimiento, Gasto, Corte, StockTerminado, Produccion, Promocion, Campana, MovimientoSello,
                    AjusteSello, CancelacionPedido)

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / '.env')
app = Flask(__name__)
# Priorizar las variables DB_* existentes de CAFORIA y evitar repetir
# contraseñas en DATABASE_URL. SQLAlchemy codifica caracteres especiales.
def mysql_uri():
    if os.getenv('DB_HOST') or os.getenv('DB_NAME') or os.getenv('DB_USER'):
        url = URL.create(
            'mysql+pymysql',
            username=os.getenv('DB_USER', 'root'),
            password=os.getenv('DB_PASSWORD', ''),
            host=os.getenv('DB_HOST', '127.0.0.1'),
            port=int(os.getenv('DB_PORT', '3306')),
            database=os.getenv('DB_NAME', 'caforia_db'),
            query={'charset': 'utf8mb4'},
        )
        return url.render_as_string(hide_password=False)
    return os.getenv(
        'DATABASE_URL',
        'mysql+pymysql://root:@127.0.0.1:3306/caforia_db?charset=utf8mb4'
    )


app.config['SQLALCHEMY_DATABASE_URI'] = mysql_uri()
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
app.config['JSON_AS_ASCII'] = False
app.config['UPLOAD_FOLDER'] = str(BASE / 'uploads')
Path(app.config['UPLOAD_FOLDER']).mkdir(exist_ok=True)
db.init_app(app)
CORS(app, resources={r'/api/*': {'origins': [os.getenv('CORS_ORIGIN', 'http://localhost:4200')]}})

SECRET = os.getenv('JWT_SECRET', '')
# Las demostraciones no deben acreditarse como ventas reales.
DEMO = False
REAL_PAYMENTS = os.getenv('ENABLE_REAL_PAYMENTS', '0') == '1'
# Activación explícita: jamás usar este modo para cobrar dinero ni en producción.
ACADEMIC_PAYMENTS = os.getenv('CAFORIA_MODO_ESCOLAR', '0') == '1' and not REAL_PAYMENTS
PUBLIC_URL = os.getenv('PUBLIC_BACKEND_URL', 'http://localhost:5000').rstrip('/')
FRONTEND = os.getenv('FRONTEND_URL', 'http://localhost:4200').rstrip('/')
D = lambda v: Decimal(str(v))

# Ocho caracteres del alfabeto sin 0, 1, I ni O para evitar confusiones al dictar.
CLAVE_ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CLAVE_PATRON = re.compile(r'^[A-HJ-NP-Z2-9]{8}$')


def nueva_clave_corta():
    """Clave impredecible. La unicidad definitiva la protege MySQL."""
    for _ in range(30):
        clave = ''.join(secrets.choice(CLAVE_ALFABETO) for _ in range(8))
        if not Pedido.query.filter_by(codigo_corto=clave).first():
            return clave
    raise RuntimeError('No fue posible reservar un código único para la recolección.')


def formato_clave_corta(clave):
    return f'{clave[:4]}-{clave[4:]}' if clave and len(clave) == 8 else ''


# Protección local frente a intentos automáticos de adivinar claves.
# Para despliegue con varios servidores habría que sustituir este registro por Redis.
_intentos_clave = {}
_intentos_lock = threading.Lock()


def permitir_consulta_recoleccion():
    ip = request.remote_addr or 'desconocida'
    momento = time.monotonic()
    with _intentos_lock:
        intentos = [t for t in _intentos_clave.get(ip, []) if momento - t < 60]
        if len(intentos) >= 30:
            _intentos_clave[ip] = intentos
            return False
        intentos.append(momento)
        _intentos_clave[ip] = intentos
        # Evitar crecimiento indefinido si llegan IPs distintas.
        if len(_intentos_clave) > 1000:
            for otra in list(_intentos_clave):
                _intentos_clave[otra] = [t for t in _intentos_clave[otra] if momento - t < 60]
                if not _intentos_clave[otra]:
                    del _intentos_clave[otra]
        return True


def peso(v):
    return str(D(v).quantize(D('0.01'), rounding=ROUND_HALF_UP))


def cantidad(v):
    return str(D(v).quantize(D('0.001'), rounding=ROUND_HALF_UP))


def ts(v):
    return v.isoformat() + 'Z' if v else None


def fail(msg, code=400):
    return jsonify({'error': msg}), code


def body():
    return request.get_json(silent=True) or {}


def actor():
    hdr = request.headers.get('Authorization', '')
    if not hdr.startswith('Bearer ') or not SECRET:
        return None
    try:
        payload = jwt.decode(hdr[7:], SECRET, algorithms=['HS256'])
        user = db.session.get(Usuario, int(payload['sub']))
        return user if user and user.activo else None
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def login_required(*roles):
    def decorate(fn):
        @wraps(fn)
        def inner(*a, **kw):
            user = actor()
            if user is None:
                return fail('Inicia sesión para continuar.', 401)
            if roles and user.rol not in roles:
                return fail('No tienes permiso para este módulo.', 403)
            return fn(user, *a, **kw)
        return inner
    return decorate


def user_json(u):
    return {'id': u.id, 'nombre': u.nombre, 'correo': u.correo, 'telefono': u.telefono or '', 'rol': u.rol, 'activo': u.activo}


def supplier_json(p):
    return {'id': p.id, 'nombre': p.nombre, 'telefono': p.telefono or '', 'correo': p.correo or '', 'notas': p.notas or '', 'activo': p.activo}


def insumo_json(i):
    return {'id': i.id, 'nombre': i.nombre, 'unidad': i.unidad, 'existencia': float(i.existencia),
            'minimo': float(i.minimo), 'cantidad_paquete': float(i.cantidad_paquete),
            'precio_paquete': float(i.precio_paquete), 'costo_unitario': float(D(i.precio_paquete) / D(i.cantidad_paquete)),
            'proveedor_id': i.proveedor_id, 'proveedor': i.proveedor.nombre if i.proveedor else '',
            'alerta': i.existencia <= i.minimo, 'activo': i.activo}


def rec_cost(p):
    return sum((D(r.cantidad) * D(r.insumo.precio_paquete) / D(r.insumo.cantidad_paquete)
                for r in p.receta if r.insumo and r.insumo.activo), D('0'))


def rec_price(p):
    return (rec_cost(p) * (D('1') + D(p.ganancia_pct) / D('100'))).quantize(D('0.01'), rounding=ROUND_HALF_UP)


def product_json(p, include_recipe=False):
    obj = {'id': p.id, 'nombre': p.nombre, 'categoria': p.categoria, 'descripcion': p.descripcion,
           'imagen': p.imagen, 'precio': float(p.precio), 'ganancia_pct': float(p.ganancia_pct),
           'costo': float(rec_cost(p)), 'activo': p.activo, 'tipo': p.tipo,
           'rendimiento_lote': p.rendimiento_lote,
           'stock_terminado': (db.session.get(StockTerminado, p.id).porciones
                               if db.session.get(StockTerminado, p.id) else 0) if p.tipo == 'lote' else None}
    if include_recipe:
        obj['receta'] = [{'insumo_id': r.insumo_id, 'nombre': r.insumo.nombre, 'unidad': r.insumo.unidad,
                          'cantidad': float(r.cantidad)} for r in p.receta]
    return obj


def qr_url(token):
    qr = qrcode.QRCode(border=2, box_size=5)
    qr.add_data('CAFORIA:' + token)
    qr.make(fit=True)
    im = qr.make_image(fill_color='#2d231e', back_color='white')
    buf = io.BytesIO()
    im.save(buf, format='PNG')
    import base64
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')


def order_json(o, include_qr=False):
    metodo_academico = (o.metodo_pago or '').startswith('ACADEMICO:')
    result = {'id': o.id, 'folio': o.folio, 'cliente': o.usuario.nombre, 'usuario_id': o.usuario_id,
              'estado': o.estado, 'estado_pago': o.estado_pago,
              'metodo_pago': o.metodo_pago.split(':', 1)[1] if metodo_academico else o.metodo_pago,
              'es_operacion_academica': metodo_academico,
              'referencia_pago': o.referencia_pago,
              'nombre_recoge': o.nombre_recoge or o.usuario.nombre, 'nota_cocina': o.nota_cocina or '',
              'correo_contacto': o.correo_contacto or o.usuario.correo,
              'telefono_contacto': o.telefono_contacto or '',
              'condiciones_aceptadas_en': ts(o.condiciones_aceptadas_en),
              'total': float(o.total), 'subtotal': float(o.subtotal),
              'descuento_promo': float(o.descuento_promo),
              'descuento_sellos': float(o.descuento_sellos),
              'canje_sellos': bool(o.canje_sellos),
              'costo_estimado': float(o.costo_estimado),
              'creado_en': ts(o.creado_en), 'pagado_en': ts(o.pagado_en),
              'entregado_en': ts(o.entregado_en), 'minutos': o.minutos,
              'lineas': [{'producto_id': x.producto_id, 'nombre': x.nombre_producto,
                          'cantidad': x.cantidad, 'precio': float(x.precio_unitario)} for x in o.lineas]}
    if include_qr and o.estado_pago == 'pagado':
        result['qr'] = qr_url(o.token)
        result['codigo_recoleccion'] = 'CAFORIA:' + o.token  # compatibilidad con lector QR
        result['clave_recoleccion'] = formato_clave_corta(o.codigo_corto)
    return result


def admin_or_owner(u, pedido):
    return u.rol in ('admin', 'cocina', 'caja') or pedido.usuario_id == u.id


def valid_pass(p):
    return isinstance(p, str) and len(p) >= 10 and any(c.isalpha() for c in p) and any(c.isdigit() for c in p)


@app.errorhandler(413)
def too_large(_):
    return fail('La imagen supera el máximo de 5 MB.', 413)


@app.errorhandler(404)
def not_found(_):
    return fail('No se encontró el recurso.', 404)


@app.get('/api/health')
def health():
    # Exponer una pasarela solo si la verificación en el servidor está habilitada.
    # El cliente nunca ve claves secretas ni puede acreditar un pago.
    return jsonify({'ok': True, 'sistema': 'CAFORIA', 'modo_pruebas': ACADEMIC_PAYMENTS,
                    'pagos_academicos_habilitados': ACADEMIC_PAYMENTS,
                    'pagos_reales_habilitados': REAL_PAYMENTS,
                    'pasarelas': {
                        'stripe': False,  # CAFORIA usa una sola pasarela: Mercado Pago.
                        'mercadopago': REAL_PAYMENTS and bool(os.getenv('MERCADOPAGO_ACCESS_TOKEN'))
                        and bool(os.getenv('MERCADOPAGO_WEBHOOK_SECRET'))
                        and PUBLIC_URL.startswith('https://')
                    }})


@app.post('/api/auth/registro')
def register():
    d = body()
    nombre = str(d.get('nombre', '')).strip()
    correo = str(d.get('correo', '')).lower().strip()
    password = d.get('password', '')
    if len(nombre) < 2 or '@' not in correo or len(correo) > 190 or not valid_pass(password):
        return fail('Nombre, correo y contraseña (mínimo 10 caracteres, letras y números) requeridos.')
    if Usuario.query.filter_by(correo=correo).first():
        return fail('El correo ya está registrado.', 409)
    u = Usuario(nombre=nombre, correo=correo, password_hash=generate_password_hash(password), rol='cliente')
    db.session.add(u)
    db.session.commit()
    return jsonify({'mensaje': 'Cuenta creada.', 'usuario': user_json(u)}), 201


@app.post('/api/auth/login')
def login():
    d = body()
    email = str(d.get('correo', '')).lower().strip()
    u = Usuario.query.filter_by(correo=email).first()
    if not u or not u.activo or not check_password_hash(u.password_hash, d.get('password', '')):
        return fail('Credenciales incorrectas.', 401)
    if not SECRET or SECRET.startswith('CAMBIAR_'):
        return fail('El servidor debe configurar JWT_SECRET.', 503)
    t = jwt.encode({'sub': str(u.id), 'exp': datetime.now(timezone.utc) + timedelta(hours=8)}, SECRET, algorithm='HS256')
    return jsonify({'token': t, 'usuario': user_json(u)})


@app.get('/api/auth/yo')
@login_required()
def me(u):
    return jsonify(user_json(u))


@app.get('/api/productos')
def get_products():
    u = actor()
    all_items = request.args.get('todos') == '1' and u and u.rol in ('admin', 'cocina', 'almacen')
    q = Producto.query.order_by(Producto.id.desc())
    if not all_items:
        q = q.filter_by(activo=True)
    return jsonify([product_json(p, include_recipe=bool(all_items)) for p in q.all()])


@app.get('/api/insumos')
@login_required('admin', 'almacen', 'cocina', 'compras')
def get_supplies(u):
    return jsonify([insumo_json(i) for i in Insumo.query.order_by(Insumo.nombre).all()])


@app.get('/api/proveedores')
@login_required('admin', 'almacen', 'compras')
def get_suppliers(u):
    return jsonify([supplier_json(p) for p in Proveedor.query.order_by(Proveedor.nombre).all()])


def save_image(file, required=False):
    if file is None or not file.filename:
        if required:
            raise ValueError('Selecciona una imagen para el producto nuevo.')
        return None
    try:
        img = Image.open(file.stream)
        img.verify()
        file.stream.seek(0)
        img = Image.open(file.stream)
        if img.width > 5000 or img.height > 5000 or img.width < 100 or img.height < 100:
            raise ValueError('La imagen debe medir entre 100 y 5000 píxeles por lado.')
        if img.format not in ('PNG', 'JPEG', 'WEBP'):
            raise ValueError('Solo se permiten fotografías PNG, JPG o WEBP.')
        img = img.convert('RGB')
        ext = '.jpg'
        name = secrets.token_hex(16) + ext
        out = BASE / 'uploads' / name
        img.thumbnail((1600, 1600))
        img.save(out, format='JPEG', quality=85, optimize=True)
        return '/uploads/' + name
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError('La imagen seleccionada no es válida.') from e


@app.get('/uploads/<path:filename>')
def uploaded(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


def parse_recipe(value, allow_empty=False):
    """Valida cantidades e insumos. V13 permite fichas inactivas sin receta."""
    try:
        recipe = json.loads(value) if isinstance(value, str) else value
        if not isinstance(recipe, list) or (not recipe and not allow_empty):
            raise ValueError('La receta debe contener al menos un ingrediente.')
        seen, result = set(), []
        for r in recipe:
            iid = int(r['insumo_id'])
            qty = D(r['cantidad'])
            if not qty.is_finite() or qty <= 0 or iid in seen:
                raise ValueError('Ingredientes repetidos o cantidades incorrectas.')
            ins = db.session.get(Insumo, iid)
            if not ins or not ins.activo:
                raise ValueError('Uno de los insumos no existe o está desactivado.')
            seen.add(iid)
            result.append((iid, qty))
        return result
    except (TypeError, KeyError, json.JSONDecodeError, ArithmeticError, OverflowError) as e:
        raise ValueError('Verifica los ingredientes y cantidades de la receta.') from e


def assign_recipe(producto, items):
    producto.receta.clear()
    db.session.flush()
    for iid, qty in items:
        producto.receta.append(RecetaLinea(insumo_id=iid, cantidad=qty))
    db.session.flush()


# Familias originales de CAFORIA V13.
CATEGORIAS_V13 = ('Café', 'Matcha', 'Malteadas', 'Pay de queso', 'Flan napolitano')
POSTRES_V13 = ('Pay de queso', 'Flan napolitano')


def nombre_producto_ocupado(nombre, excluir_id=None):
    consulta = Producto.query.filter(func.lower(Producto.nombre) == nombre.lower())
    if excluir_id is not None:
        consulta = consulta.filter(Producto.id != excluir_id)
    return consulta.first() is not None


def receta_publicable(p):
    """Una ficha solo puede publicarse con receta y con insumos activos."""
    return bool(p.receta) and all(
        linea.insumo is not None and linea.insumo.activo and D(linea.cantidad) > 0
        for linea in p.receta
    )


@app.post('/api/productos')
@login_required('admin')
def create_product(u):
    f = request.form
    try:
        name = f.get('nombre', '').strip()
        cat = f.get('categoria', '').strip()
        if len(name) < 2 or len(name) > 90 or cat not in CATEGORIAS_V13:
            return fail('Revisa el nombre y la categoría del producto.')
        if nombre_producto_ocupado(name):
            return fail('Ya existe un producto con ese nombre.')
        margin = D(f.get('ganancia_pct', '80'))
        if not margin.is_finite() or margin < 0 or margin > 2000:
            return fail('Porcentaje de ganancia fuera de rango.')
        # Decisión específica aceptada por el usuario: si trae receta válida,
        # publicar inmediatamente; una ficha sin receta permanece inactiva.
        # Conservamos el resto de las validaciones de V13.
        lines = parse_recipe(f.get('receta', '[]'), allow_empty=True)
        if cat in POSTRES_V13 and f.get('receta_por_lote') == 'true':
            yield_size = int(f.get('rendimiento_lote', 10))
            if not 1 <= yield_size <= 1000:
                return fail('Rendimiento de lote inválido.')
            lines = [(iid, qty / D(yield_size)) for iid, qty in lines]
        image = save_image(request.files.get('imagen'), required=True)
        if cat in POSTRES_V13 and not 1 <= int(f.get('rendimiento_lote', 10)) <= 1000:
            return fail('Indica un rendimiento de lote válido.')
        p = Producto(nombre=name, categoria=cat, descripcion=f.get('descripcion', '').strip(),
                     imagen=image, ganancia_pct=margin, activo=bool(lines),
                     tipo='lote' if cat in POSTRES_V13 else 'directo',
                     rendimiento_lote=int(f.get('rendimiento_lote', 10)) if cat in POSTRES_V13 else 1)
        db.session.add(p)
        db.session.flush()
        if lines:
            assign_recipe(p, lines)
        p.precio = rec_price(p)
        db.session.commit()
        return jsonify(product_json(p, True)), 201
    except (ValueError, ArithmeticError, OverflowError) as e:
        db.session.rollback()
        return fail(str(e))


@app.put('/api/productos/<int:pid>')
@login_required('admin')
def update_product(u, pid):
    p = db.session.get(Producto, pid)
    if not p:
        return fail('Producto no encontrado.', 404)
    f = request.form
    try:
        name = f.get('nombre', p.nombre).strip()
        cat = f.get('categoria', p.categoria).strip()
        margin = D(f.get('ganancia_pct', p.ganancia_pct))
        if len(name) < 2 or len(name) > 90 or cat not in CATEGORIAS_V13 or not margin.is_finite() or margin < 0 or margin > 2000:
            return fail('Datos de producto incorrectos.')
        if nombre_producto_ocupado(name, excluir_id=pid):
            return fail('Ya existe un producto con ese nombre.')
        # V13 no permite cambiar de producto por unidad a postre por lote.
        if (p.categoria in POSTRES_V13) != (cat in POSTRES_V13):
            return fail('No puedes cambiar entre bebida por unidad y postre por lote. Crea una ficha nueva.')
        p.nombre, p.categoria, p.descripcion, p.ganancia_pct = name, cat, f.get('descripcion', p.descripcion), margin
        if p.tipo == 'lote' and 'rendimiento_lote' in f:
            rendimiento = int(f.get('rendimiento_lote'))
            if rendimiento < 1 or rendimiento > 1000:
                return fail('El rendimiento por lote debe ser de 1 a 1000 porciones.')
            p.rendimiento_lote = rendimiento
        img = save_image(request.files.get('imagen'))
        if img:
            p.imagen = img
        if 'receta' in f:
            nuevas_lineas = parse_recipe(f['receta'], allow_empty=True)
            if p.tipo == 'lote' and f.get('receta_por_lote') == 'true':
                nuevas_lineas = [(iid, qty / D(p.rendimiento_lote)) for iid, qty in nuevas_lineas]
            if not nuevas_lineas and p.activo and f.get('activo') != 'false':
                db.session.rollback()
                return fail('Desactiva primero el producto antes de vaciar su receta.')
            assign_recipe(p, nuevas_lineas)
        if 'activo' in f:
            nuevo_estado = f.get('activo')
            if nuevo_estado not in ('true', 'false'):
                db.session.rollback()
                return fail('Estado del producto incorrecto.')
            if nuevo_estado == 'true' and not receta_publicable(p):
                db.session.rollback()
                return fail('Primero completa una receta con ingredientes activos para publicar el producto.')
            p.activo = nuevo_estado == 'true'
        if p.activo and not receta_publicable(p):
            db.session.rollback()
            return fail('Un producto publicado debe conservar ingredientes activos en su receta.')
        p.precio = rec_price(p)
        db.session.commit()
        return jsonify(product_json(p, True))
    except (ValueError, ArithmeticError, OverflowError) as e:
        db.session.rollback()
        return fail(str(e))


@app.delete('/api/productos/<int:pid>')
@login_required('admin')
def delete_product(u, pid):
    p = db.session.get(Producto, pid)
    if not p:
        return fail('Producto no encontrado.', 404)
    if request.args.get('definitivo') == '1':
        if PedidoLinea.query.filter_by(producto_id=pid).first() or Produccion.query.filter_by(producto_id=pid).first():
            return fail('No se puede eliminar: existe historial. Usa Desactivar para conservar las ventas.', 409)
        stock = db.session.get(StockTerminado, pid)
        if stock and stock.porciones > 0:
            return fail('Primero gestiona las porciones terminadas que siguen en inventario.', 409)
        if stock: db.session.delete(stock)
        db.session.delete(p)
        db.session.commit()
        return jsonify({'mensaje':'Producto eliminado porque no tenía operaciones históricas.'})
    p.activo = False  # baja lógica: conserva el historial de ventas
    db.session.commit()
    return jsonify({'mensaje': 'Producto desactivado; conserva su historial.'})


@app.delete('/api/productos/<int:pid>/receta')
@login_required('admin')
def delete_product_recipe(u, pid):
    p = Producto.query.filter_by(id=pid).with_for_update().first()
    if not p: return fail('Producto no encontrado.',404)
    st = db.session.get(StockTerminado, pid)
    if st and st.porciones > 0:
        return fail('No puedes eliminar la receta mientras haya porciones terminadas.',409)
    p.activo = False
    p.receta.clear()
    p.precio = D('0')
    db.session.commit()
    return jsonify({'mensaje':'Receta eliminada. Producto desactivado; ventas históricas intactas.'})


@app.route('/api/insumos/<int:iid>', methods=['PUT', 'DELETE'])
@app.route('/api/insumos', methods=['POST'])
@login_required('admin', 'almacen')
def modify_supply(u, iid=None):
    if request.method == 'DELETE':
        ins = db.session.get(Insumo, iid)
        if not ins:
            return fail('Insumo no encontrado.', 404)
        if request.args.get('definitivo') == '1':
            # Nunca borrar existencias ni referencias contables o recetas históricas.
            if (D(ins.existencia) != 0 or RecetaLinea.query.filter_by(insumo_id=iid).first()
                or Movimiento.query.filter_by(insumo_id=iid).first()
                or CompraLinea.query.filter_by(insumo_id=iid).first()
                or Incidencia.query.filter_by(insumo_id=iid).first()):
                return fail('El insumo tiene existencias o historial. Usa Desactivar.',409)
            db.session.delete(ins);db.session.commit()
            return jsonify({'mensaje':'Insumo sin historial eliminado.'})
        ins.activo = False
        db.session.commit()
        return jsonify({'mensaje': 'Insumo desactivado.'})
    d = body()
    try:
        ins = db.session.get(Insumo, iid) if iid else Insumo()
        if ins is None:
            return fail('Insumo no encontrado.', 404)
        ins.nombre = str(d.get('nombre', ins.nombre if iid else '')).strip()
        ins.unidad = str(d.get('unidad', ins.unidad if iid else '')).strip()
        ins.minimo = D(d.get('minimo', ins.minimo if iid else 0))
        ins.cantidad_paquete = D(d.get('cantidad_paquete', ins.cantidad_paquete if iid else 1))
        ins.precio_paquete = D(d.get('precio_paquete', ins.precio_paquete if iid else 0))
        ins.proveedor_id = int(d.get('proveedor_id')) if d.get('proveedor_id') else None
        if not ins.nombre or not ins.unidad or ins.minimo < 0 or ins.cantidad_paquete <= 0 or ins.precio_paquete < 0:
            return fail('Datos de insumo incorrectos.')
        if not iid:
            ins.existencia = D('0')  # dar de alta sin movimiento inicial
            db.session.add(ins)
        else:
            # Recalcular precios de venta si cambió el costo de este insumo.
            affected = db.session.query(RecetaLinea.producto_id).filter_by(insumo_id=iid).distinct().all()
            for (pid,) in affected:
                product = db.session.get(Producto, pid)
                if product:
                    product.precio = rec_price(product)
        db.session.commit()
        return jsonify(insumo_json(ins)), 201 if not iid else 200
    except (ValueError, ArithmeticError, IntegrityError) as e:
        db.session.rollback()
        return fail('No se pudo guardar: revisa nombre, proveedor y cantidades.')


@app.post('/api/insumos/<int:iid>/entrada')
@login_required('admin', 'almacen')
def supply_entry(u, iid):
    # PASO 85: stock de proveedores solo mediante recepción de una OC.
    return fail('La entrada manual está deshabilitada. Registra la recepción desde Compras.', 403)


@app.route('/api/proveedores/<int:sid>', methods=['PUT', 'DELETE'])
@app.route('/api/proveedores', methods=['POST'])
@login_required('admin', 'compras', 'almacen')
def modify_supplier(u, sid=None):
    p = db.session.get(Proveedor, sid) if sid else Proveedor()
    if sid and not p:
        return fail('Proveedor no encontrado.', 404)
    if request.method == 'DELETE':
        p.activo = False
    else:
        d = body()
        p.nombre = str(d.get('nombre', p.nombre if sid else '')).strip()
        p.telefono = str(d.get('telefono', p.telefono or '')).strip()
        p.correo = str(d.get('correo', p.correo or '')).strip()
        p.notas = str(d.get('notas', p.notas or '')).strip()
        if not p.nombre:
            return fail('Escribe el nombre del proveedor.')
        if not sid:
            db.session.add(p)
    db.session.commit()
    return jsonify(supplier_json(p))


def saldo_sellos(usuario_id):
    """Saldo basado exclusivamente en movimientos persistidos."""
    ganados = int(db.session.query(func.coalesce(func.sum(MovimientoSello.cantidad), 0))
                  .filter(MovimientoSello.usuario_id == usuario_id).scalar() or 0)
    ajustes = int(db.session.query(func.coalesce(func.sum(AjusteSello.cantidad), 0))
                  .filter(AjusteSello.usuario_id == usuario_id).scalar() or 0)
    return ganados + ajustes


@app.post('/api/pedidos')
@login_required('cliente', 'admin')
def new_order(u):
    # Bloquea el registro de este cliente hasta terminar la reserva de sellos.
    Usuario.query.filter_by(id=u.id).with_for_update().first()
    d = body()
    items = d.get('items', [])
    nombre_recoge = str(d.get('nombre_recoge', '')).strip()
    nota_cocina = str(d.get('nota_cocina', '')).strip()
    correo_contacto = str(d.get('correo_contacto', '')).strip().lower()
    telefono_contacto = re.sub(r'[^0-9]', '', str(d.get('telefono_contacto', '')))
    acepta_condiciones = d.get('acepta_condiciones') is True
    try:
        minutos = int(d.get('minutos', 30))
    except (TypeError, ValueError):
        return fail('Tiempo de recolección inválido.')
    if not 2 <= len(nombre_recoge) <= 70:
        return fail('Escribe el nombre de quien recoge (2 a 70 caracteres).')
    if len(nota_cocina) > 180:
        return fail('Las instrucciones para cocina exceden 180 caracteres.')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', correo_contacto) or len(correo_contacto) > 190:
        return fail('Introduce un correo de contacto válido.')
    if not re.fullmatch(r'[0-9]{10}', telefono_contacto):
        return fail('Introduce un teléfono de contacto de 10 dígitos.')
    if not acepta_condiciones:
        return fail('Debes confirmar los datos y aceptar las condiciones del pedido.')
    if minutos not in (20, 30, 45, 60):
        return fail('Selecciona un tiempo de recogida permitido.')
    if not isinstance(items, list) or not items or len(items) > 40:
        return fail('El carrito está vacío o es demasiado grande.')
    aggregate = defaultdict(int)
    try:
        for x in items:
            qty = int(x['cantidad'])
            if qty < 1 or qty > 25:
                raise ValueError()
            aggregate[int(x['producto_id'])] += qty
        if sum(aggregate.values()) > 60:
            return fail('Máximo 60 unidades por pedido.')
        products = {p.id: p for p in Producto.query.filter(Producto.id.in_(aggregate.keys()), Producto.activo.is_(True)).all()}
        if len(products) != len(aggregate):
            return fail('Algún producto ya no está disponible.')
        needed = defaultdict(lambda: D('0'))
        finished = defaultdict(int)
        total, cost, lines = D('0'), D('0'), []
        for pid, qty in aggregate.items():
            p = products[pid]
            if not p.receta:
                return fail(f'{p.nombre} aún no tiene receta y no se puede vender.')
            snap = []
            if p.tipo == 'lote':
                finished[p.id] += qty
                # Las materias primas se descuentan al producir, NO al vender.
            else:
                for rl in p.receta:
                    needed[rl.insumo_id] += D(rl.cantidad) * qty
                    snap.append({'insumo_id': rl.insumo_id, 'cantidad': str(rl.cantidad)})
            total += D(p.precio) * qty
            cost += rec_cost(p) * qty
            lines.append((p, qty, snap))
        for iid, req in needed.items():
            ins = db.session.get(Insumo, iid)
            if not ins or not ins.activo or ins.existencia < req:
                return fail(f'No hay suficiente inventario de {ins.nombre if ins else "un insumo"}.')
        for pid, qty in finished.items():
            stock = db.session.get(StockTerminado, pid)
            if not stock or stock.porciones < qty:
                return fail(f'No hay porciones terminadas suficientes de {products[pid].nombre}.')
        # V13: cupones activos del 1 al 40 %, registrados internamente.
        subtotal = total
        codigo = str(d.get('codigo_promocion', '')).strip().upper()
        promo = None
        descuento_promo = D('0')
        if codigo:
            promo = Promocion.query.filter_by(codigo=codigo, activo=True).first()
            if not promo:
                return fail('El cupón no existe o no está activo.')
            descuento_promo = (subtotal * D(promo.porcentaje) / D('100')).quantize(D('0.01'), rounding=ROUND_HALF_UP)
        canje = d.get('canjear_sellos') is True
        descuento_sellos = D('0')
        if canje and promo:
            return fail('Los cupones y el canje de sellos no se acumulan.')
        if canje:
            # La recompensa se asigna una sola vez por pedido, a una bebida.
            bebidas = [D(p.precio) for p, qty, _ in lines if p.categoria in ('Café', 'Matcha', 'Malteadas') and qty > 0]
            if not bebidas:
                return fail('El canje necesita al menos una bebida.')
            saldo = saldo_sellos(u.id)
            # Los pedidos acreditados ya descuentan sellos en movimientos_sellos.
            # Solo se reserva provisionalmente lo que sigue sin pago confirmado.
            reservas = Pedido.query.filter(Pedido.usuario_id == u.id, Pedido.canje_sellos.is_(True),
                       Pedido.estado == 'PendientePago', Pedido.estado_pago == 'pendiente').count()
            if saldo - 9 * reservas < 9:
                return fail('Aún no tienes nueve sellos disponibles para el canje.')
            descuento_sellos = min(min(bebidas), subtotal - descuento_promo)
        total = max(D('0'), subtotal - descuento_promo - descuento_sellos)
        o = Pedido(folio='CA-' + uuid.uuid4().hex[:10].upper(), token=secrets.token_urlsafe(32),
                   codigo_corto=nueva_clave_corta(),
                   usuario_id=u.id, total=total, subtotal=subtotal,
                   descuento_promo=descuento_promo, descuento_sellos=descuento_sellos,
                   promocion_id=promo.id if promo else None, canje_sellos=canje,
                   costo_estimado=cost, estado='PendientePago',
                   nombre_recoge=nombre_recoge, nota_cocina=nota_cocina, minutos=minutos,
                   correo_contacto=correo_contacto, telefono_contacto=telefono_contacto,
                   condiciones_aceptadas_en=now())
        db.session.add(o)
        db.session.flush()
        for p, qty, snap in lines:
            db.session.add(PedidoLinea(pedido_id=o.id, producto_id=p.id, nombre_producto=p.nombre,
                                      cantidad=qty, precio_unitario=p.precio, ingredientes_json=snap))
        db.session.commit()
        return jsonify(order_json(o)), 201
    except (ValueError, TypeError, KeyError, ArithmeticError):
        db.session.rollback()
        return fail('Las cantidades del carrito no son válidas.')


def mark_paid(oid, provider, reference):
    """Único punto de acreditación: bloquea stock y evita doble consumo."""
    try:
        o = Pedido.query.filter_by(id=oid).with_for_update().first()
        if not o:
            return False, 'Pedido inexistente.'
        if o.estado_pago == 'pagado':
            return True, 'El pedido ya estaba pagado.'
        if o.estado != 'PendientePago':
            return False, 'Pedido no está pendiente de pago.'
        needed = defaultdict(lambda: D('0'))
        finished = defaultdict(int)
        for line in o.lineas:
            if not line.ingredientes_json and line.producto_id:
                p = db.session.get(Producto, line.producto_id)
                if p and p.tipo == 'lote':
                    finished[p.id] += line.cantidad
                    continue
            for ingredient in line.ingredientes_json:
                needed[int(ingredient['insumo_id'])] += D(ingredient['cantidad']) * line.cantidad
        # Bloqueo en orden fijo contra cobros simultáneos
        locked = {}
        for iid in sorted(needed):
            i = Insumo.query.filter_by(id=iid).with_for_update().first()
            if not i or not i.activo or i.existencia < needed[iid]:
                db.session.rollback()
                return False, 'No hay inventario para acreditar el pedido; gestionar devolución/reconciliación.'
            locked[iid] = i
        # Reservar y descontar porciones de postres ya elaborados.
        stocks = {}
        for pid in sorted(finished):
            st = StockTerminado.query.filter_by(producto_id=pid).with_for_update().first()
            if not st or st.porciones < finished[pid]:
                db.session.rollback()
                return False, 'No hay porciones disponibles; revisar el pedido antes de acreditar.'
            stocks[pid] = st
        if o.promocion_id:
            promo = Promocion.query.filter_by(id=o.promocion_id).with_for_update().first()
            if not promo:
                db.session.rollback()
                return False, 'El cupón del pedido no está disponible.'
            promo.usos += 1
        for iid, req in needed.items():
            locked[iid].existencia -= req
            db.session.add(Movimiento(insumo_id=iid, tipo='consumo', cantidad=req,
                                      referencia=o.folio, usuario_id=o.usuario_id))
        for pid, qty in finished.items():
            stocks[pid].porciones -= qty
        # Un canje confirmado se refleja de inmediato en la tarjeta digital.
        # Se ejecuta dentro de la misma transacción del pago y del inventario.
        if o.canje_sellos:
            Usuario.query.filter_by(id=o.usuario_id).with_for_update().first()
            anterior = MovimientoSello.query.filter_by(pedido_id=o.id, tipo='canje').first()
            if anterior is None:
                if saldo_sellos(o.usuario_id) < 9:
                    db.session.rollback()
                    return False, 'El saldo de sellos ya no permite confirmar este canje.'
                db.session.add(MovimientoSello(usuario_id=o.usuario_id, pedido_id=o.id,
                                               tipo='canje', cantidad=-9))
        o.estado_pago = 'pagado'
        o.estado = 'Nuevo'
        o.metodo_pago = provider
        o.referencia_pago = str(reference)
        o.pagado_en = now()
        o.consumido = True
        db.session.commit()
        return True, 'Pago acreditado y enviado a cocina.'
    except IntegrityError:
        db.session.rollback()
        return False, 'Referencia de pago duplicada.'
    except Exception:
        db.session.rollback()
        app.logger.exception('Error al acreditar pedido')
        return False, 'Error interno de acreditación.'


@app.post('/api/pedidos/<int:oid>/cancelar')
@login_required('cliente', 'admin')
def cancelar_pedido(u, oid):
    datos = body()
    motivo = str(datos.get('motivo','Cancelación solicitada por el cliente')).strip()
    if not 5 <= len(motivo) <= 240: return fail('Indica un motivo de 5 a 240 caracteres.')
    try:
        o = Pedido.query.filter_by(id=oid).with_for_update().first()
        if not o or (u.rol == 'cliente' and o.usuario_id != u.id):
            return fail('Pedido no encontrado.',404)
        if o.estado != 'Nuevo' and not (o.estado == 'PendientePago' and o.estado_pago == 'pendiente'):
            return fail('Solo se permite cancelar antes de iniciar la preparación.',409)
        if CancelacionPedido.query.filter_by(pedido_id=oid).first():
            return fail('El pedido ya fue cancelado.',409)
        era_pagado = o.estado_pago == 'pagado'
        if era_pagado and o.pagado_en and Corte.query.filter_by(fecha=fecha_negocio(o.pagado_en)).first():
            return fail('El corte del día ya está cerrado. La cancelación necesita conciliación administrativa.',409)
        if era_pagado and not ((o.metodo_pago or '').startswith('ACADEMICO:') or 'PRUEBA' in (o.metodo_pago or '').upper()):
            return fail('El pago externo requiere una devolución verificada con el proveedor. No se puede anular automáticamente.',409)
        if era_pagado and o.consumido:
            # Todo lo que se descuenta de la venta debe restituirse, sin tocar lotes producidos.
            needed = defaultdict(lambda: D('0')); finished = defaultdict(int)
            for line in o.lineas:
                if not line.ingredientes_json:
                    producto = db.session.get(Producto,line.producto_id) if line.producto_id else None
                    if not producto or producto.tipo != 'lote':
                        return fail('El pedido no tiene una instantánea de inventario completa; requiere revisión administrativa.',409)
                    finished[line.producto_id] += line.cantidad
                else:
                    for item in line.ingredientes_json:
                        needed[int(item['insumo_id'])] += D(item['cantidad']) * line.cantidad
            for iid,qty in sorted(needed.items()):
                ins = Insumo.query.filter_by(id=iid).with_for_update().first()
                if not ins: return fail('Falta un insumo histórico; cancelación manual requerida.',409)
                ins.existencia += qty
                db.session.add(Movimiento(insumo_id=iid,tipo='entrada',cantidad=qty,
                                           referencia='CANCEL:'+o.folio,usuario_id=u.id))
            for pid,qty in sorted(finished.items()):
                st = StockTerminado.query.filter_by(producto_id=pid).with_for_update().first()
                if not st: return fail('Falta stock de producto terminado.',409)
                st.porciones += qty
            o.consumido = False
        # Bloquea el usuario antes del balance para que el canje no se duplique en concurrencia.
        Usuario.query.filter_by(id=o.usuario_id).with_for_update().first()
        canje = MovimientoSello.query.filter_by(pedido_id=oid,tipo='canje').first()
        if canje and not MovimientoSello.query.filter_by(pedido_id=oid,tipo='reversion').first():
            db.session.add(MovimientoSello(usuario_id=o.usuario_id,pedido_id=oid,tipo='reversion',cantidad=9))
        if era_pagado and o.promocion_id:
            promo = Promocion.query.filter_by(id=o.promocion_id).with_for_update().first()
            if promo and promo.usos > 0: promo.usos -= 1
        db.session.add(CancelacionPedido(pedido_id=oid,motivo=motivo,solicitado_por=u.id,
                                         importe_anulado=o.total if era_pagado else D('0')))
        o.estado = 'Cancelado'
        o.estado_pago = 'cancelado'
        db.session.commit()
        return jsonify(order_json(o))
    except IntegrityError:
        db.session.rollback()
        return fail('La cancelación ya fue registrada. Actualiza tus pedidos.',409)
    except (ValueError, TypeError, ArithmeticError):
        db.session.rollback()
        return fail('No se pudo procesar la cancelación.',400)


@app.get('/api/pedidos/mios')
@login_required()
def my_orders(u):
    q = Pedido.query
    if u.rol == 'cliente':
        q = q.filter_by(usuario_id=u.id)
    elif u.rol not in ('admin', 'cocina', 'caja'):
        return fail('Sin permisos.', 403)
    return jsonify([order_json(o, include_qr=(o.usuario_id == u.id or u.rol in ('admin', 'cocina', 'caja')))
                    for o in q.order_by(Pedido.creado_en.desc(), Pedido.id.desc()).limit(250).all()])


@app.get('/api/pedidos/<int:oid>')
@login_required()
def get_order(u, oid):
    o = db.session.get(Pedido, oid)
    if not o or not admin_or_owner(u, o):
        return fail('Pedido no encontrado.', 404)
    return jsonify(order_json(o, include_qr=(o.usuario_id == u.id)))


@app.post('/api/pedidos/<int:oid>/pagar-prueba')
@login_required('cliente', 'admin')
def demo_pay(u, oid):
    # Nunca convertir una acción del navegador en pago confirmado.
    return fail('Pago de prueba desactivado. Utiliza una pasarela real.', 403)


# Operaciones de entorno académico: solo registran el movimiento en CAFORIA.
# Ninguna ruta de esta sección procesa datos de tarjeta ni envía dinero al banco.
ACADEMIC_METHODS = ('Mercado Pago', 'Google Pay', 'Apple Pay', 'Tarjeta digital')


def academic_disabled():
    if not ACADEMIC_PAYMENTS:
        return fail('El módulo de pago digital no está habilitado en esta instalación.', 503)
    return None


@app.post('/api/pedidos/<int:oid>/confirmar-pago-digital')
@login_required('cliente')
def academic_digital_payment(u, oid):
    disabled = academic_disabled()
    if disabled is not None:
        return disabled
    method = str(body().get('metodo', '')).strip()
    if method not in ACADEMIC_METHODS:
        return fail('Selecciona una forma de pago digital válida.')
    pedido = db.session.get(Pedido, oid)
    if not pedido or pedido.usuario_id != u.id:
        return fail('Pedido no encontrado.', 404)
    if pedido.estado_pago == 'pagado':
        return fail('El pedido ya está confirmado. Consulta Mis pedidos.', 409)
    if pedido.estado != 'PendientePago' or pedido.metodo_pago:
        return fail('Este pedido ya tiene una operación iniciada.', 409)
    referencia = f'ESCOLAR-{oid}-{secrets.token_hex(5).upper()}'
    success, message = mark_paid(oid, f'ACADEMICO:{method}', referencia)
    if not success:
        return fail(message, 409)
    return jsonify(order_json(db.session.get(Pedido, oid), include_qr=True))


@app.post('/api/pedidos/<int:oid>/registrar-transferencia')
@login_required('cliente')
def academic_transfer(u, oid):
    disabled = academic_disabled()
    if disabled is not None:
        return disabled
    referencia = str(body().get('referencia', '')).strip().upper()
    if not 6 <= len(referencia) <= 60 or any(ch not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for ch in referencia):
        return fail('La referencia debe contener entre 6 y 60 caracteres alfanuméricos.')
    pedido = Pedido.query.filter_by(id=oid).with_for_update().first()
    if not pedido or pedido.usuario_id != u.id:
        return fail('Pedido no encontrado.', 404)
    if pedido.estado != 'PendientePago' or pedido.metodo_pago:
        return fail('Este pedido ya tiene una operación iniciada.', 409)
    clave = 'ESCOLAR-SPEI-' + referencia
    if Pedido.query.filter_by(referencia_pago=clave).first():
        return fail('La referencia ya fue registrada.', 409)
    pedido.metodo_pago = 'ACADEMICO:Transferencia SPEI'
    pedido.referencia_pago = clave
    db.session.commit()
    return jsonify(order_json(pedido))


@app.get('/api/caja/operaciones')
@login_required('admin', 'caja')
def academic_cashier(u):
    disabled = academic_disabled()
    if disabled is not None:
        return disabled
    pedidos = (Pedido.query.filter(Pedido.metodo_pago.like('ACADEMICO:%'))
               .order_by(Pedido.creado_en.desc(), Pedido.id.desc()).limit(250).all())
    return jsonify([order_json(o) for o in pedidos])


@app.post('/api/caja/transferencias/<int:oid>/aprobar')
@login_required('admin', 'caja')
def academic_approve_transfer(u, oid):
    disabled = academic_disabled()
    if disabled is not None:
        return disabled
    pedido = Pedido.query.filter_by(id=oid).with_for_update().first()
    if not pedido or pedido.metodo_pago != 'ACADEMICO:Transferencia SPEI':
        return fail('Transferencia no encontrada.', 404)
    if pedido.estado_pago != 'pendiente' or pedido.estado != 'PendientePago' or not pedido.referencia_pago:
        return fail('La transferencia ya no está pendiente.', 409)
    reference = pedido.referencia_pago
    success, message = mark_paid(oid, 'ACADEMICO:Transferencia SPEI', reference)
    if not success:
        return fail(message, 409)
    return jsonify(order_json(db.session.get(Pedido, oid)))


@app.post('/api/caja/transferencias/<int:oid>/rechazar')
@login_required('admin', 'caja')
def academic_reject_transfer(u, oid):
    disabled = academic_disabled()
    if disabled is not None:
        return disabled
    pedido = Pedido.query.filter_by(id=oid).with_for_update().first()
    if not pedido or pedido.metodo_pago != 'ACADEMICO:Transferencia SPEI':
        return fail('Transferencia no encontrada.', 404)
    if pedido.estado_pago != 'pendiente' or pedido.estado != 'PendientePago':
        return fail('La transferencia ya no está pendiente.', 409)
    pedido.estado_pago = 'rechazado'
    pedido.estado = 'Cancelado'
    db.session.commit()
    return jsonify(order_json(pedido))


@app.post('/api/pedidos/<int:oid>/checkout')
@login_required('cliente', 'admin')
def checkout(u, oid):
    if not REAL_PAYMENTS:
        return fail('Los pagos reales aún no están habilitados en Flask.', 503)
    o = db.session.get(Pedido, oid)
    if not o or o.usuario_id != u.id or o.estado_pago != 'pendiente':
        return fail('Pedido no disponible para pagar.', 404)
    provider = body().get('pasarela', '')
    if provider != 'mercadopago':
        return fail('CAFORIA solo admite pagos en línea con Mercado Pago.', 400)
    if provider == 'mercadopago':
        token = os.getenv('MERCADOPAGO_ACCESS_TOKEN')
        if not token or not os.getenv('MERCADOPAGO_WEBHOOK_SECRET') or not PUBLIC_URL.startswith('https://'):
            return fail('Mercado Pago requiere credenciales, webhook firmado y URL HTTPS pública.', 503)
        data = {'items': [{'id': str(x.producto_id or x.id), 'title': x.nombre_producto,
                           'quantity': x.cantidad, 'unit_price': float(x.precio_unitario), 'currency_id': 'MXN'}
                          for x in o.lineas],
                'external_reference': str(o.id),
                # Solo pagos digitales: no generar referencias para pagar en efectivo.
                # Tarjetas, saldo MP y SPEI quedan sujetos a disponibilidad de la cuenta.
                'payment_methods': {
                    'excluded_payment_types': [{'id': 'ticket'}, {'id': 'atm'}]
                },
                'back_urls': {'success': FRONTEND + '/pedidos',
                              'failure': FRONTEND + '/pedidos', 'pending': FRONTEND + '/pedidos'}}
        if PUBLIC_URL.startswith('https://'):
            data['notification_url'] = PUBLIC_URL + '/api/webhooks/mercadopago'
        try:
            r = requests.post('https://api.mercadopago.com/checkout/preferences',
                              headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json',
                                       'X-Idempotency-Key': f'caforia-{oid}'}, json=data, timeout=15)
            r.raise_for_status()
            result = r.json()
            payment_url = result.get('init_point')
            if not payment_url or not payment_url.startswith('https://'):
                return fail('Mercado Pago no devolvió un enlace real HTTPS.', 502)
            return jsonify({'url': payment_url})
        except (requests.RequestException, ValueError):
            app.logger.exception('Error al crear preferencia de Mercado Pago')
            return fail('No fue posible generar el pago de Mercado Pago.', 502)
    return fail('Pasarela no admitida.')


@app.post('/api/webhooks/stripe')
def stripe_webhook():
    if not REAL_PAYMENTS:
        return fail('Pagos reales desactivados.', 403)
    secret = os.getenv('STRIPE_WEBHOOK_SECRET')
    if not secret:
        return fail('Webhook Stripe no configurado.', 503)
    try:
        event = stripe.Webhook.construct_event(request.data, request.headers.get('Stripe-Signature'), secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        return fail('Firma de Stripe inválida.', 400)
    if event['type'] in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
        session = event['data']['object']
        if session.get('payment_status') == 'paid':
            oid = int(session['client_reference_id'])
            o = db.session.get(Pedido, oid)
            cents = int(D(o.total) * 100) if o else -1
            if not o or session.get('currency', '').lower() != 'mxn' or int(session.get('amount_total') or 0) != cents:
                return fail('Importe o moneda no coinciden.', 400)
            ok, msg = mark_paid(oid, 'Stripe', session['id'])
            if not ok:
                app.logger.error('Acreditación Stripe pendiente: %s', msg)
                return fail(msg, 409)
    return jsonify({'recibido': True})


def valid_mp_signature():
    secret = os.getenv('MERCADOPAGO_WEBHOOK_SECRET', '')
    signature = request.headers.get('x-signature', '')
    request_id = request.headers.get('x-request-id', '')
    data_id = request.args.get('data.id') or request.args.get('id', '')
    if not secret or not signature or not request_id or not data_id:
        return False
    parts = dict(part.strip().split('=', 1) for part in signature.split(',') if '=' in part)
    ts_raw = parts.get('ts', '')
    try:
        t = int(ts_raw)
        if abs(datetime.now(timezone.utc).timestamp() - (t / 1000 if t > 100000000000 else t)) > 300:
            return False
    except ValueError:
        return False
    manifest = f'id:{str(data_id).lower()};request-id:{request_id};ts:{ts_raw};'
    digest = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, parts.get('v1', ''))


@app.post('/api/webhooks/mercadopago')
def mp_webhook():
    if not REAL_PAYMENTS:
        return fail('Pagos reales desactivados.', 403)
    if not valid_mp_signature():
        return fail('Firma de Mercado Pago inválida.', 401)
    d = body()
    kind = request.args.get('type') or d.get('type') or ''
    if kind != 'payment':
        return jsonify({'recibido': True})
    payment_id = request.args.get('data.id') or (d.get('data') or {}).get('id')
    if not payment_id or not str(payment_id).isdigit():
        return fail('Identificador de pago no válido.')
    try:
        response = requests.get(f'https://api.mercadopago.com/v1/payments/{payment_id}',
                                headers={'Authorization': 'Bearer ' + os.environ['MERCADOPAGO_ACCESS_TOKEN']}, timeout=15)
        response.raise_for_status()
        pay = response.json()
        if pay.get('status') != 'approved':
            return jsonify({'recibido': True})
        oid = int(pay['external_reference'])
        collector_expected = os.getenv('MERCADOPAGO_COLLECTOR_ID', '').strip()
        if collector_expected and str(pay.get('collector_id', '')) != collector_expected:
            return fail('El pago pertenece a otra cuenta receptora.', 400)
        o = db.session.get(Pedido, oid)
        if not o or pay.get('currency_id') != 'MXN' or D(pay.get('transaction_amount', 0)) != D(o.total):
            return fail('El pago no coincide con el pedido.', 400)
        ok, msg = mark_paid(oid, 'Mercado Pago', 'MP-' + str(payment_id))
        if not ok:
            app.logger.error('Acreditación MP pendiente: %s', msg)
            return fail(msg, 409)
        return jsonify({'recibido': True})
    except (requests.RequestException, KeyError, ValueError, ArithmeticError):
        app.logger.exception('Error en webhook MP')
        return fail('No se pudo verificar el pago.', 502)


@app.get('/api/cocina')
@login_required('admin', 'cocina', 'caja')
def kitchen_orders(u):
    q = Pedido.query.filter(Pedido.estado.in_(['Nuevo', 'Preparando', 'Listo']), Pedido.estado_pago == 'pagado')
    return jsonify([order_json(o) for o in q.order_by(Pedido.creado_en.desc(), Pedido.id.desc()).all()])


@app.patch('/api/pedidos/<int:oid>/estado')
@login_required('admin', 'cocina')
def change_status(u, oid):
    o = Pedido.query.filter_by(id=oid).with_for_update().first()
    if not o:
        return fail('Pedido no encontrado.', 404)
    new = body().get('estado')
    valid = {'Nuevo': 'Preparando', 'Preparando': 'Listo'}
    if o.estado_pago != 'pagado' or valid.get(o.estado) != new:
        return fail('Transición de estado no permitida.', 409)
    o.estado = new
    db.session.commit()
    return jsonify(order_json(o))


def buscar_pedido_recoleccion(raw, bloquear=False):
    """Acepta QR original o clave corta. NO acepta folios como autorización."""
    valor = str(raw or '').strip()
    if not valor or len(valor) > 150:
        return None
    clave = re.sub(r'[\s-]+', '', valor.upper())
    if CLAVE_PATRON.fullmatch(clave):
        consulta = Pedido.query.filter_by(codigo_corto=clave)
    elif valor.startswith('CAFORIA:'):
        consulta = Pedido.query.filter_by(token=valor[len('CAFORIA:'):].strip())
    else:
        # Compatibilidad con el token largo pegado directamente en versiones previas.
        consulta = Pedido.query.filter_by(token=valor)
    return (consulta.with_for_update() if bloquear else consulta).first()


@app.post('/api/cocina/escanear')
@login_required('admin', 'cocina', 'caja')
def scan(u):
    if not permitir_consulta_recoleccion():
        return fail('Demasiadas verificaciones. Espera un minuto.', 429)
    o = buscar_pedido_recoleccion(body().get('codigo'))
    if not o:
        return fail('Código de recolección no identificado.', 404)
    if o.estado_pago != 'pagado':
        return fail('Este pedido no tiene un pago confirmado.', 409)
    if o.estado == 'Entregado':
        return fail('Este pedido ya fue entregado; la clave no puede volver a utilizarse.', 409)
    if o.estado == 'Cancelado':
        return fail('Este pedido fue cancelado.', 409)
    return jsonify(order_json(o))


@app.post('/api/cocina/entregar')
@login_required('admin', 'cocina', 'caja')
def deliver(u):
    if not permitir_consulta_recoleccion():
        return fail('Demasiadas verificaciones. Espera un minuto.', 429)
    o = buscar_pedido_recoleccion(body().get('codigo'), bloquear=True)
    if not o:
        return fail('Código de recolección no identificado.', 404)
    if o.estado_pago != 'pagado' or o.estado != 'Listo':
        return fail('Solo se puede entregar un pedido pagado y listo; no puede entregarse dos veces.', 409)
    o.estado = 'Entregado'
    o.entregado_en = now()
    o.entregado_por = u.id
    # PASO 80 · Fidelidad: un (1) sello por PEDIDO pagado y entregado,
    # sin importar el número o la categoría de productos incluidos.
    # En el décimo pedido, si se usó la recompensa, se canjean los nueve
    # sellos al confirmar el pago y ese pedido NO genera un sello nuevo.
    # Conservamos compatibilidad con canjes históricos anteriores.
    if o.canje_sellos and not MovimientoSello.query.filter_by(pedido_id=o.id, tipo='canje').first():
        db.session.add(MovimientoSello(usuario_id=o.usuario_id, pedido_id=o.id,
                                       tipo='canje', cantidad=-9))
    if not o.canje_sellos and not MovimientoSello.query.filter_by(pedido_id=o.id, tipo='ganado').first():
        db.session.add(MovimientoSello(usuario_id=o.usuario_id, pedido_id=o.id,
                                       tipo='ganado', cantidad=1))
    db.session.commit()
    return jsonify(order_json(o))


@app.route('/api/compras', methods=['GET', 'POST'])
@login_required('admin', 'almacen', 'compras')
def purchases(u):
    if request.method == 'GET':
        return jsonify([purchase_json(c) for c in Compra.query.order_by(Compra.id.desc()).limit(150).all()])
    d = body()
    try:
        supplier = db.session.get(Proveedor, int(d.get('proveedor_id')))
        if not supplier or not supplier.activo:
            return fail('Selecciona un proveedor activo.')
        rows = d.get('items', [])
        if not rows:
            return fail('Agrega insumos a la orden de compra.')
        c = Compra(proveedor_id=supplier.id, creado_por=u.id)
        db.session.add(c)
        db.session.flush()
        for row in rows:
            ins = db.session.get(Insumo, int(row['insumo_id']))
            qty = D(row['cantidad'])
            if not ins or ins.proveedor_id != supplier.id or qty <= 0 or not ins.activo:
                return fail('Solo puedes comprar insumos de este proveedor.')
            db.session.add(CompraLinea(compra_id=c.id, insumo_id=ins.id, cantidad=qty,
                                       precio=D(ins.precio_paquete) / D(ins.cantidad_paquete)))
        db.session.commit()
        return jsonify(purchase_json(c)), 201
    except (ValueError, ArithmeticError, TypeError, KeyError):
        db.session.rollback()
        return fail('Orden de compra incorrecta.')


def purchase_json(c):
    return {'id': c.id, 'proveedor': c.proveedor.nombre, 'proveedor_id': c.proveedor_id,
            'estado': c.estado, 'creado_en': ts(c.creado_en),
            'items': [{'insumo_id': r.insumo_id, 'nombre': r.insumo.nombre, 'cantidad': float(r.cantidad),
                       'precio_unitario': float(r.precio)} for r in c.items]}


@app.patch('/api/compras/<int:cid>/recibir')
@login_required('admin', 'almacen')
def receive(u, cid):
    c = Compra.query.filter_by(id=cid).with_for_update().first()
    if not c or c.estado == 'recibida':
        return fail('Compra inexistente o ya recibida.', 409)
    for row in sorted(c.items, key=lambda x: x.insumo_id):
        ins = Insumo.query.filter_by(id=row.insumo_id).with_for_update().first()
        ins.existencia += D(row.cantidad)
        db.session.add(Movimiento(insumo_id=ins.id, tipo='entrada', cantidad=row.cantidad,
                                  referencia=f'OC-{c.id}', usuario_id=u.id))
    c.estado, c.recibido_en = 'recibida', now()
    db.session.commit()
    return jsonify(purchase_json(c))


@app.route('/api/incidencias', methods=['GET', 'POST'])
@login_required('admin', 'cocina', 'almacen', 'compras')
def incidents(u):
    if request.method == 'GET':
        q = Incidencia.query.order_by(Incidencia.creado_en.desc())
        return jsonify([incident_json(x) for x in q.limit(150).all()])
    d = body()
    text = str(d.get('detalle', '')).strip()
    if not text or len(text) > 500:
        return fail('Escribe qué hace falta o cuál es el problema (máximo 500 caracteres).')
    i = Incidencia(usuario_id=u.id, area='almacen', detalle=text,
                   insumo_id=int(d['insumo_id']) if d.get('insumo_id') else None,
                   prioridad=d.get('prioridad') if d.get('prioridad') in ('normal', 'alta', 'urgente') else 'normal')
    db.session.add(i)
    db.session.commit()
    return jsonify(incident_json(i)), 201


def incident_json(i):
    eventos = (IncidenciaSeguimiento.query.filter_by(incidencia_id=i.id)
               .order_by(IncidenciaSeguimiento.creado_en.asc(), IncidenciaSeguimiento.id.asc()).all())
    return {'id': i.id, 'detalle': i.detalle, 'prioridad': i.prioridad, 'area': i.area,
            'insumo_id': i.insumo_id, 'insumo': i.insumo.nombre if i.insumo else '',
            'estado': i.estado, 'creado_en': ts(i.creado_en),
            'responsable_id': i.responsable_id,
            'responsable': i.responsable.nombre if i.responsable else '',
            'nota_atencion': i.nota_atencion or '',
            'atendido_en': ts(i.atendido_en) if i.atendido_en else None,
            'atendido_por': i.atendido_por,
            'seguimiento': [dict(id=e.id, estado_anterior=e.estado_anterior,
                               estado_nuevo=e.estado_nuevo, nota=e.nota,
                               usuario_id=e.usuario_id, creado_en=ts(e.creado_en)) for e in eventos]}


@app.patch('/api/incidencias/<int:iid>')
@login_required('admin', 'almacen')
def resolve_incident(u, iid):
    """Pendiente -> En proceso -> Atendida; acciones auditadas en MySQL.

    No altera existencias: reponer insumos exige compra/entrada por su flujo específico.
    """
    data = body()
    target = str(data.get('estado', '')).strip().lower()
    if target not in ('en_proceso', 'atendida'):
        return fail('Selecciona iniciar atención o marcar atendida.')
    nota = str(data.get('nota', '')).strip()
    if target == 'atendida' and not 10 <= len(nota) <= 500:
        return fail('Describe la acción realizada (mínimo 10, máximo 500 caracteres).')
    if len(nota) > 500:
        return fail('Las observaciones no pueden superar 500 caracteres.')
    i = Incidencia.query.filter_by(id=iid).with_for_update().first()
    if not i:
        return fail('Reporte no encontrado.', 404)
    anterior = i.estado
    if anterior == 'atendida':
        return fail('Esta incidencia ya está atendida. Consulta el historial.', 409)
    if anterior == target:
        return fail('La incidencia ya tiene ese estado.', 409)
    if target == 'en_proceso' and anterior != 'pendiente':
        return fail('Solo los avisos pendientes pueden iniciar atención.', 409)
    if target == 'atendida' and anterior not in ('pendiente', 'en_proceso'):
        return fail('Estado de incidencia no válido.', 409)
    if not i.responsable_id:
        i.responsable_id = u.id
    i.estado = target
    if target == 'atendida':
        i.nota_atencion = nota
        i.atendido_en = now()
        i.atendido_por = u.id
    db.session.add(IncidenciaSeguimiento(
        incidencia_id=i.id, usuario_id=u.id, estado_anterior=anterior,
        estado_nuevo=target, nota=nota or 'Atención iniciada'))
    db.session.commit()
    return jsonify(incident_json(i))


@app.get('/api/reportes/resumen')
@login_required('admin', 'caja')
def report(u):
    date_str = request.args.get('fecha', hoy_negocio().isoformat())
    try:
        day = date.fromisoformat(date_str)
    except ValueError:
        return fail('Fecha no válida.')
    # MySQL almacena UTC sin zona; el día de negocio debe filtrarse en hora local.
    utc_inicio, utc_fin = rango_utc(day, day)
    paid = Pedido.query.filter(Pedido.pagado_en >= utc_inicio,
                               Pedido.pagado_en < utc_fin,
                               Pedido.estado_pago == 'pagado').all()
    gastos = Gasto.query.filter(Gasto.creado_en >= utc_inicio,
                               Gasto.creado_en < utc_fin).all()
    revenue = sum((D(x.total) for x in paid), D('0'))
    cost = sum((D(x.costo_estimado) for x in paid), D('0'))
    expense = sum((D(x.importe) for x in gastos), D('0'))
    return jsonify({'fecha': date_str, 'pedidos': len(paid), 'ventas': float(revenue),
                    'costo': float(cost), 'gastos': float(expense),
                    'utilidad_estimada': float(revenue - cost - expense),
                    'listos': sum(x.estado == 'Listo' for x in paid),
                    'entregados': sum(x.estado == 'Entregado' for x in paid),
                    'corte': bool(Corte.query.filter_by(fecha=day).first()),
                    'zona_horaria': 'America/Mexico_City'})


@app.post('/api/reportes/gastos')
@login_required('admin', 'caja')
def add_expense(u):
    d = body()
    try:
        amount = D(d.get('importe'))
        if amount <= 0 or not str(d.get('concepto', '')).strip():
            return fail('Concepto e importe mayor que cero requeridos.')
        db.session.add(Gasto(concepto=str(d['concepto']).strip(), importe=amount))
        db.session.commit()
        return jsonify({'mensaje': 'Gasto registrado.'}), 201
    except (TypeError, ArithmeticError):
        return fail('Gasto incorrecto.')


@app.post('/api/reportes/corte')
@login_required('admin', 'caja')
def close_day(u):
    payload = body()
    try:
        day = date.fromisoformat(payload.get('fecha', hoy_negocio().isoformat()))
    except ValueError:
        return fail('Fecha incorrecta.')
    if Corte.query.filter_by(fecha=day).first():
        return fail('Este día ya tiene un corte registrado.', 409)
    with app.test_request_context('/api/reportes/resumen?fecha=' + day.isoformat(),
                                  headers={'Authorization': request.headers.get('Authorization')}):
        r = report.__wrapped__(u)
        # report is decorated; __wrapped__ returns the original function
        d = r.get_json()
    c = Corte(fecha=day, pedidos=d['pedidos'], ventas=D(d['ventas']),
              costo=D(d['costo']), gastos=D(d['gastos']), cerrado_por=u.id)
    db.session.add(c)
    db.session.commit()
    return jsonify({'mensaje': 'Corte registrado.', 'corte_id': c.id})


@app.route('/api/usuarios', methods=['GET', 'POST'])
@login_required('admin')
def users(u):
    if request.method == 'GET':
        return jsonify([user_json(x) for x in Usuario.query.order_by(Usuario.id.desc()).all()])
    d = body()
    role = d.get('rol', 'cliente')
    if role not in ('cliente', 'admin', 'cocina', 'almacen', 'compras', 'caja'):
        return fail('Rol incorrecto.')
    name, email, password = str(d.get('nombre', '')).strip(), str(d.get('correo', '')).lower().strip(), d.get('password', '')
    telefono = re.sub(r'[^0-9]', '', str(d.get('telefono', '')))
    if telefono and not re.fullmatch(r'[0-9]{10}', telefono):
        return fail('El teléfono debe tener diez dígitos o quedar vacío.')
    if not name or '@' not in email or not valid_pass(password):
        return fail('Nombre, correo y contraseña segura son obligatorios.')
    if Usuario.query.filter_by(correo=email).first():
        return fail('Correo ya registrado.', 409)
    new = Usuario(nombre=name, correo=email, telefono=telefono, password_hash=generate_password_hash(password), rol=role)
    db.session.add(new)
    db.session.commit()
    return jsonify(user_json(new)), 201


@app.patch('/api/usuarios/<int:uid>')
@login_required('admin')
def update_user(u, uid):
    target = Usuario.query.filter_by(id=uid).with_for_update().first()
    if not target:
        return fail('Usuario inexistente.', 404)
    d = body()
    roles = ('cliente', 'admin', 'cocina', 'almacen', 'compras', 'caja')
    rol = d.get('rol', target.rol)
    activo = d.get('activo', bool(target.activo))
    if rol not in roles or not isinstance(activo, bool):
        return fail('El rol o estado de la cuenta no es válido.')
    if uid == u.id and (rol != 'admin' or not activo):
        return fail('No puedes quitarte tus propios permisos o desactivar tu cuenta.')
    if target.rol == 'admin' and target.activo and (rol != 'admin' or not activo):
        if Usuario.query.filter_by(rol='admin', activo=True).count() <= 1:
            return fail('CAFORIA debe conservar al menos un administrador activo.', 409)
    nombre = str(d.get('nombre', target.nombre)).strip()
    correo = str(d.get('correo', target.correo)).strip().lower()
    telefono = re.sub(r'[^0-9]', '', str(d.get('telefono', target.telefono or '')))
    if not 2 <= len(nombre) <= 120:
        return fail('El nombre debe tener de 2 a 120 caracteres.')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', correo) or len(correo) > 190:
        return fail('Escribe un correo electrónico válido.')
    if telefono and not re.fullmatch(r'[0-9]{10}', telefono):
        return fail('El teléfono debe tener 10 dígitos o quedar vacío.')
    repetido = Usuario.query.filter(Usuario.correo == correo, Usuario.id != uid).first()
    if repetido:
        return fail('Este correo pertenece a otra cuenta.', 409)
    nueva_contrasena = d.get('password', '')
    if nueva_contrasena and not valid_pass(nueva_contrasena):
        return fail('La contraseña debe tener al menos 10 caracteres, letras y números.')
    target.nombre = nombre
    target.correo = correo
    target.telefono = telefono
    target.rol = rol
    target.activo = activo
    if nueva_contrasena:
        target.password_hash = generate_password_hash(nueva_contrasena)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return fail('No se pudieron guardar los cambios; revisa si el correo está duplicado.', 409)
    return jsonify(user_json(target))


@app.delete('/api/usuarios/<int:uid>')
@login_required('admin')
def delete_user(u, uid):
    """Eliminar definitivamente solo cuentas sin historial relacionado.

    Las cuentas con pedidos, movimientos o responsabilidad operativa se
    desactivan en vez de borrar relaciones o alterar cifras históricas.
    """
    if uid == u.id:
        return fail('No puedes eliminar la cuenta con la que estás conectado.', 409)
    target = Usuario.query.filter_by(id=uid).with_for_update().first()
    if not target:
        return fail('Usuario inexistente.', 404)
    if target.rol == 'admin' and target.activo:
        if Usuario.query.filter_by(rol='admin', activo=True).count() <= 1:
            return fail('No puedes eliminar el último administrador activo.', 409)
    tablas_relacionadas = []
    # Comprobar TODAS las referencias reales declaradas en los modelos.
    for tabla in db.metadata.tables.values():
        if tabla.name == Usuario.__tablename__:
            continue
        for columna in tabla.columns:
            if any(fk.column.table.name == Usuario.__tablename__ for fk in columna.foreign_keys):
                if db.session.query(columna).filter(columna == uid).limit(1).first():
                    tablas_relacionadas.append(tabla.name)
    if tablas_relacionadas:
        return fail('Este usuario tiene operaciones históricas en ' +
                    ', '.join(sorted(set(tablas_relacionadas))) +
                    '. No puede eliminarse sin romper los registros: desactívalo.', 409)
    db.session.delete(target)
    db.session.commit()
    return jsonify({'mensaje': 'Usuario eliminado definitivamente porque no tenía registros relacionados.', 'id': uid})


@app.get('/api/movimientos')
@login_required('admin', 'almacen')
def movements(u):
    return jsonify([{'id': m.id, 'insumo': m.insumo.nombre, 'tipo': m.tipo,
                     'cantidad': float(m.cantidad), 'referencia': m.referencia,
                     'creado_en': ts(m.creado_en)} for m in Movimiento.query.order_by(Movimiento.id.desc()).limit(150).all()])


# ========== CAFORIA V13: Producción por lotes, sellos, promociones ==========

def produccion_json(p):
    st = db.session.get(StockTerminado, p.id)
    return {'producto_id': p.id, 'producto': p.nombre,
            'rendimiento_lote': int(p.rendimiento_lote),
            'porciones': st.porciones if st else 0,
            'costo_por_porcion': float(rec_cost(p)),
            'costo_por_lote': float(rec_cost(p) * int(p.rendimiento_lote))}


@app.get('/api/produccion')
@login_required('admin', 'almacen', 'cocina')
def get_produccion(u):
    productos = Producto.query.filter_by(tipo='lote', activo=True).order_by(Producto.id).all()
    hechos = Produccion.query.order_by(Produccion.id.desc()).limit(100).all()
    return jsonify({'productos': [produccion_json(x) for x in productos],
                    'historial': [{'id': x.id, 'producto': x.producto.nombre,
                                  'lotes': x.lotes, 'porciones': x.porciones,
                                  'costo': float(x.costo), 'creado_en': ts(x.creado_en)}
                                 for x in hechos]})


@app.post('/api/produccion')
@login_required('admin', 'almacen', 'cocina')
def producir_lote(u):
    d = body()
    try:
        pid = int(d.get('producto_id'))
        lotes = int(d.get('lotes', 1))
        if not 1 <= lotes <= 25:
            return fail('Indica de 1 a 25 lotes.')
        p = Producto.query.filter_by(id=pid, activo=True, tipo='lote').first()
        if not p or not p.receta:
            return fail('Elige un producto activo elaborado por lotes.')
        requerido = defaultdict(lambda: D('0'))
        for rl in p.receta:
            requerido[rl.insumo_id] += D(rl.cantidad) * D(p.rendimiento_lote) * lotes
        locked = {}
        for iid in sorted(requerido):
            ins = Insumo.query.filter_by(id=iid).with_for_update().first()
            if not ins or not ins.activo or ins.existencia < requerido[iid]:
                db.session.rollback()
                return fail(f'No hay insumos suficientes para producir {p.nombre}.', 409)
            locked[iid] = ins
        st = StockTerminado.query.filter_by(producto_id=pid).with_for_update().first()
        if not st:
            st = StockTerminado(producto_id=pid, porciones=0)
            db.session.add(st)
            db.session.flush()
        porciones = int(p.rendimiento_lote) * lotes
        costo = (rec_cost(p) * porciones).quantize(D('0.01'), rounding=ROUND_HALF_UP)
        hecho = Produccion(producto_id=pid, lotes=lotes, porciones=porciones,
                           costo=costo, usuario_id=u.id)
        db.session.add(hecho)
        db.session.flush()
        for iid, qty in requerido.items():
            locked[iid].existencia -= qty
            db.session.add(Movimiento(insumo_id=iid, tipo='consumo', cantidad=qty,
                                      referencia=f'LOTE-{hecho.id}', usuario_id=u.id))
        st.porciones += porciones
        db.session.commit()
        return jsonify({'mensaje': 'Producción registrada.', 'id': hecho.id,
                        'producto': p.nombre, 'porciones_nuevas': porciones,
                        'existencia_terminada': st.porciones}), 201
    except (ValueError, TypeError, ArithmeticError):
        db.session.rollback()
        return fail('Datos de producción incorrectos.')
    except IntegrityError:
        db.session.rollback()
        return fail('Conflicto al registrar la producción; actualiza la pantalla.', 409)


def promo_json(x):
    return {'id': x.id, 'nombre': x.nombre, 'codigo': x.codigo,
            'porcentaje': x.porcentaje, 'activo': x.activo, 'usos': x.usos}


def campana_json(x):
    return {'id': x.id, 'nombre': x.nombre, 'canal': x.canal,
            'presupuesto': float(x.presupuesto), 'gastado': float(x.gastado),
            'activo': x.activo}


@app.get('/api/promociones/validar/<codigo>')
@login_required('cliente', 'admin')
def validar_promocion(u, codigo):
    code = str(codigo).strip().upper()
    promo = Promocion.query.filter_by(codigo=code, activo=True).first()
    return jsonify(promo_json(promo)) if promo else fail('Cupón no disponible.', 404)


@app.route('/api/promociones', methods=['GET', 'POST'])
@login_required('admin')
def promociones(u):
    if request.method == 'GET':
        return jsonify([promo_json(x) for x in Promocion.query.order_by(Promocion.id.desc()).all()])
    d = body()
    code = str(d.get('codigo', '')).strip().upper()
    name = str(d.get('nombre', '')).strip()
    try:
        pct = int(d.get('porcentaje'))
    except (ValueError, TypeError):
        return fail('El descuento debe ser entero.')
    if not re.fullmatch(r'[A-Z0-9]{3,16}', code) or not 1 <= len(name) <= 60 or not 1 <= pct <= 40:
        return fail('Nombre, código de 3-16 letras/números y descuento entero de 1-40 % son obligatorios.')
    if Promocion.query.filter_by(codigo=code).first():
        return fail('Ese código ya existe.', 409)
    promo = Promocion(nombre=name, codigo=code, porcentaje=pct, activo=True)
    db.session.add(promo)
    db.session.commit()
    return jsonify(promo_json(promo)), 201


@app.patch('/api/promociones/<int:pid>')
@login_required('admin')
def editar_promocion(u, pid):
    promo = db.session.get(Promocion, pid)
    if not promo:
        return fail('Cupón inexistente.', 404)
    d = body()
    code = str(d.get('codigo', promo.codigo)).strip().upper()
    name = str(d.get('nombre', promo.nombre)).strip()
    try:
        pct = int(d.get('porcentaje', promo.porcentaje))
    except (ValueError, TypeError):
        return fail('Porcentaje incorrecto.')
    if not re.fullmatch(r'[A-Z0-9]{3,16}', code) or not 1 <= len(name) <= 60 or not 1 <= pct <= 40:
        return fail('Datos del cupón inválidos.')
    other = Promocion.query.filter_by(codigo=code).first()
    if other and other.id != pid:
        return fail('Código duplicado.', 409)
    promo.codigo, promo.nombre, promo.porcentaje = code, name, pct
    if 'activo' in d:
        promo.activo = d['activo'] is True
    db.session.commit()
    return jsonify(promo_json(promo))


@app.route('/api/campanas', methods=['GET', 'POST'])
@login_required('admin')
def campanas(u):
    if request.method == 'GET':
        return jsonify([campana_json(x) for x in Campana.query.order_by(Campana.id.desc()).all()])
    d = body()
    name = str(d.get('nombre', '')).strip()
    canal = str(d.get('canal', 'Instagram')).strip()
    try:
        presupuesto, gastado = D(d.get('presupuesto', 0)), D(d.get('gastado', 0))
    except (TypeError, ArithmeticError):
        return fail('Importes inválidos.')
    if not 1 <= len(name) <= 75 or canal not in ('Instagram','TikTok','Facebook','Volantes QR','Degustaciones','Otros') or presupuesto < 0 or gastado < 0:
        return fail('Datos de campaña incorrectos.')
    item = Campana(nombre=name, canal=canal, presupuesto=presupuesto, gastado=gastado)
    db.session.add(item)
    db.session.commit()
    return jsonify(campana_json(item)), 201


@app.patch('/api/campanas/<int:cid>')
@login_required('admin')
def editar_campana(u, cid):
    item = db.session.get(Campana, cid)
    if not item:
        return fail('Campaña inexistente.', 404)
    d = body()
    name = str(d.get('nombre', item.nombre)).strip()
    canal = str(d.get('canal', item.canal)).strip()
    try:
        presupuesto, gastado = D(d.get('presupuesto', item.presupuesto)), D(d.get('gastado', item.gastado))
    except (TypeError, ArithmeticError):
        return fail('Importes inválidos.')
    if not 1 <= len(name) <= 75 or canal not in ('Instagram','TikTok','Facebook','Volantes QR','Degustaciones','Otros') or presupuesto < 0 or gastado < 0:
        return fail('Datos de campaña incorrectos.')
    item.nombre, item.canal, item.presupuesto, item.gastado = name, canal, presupuesto, gastado
    if 'activo' in d:
        item.activo = d['activo'] is True
    db.session.commit()
    return jsonify(campana_json(item))


def cliente_sellos_json(usuario):
    """Saldo y contadores separados; todo se calcula del historial real de MySQL.

    No confundir pedidos realizados con sellos: los pedidos cancelados o en
    preparación no generan sellos. Los canjes revertidos tampoco cuentan.
    """
    movimientos = MovimientoSello.query.filter_by(usuario_id=usuario.id).order_by(MovimientoSello.id.desc()).all()
    ajustes = AjusteSello.query.filter_by(usuario_id=usuario.id).order_by(AjusteSello.id.desc()).all()
    anulados = {a.revierte_id for a in ajustes if a.revierte_id is not None}
    canjes = {m.pedido_id for m in movimientos if m.tipo == 'canje'}
    reversados = {m.pedido_id for m in movimientos if m.tipo == 'reversion'}
    pedidos_canje = (Pedido.query.filter(Pedido.id.in_(canjes)).all() if canjes else [])
    canjes_validos = sum(p.estado != 'Cancelado' and p.id not in reversados
                        for p in pedidos_canje)
    # Los ajustes manuales están incluidos en «sellos»; su auditoría se devuelve aparte.
    ganados = sum(int(m.cantidad) for m in movimientos if m.tipo == 'ganado' and m.cantidad > 0)
    entregados = Pedido.query.filter_by(usuario_id=usuario.id, estado='Entregado', estado_pago='pagado').count()
    disponibles = saldo_sellos(usuario.id)
    return {'id': usuario.id, 'nombre': usuario.nombre, 'correo': usuario.correo,
            'sellos': disponibles,
            'sellos_disponibles': disponibles,
            'sellos_ganados': ganados,
            'sellos_canjeados': canjes_validos * 9,
            'canjes_realizados': canjes_validos,
            'pedidos_entregados': entregados,
            'ajustes': [{'id':a.id,'cantidad':a.cantidad,'motivo':a.motivo,
                         'revierte_id':a.revierte_id,'revertido':a.id in anulados,
                         'creado_en':ts(a.creado_en)} for a in ajustes],
            'pedidos': Pedido.query.filter_by(usuario_id=usuario.id).count(),
            'movimientos': [{'id': x.id, 'cantidad': x.cantidad, 'tipo': x.tipo,
                             'pedido_id': x.pedido_id, 'creado_en': ts(x.creado_en)}
                            for x in movimientos]}


@app.get('/api/clientes')
@login_required('admin', 'caja')
def clientes_sellos(u):
    return jsonify([cliente_sellos_json(x) for x in Usuario.query.filter_by(rol='cliente', activo=True)
                   .order_by(Usuario.id.desc()).limit(300).all()])


@app.post('/api/clientes/<int:uid>/sellos/ajustes')
@login_required('admin')
def registrar_ajuste_sellos(u,uid):
    d=body()
    try: cantidad=int(d.get('cantidad',0))
    except (TypeError,ValueError):return fail('Cantidad incorrecta.')
    motivo=str(d.get('motivo','')).strip()
    if not -50 <= cantidad <= 50 or cantidad == 0 or not 5 <= len(motivo) <= 240:
        return fail('Indica entre -50 y 50 sellos (distinto de cero) y un motivo de 5 a 240 caracteres.')
    cliente=Usuario.query.filter_by(id=uid,rol='cliente').with_for_update().first()
    if not cliente:return fail('Cliente no encontrado.',404)
    if saldo_sellos(uid)+cantidad < 0:
        return fail('El ajuste dejaría el saldo negativo.',409)
    item=AjusteSello(usuario_id=uid,cantidad=cantidad,motivo=motivo,creado_por=u.id)
    db.session.add(item);db.session.commit()
    return jsonify(cliente_sellos_json(cliente)),201


@app.post('/api/clientes/<int:uid>/sellos/ajustes/<int:aid>/revertir')
@login_required('admin')
def revertir_ajuste(u,uid,aid):
    cliente=Usuario.query.filter_by(id=uid,rol='cliente').with_for_update().first()
    if not cliente:return fail('Cliente no encontrado.',404)
    original=AjusteSello.query.filter_by(id=aid,usuario_id=uid,revierte_id=None).with_for_update().first()
    if not original:return fail('Ajuste original no encontrado.',404)
    if AjusteSello.query.filter_by(revierte_id=aid).first():
        return fail('Este ajuste ya fue revertido.',409)
    if saldo_sellos(uid)-original.cantidad < 0:
        return fail('La reversión dejaría el saldo negativo; revisa canjes posteriores.',409)
    db.session.add(AjusteSello(usuario_id=uid,cantidad=-original.cantidad,
                               motivo='Reversión: '+original.motivo[:210],
                               creado_por=u.id,revierte_id=aid))
    db.session.commit()
    return jsonify(cliente_sellos_json(cliente))


@app.patch('/api/clientes/<int:uid>/sellos/ajustes/<int:aid>')
@login_required('admin')
def editar_ajuste(u,uid,aid):
    d=body()
    try:cantidad=int(d.get('cantidad',0))
    except (TypeError,ValueError):return fail('Cantidad incorrecta.')
    motivo=str(d.get('motivo','')).strip()
    if cantidad == 0 or abs(cantidad)>50 or not 5 <= len(motivo) <= 240:
        return fail('Cantidad entre -50 y 50, distinta de cero; motivo de 5 a 240 caracteres.')
    cliente=Usuario.query.filter_by(id=uid,rol='cliente').with_for_update().first()
    original=AjusteSello.query.filter_by(id=aid,usuario_id=uid,revierte_id=None).with_for_update().first()
    if not cliente or not original:return fail('Cliente o ajuste no encontrado.',404)
    if AjusteSello.query.filter_by(revierte_id=aid).first():return fail('Ajuste ya revertido.',409)
    if saldo_sellos(uid)-original.cantidad+cantidad < 0:
        return fail('La edición dejaría el saldo negativo.',409)
    db.session.add(AjusteSello(usuario_id=uid,cantidad=-original.cantidad,
                               motivo='Edición, reversión: '+original.motivo[:200],
                               creado_por=u.id,revierte_id=aid))
    db.session.add(AjusteSello(usuario_id=uid,cantidad=cantidad,motivo=motivo,creado_por=u.id))
    db.session.commit()
    return jsonify(cliente_sellos_json(cliente))


@app.get('/api/sellos/mios')
@login_required('cliente')
def mis_sellos(u):
    return jsonify(cliente_sellos_json(u))


@app.route('/api/cuenta', methods=['GET', 'PATCH'])
@login_required()
def mi_cuenta(u):
    """Consulta y actualiza solo los datos propios; nunca permite asignarse roles."""
    if request.method == 'GET':
        return jsonify(user_json(u))
    datos = body()
    nombre = str(datos.get('nombre', u.nombre)).strip()
    telefono = re.sub(r'[^0-9]', '', str(datos.get('telefono', u.telefono or '')))
    if not 2 <= len(nombre) <= 120:
        return fail('El nombre debe tener entre 2 y 120 caracteres.')
    if telefono and not re.fullmatch(r'[0-9]{10}', telefono):
        return fail('Introduce un teléfono de 10 dígitos o déjalo vacío.')
    u.nombre = nombre
    u.telefono = telefono
    db.session.commit()
    return jsonify(user_json(u))


@app.post('/api/cuenta/password')
@login_required()
def cambiar_password_cuenta(u):
    """La propia cuenta cambia su contraseña validando la anterior."""
    d = body()
    actual = d.get('password_actual', '')
    nueva = d.get('password_nueva', '')
    if not isinstance(actual, str) or not isinstance(nueva, str):
        return fail('Escribe contraseñas válidas.')
    if not check_password_hash(u.password_hash, actual):
        return fail('La contraseña actual es incorrecta.', 403)
    if not valid_pass(nueva):
        return fail('La contraseña debe tener al menos 10 caracteres, letras y números.')
    if actual == nueva:
        return fail('La nueva contraseña debe ser distinta de la actual.')
    u.password_hash = generate_password_hash(nueva)
    db.session.commit()
    return jsonify({'mensaje': 'Contraseña actualizada correctamente.'})


# Panel académico de métricas; se registra en la MISMA app y usa la MISMA sesión SQLAlchemy.
from dashboard_ext import registrar_dashboard
registrar_dashboard(app, login_required, db)

# ========== Fin de ampliaciones CAFORIA V13 ==========

def initialize():
    """Crea tablas + datos de ejemplo V13. Idempotente."""
    from seed import create_seed
    with app.app_context():
        db.create_all()
        create_seed()
        admin_email = os.getenv('ADMIN_EMAIL', '').strip().lower()
        admin_password = os.getenv('ADMIN_PASSWORD', '')
        if admin_email and valid_pass(admin_password) and not Usuario.query.filter_by(correo=admin_email).first():
            db.session.add(Usuario(nombre=os.getenv('ADMIN_NAME', 'Administrador CAFORIA'), correo=admin_email,
                                   password_hash=generate_password_hash(admin_password), rol='admin'))
            db.session.commit()
            print('Administrador creado:', admin_email)
        print('BD CAFORIA inicializada. No se generan contraseñas públicas.')


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'init':
        initialize()
    else:
        if not SECRET or SECRET.startswith('CAMBIAR_'):
            raise RuntimeError('Configura JWT_SECRET en flask/.env antes de iniciar.')
        app.run(host='127.0.0.1', port=5000, debug=False)
