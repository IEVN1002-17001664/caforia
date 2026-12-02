"""Modelos CAFORIA — única sucursal; MySQL InnoDB / SQLAlchemy."""
from datetime import datetime, timezone
from decimal import Decimal
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Usuario(db.Model):
    __tablename__ = 'usuarios'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    correo = db.Column(db.String(190), unique=True, nullable=False, index=True)
    telefono = db.Column(db.String(20), nullable=False, default='')
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(25), nullable=False, default='cliente')
    activo = db.Column(db.Boolean, nullable=False, default=True)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)


class Proveedor(db.Model):
    __tablename__ = 'proveedores'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    telefono = db.Column(db.String(60), default='')
    correo = db.Column(db.String(190), default='')
    notas = db.Column(db.Text, default='')
    activo = db.Column(db.Boolean, default=True, nullable=False)


class Insumo(db.Model):
    __tablename__ = 'insumos'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(130), nullable=False, unique=True)
    unidad = db.Column(db.String(12), nullable=False)
    existencia = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    minimo = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    cantidad_paquete = db.Column(db.Numeric(12, 3), nullable=False, default=1)
    precio_paquete = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedores.id'), nullable=True)
    proveedor = db.relationship('Proveedor')
    activo = db.Column(db.Boolean, default=True, nullable=False)


class Producto(db.Model):
    __tablename__ = 'productos'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    categoria = db.Column(db.String(90), nullable=False)
    descripcion = db.Column(db.Text, default='')
    imagen = db.Column(db.String(400), nullable=False)
    precio = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    ganancia_pct = db.Column(db.Numeric(7, 2), default=60, nullable=False)
    tipo = db.Column(db.String(12), nullable=False, default='directo')  # directo / lote
    rendimiento_lote = db.Column(db.Integer, nullable=False, default=1)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)
    receta = db.relationship('RecetaLinea', cascade='all, delete-orphan', lazy='selectin')


class RecetaLinea(db.Model):
    __tablename__ = 'recetas_lineas'
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    insumo_id = db.Column(db.Integer, db.ForeignKey('insumos.id'), nullable=False)
    cantidad = db.Column(db.Numeric(12, 3), nullable=False)
    insumo = db.relationship('Insumo')
    __table_args__ = (db.UniqueConstraint('producto_id', 'insumo_id', name='uq_receta_insumo'),)


class Pedido(db.Model):
    __tablename__ = 'pedidos'
    id = db.Column(db.Integer, primary_key=True)
    folio = db.Column(db.String(25), unique=True, nullable=False)
    token = db.Column(db.String(100), unique=True, nullable=False)
    # Clave alternativa de 8 caracteres, aleatoria y de uso único tras la entrega.
    codigo_corto = db.Column(db.String(8), unique=True, nullable=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    # Dos campos de Pedido apuntan a usuarios: cliente y empleado que entregó.
    # Especificamos cuál utiliza esta relación para evitar AmbiguousForeignKeysError.
    usuario = db.relationship('Usuario', foreign_keys=[usuario_id])
    estado = db.Column(db.String(25), nullable=False, default='PendientePago')
    estado_pago = db.Column(db.String(20), nullable=False, default='pendiente')
    metodo_pago = db.Column(db.String(35), nullable=False, default='')
    referencia_pago = db.Column(db.String(150), unique=True, nullable=True)
    nombre_recoge = db.Column(db.String(70), nullable=False, default='')
    nota_cocina = db.Column(db.String(180), nullable=False, default='')
    correo_contacto = db.Column(db.String(190), nullable=False, default='')
    telefono_contacto = db.Column(db.String(20), nullable=False, default='')
    condiciones_aceptadas_en = db.Column(db.DateTime, nullable=True)
    total = db.Column(db.Numeric(12, 2), nullable=False)
    costo_estimado = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    subtotal = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    descuento_promo = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    descuento_sellos = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    promocion_id = db.Column(db.Integer, db.ForeignKey('promociones.id'), nullable=True)
    canje_sellos = db.Column(db.Boolean, nullable=False, default=False)
    consumido = db.Column(db.Boolean, nullable=False, default=False)
    minutos = db.Column(db.Integer, default=25, nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)
    pagado_en = db.Column(db.DateTime, nullable=True)
    entregado_en = db.Column(db.DateTime, nullable=True)
    entregado_por = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    lineas = db.relationship('PedidoLinea', cascade='all, delete-orphan', lazy='selectin')


class PedidoLinea(db.Model):
    __tablename__ = 'pedido_lineas'
    id = db.Column(db.Integer, primary_key=True)
    pedido_id = db.Column(db.Integer, db.ForeignKey('pedidos.id'), nullable=False)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=True)
    nombre_producto = db.Column(db.String(150), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)
    precio_unitario = db.Column(db.Numeric(12, 2), nullable=False)
    ingredientes_json = db.Column(db.JSON, nullable=False)


class Movimiento(db.Model):
    __tablename__ = 'movimientos_inventario'
    id = db.Column(db.Integer, primary_key=True)
    insumo_id = db.Column(db.Integer, db.ForeignKey('insumos.id'), nullable=False)
    insumo = db.relationship('Insumo')
    tipo = db.Column(db.String(12), nullable=False)  # entrada / consumo / ajuste
    cantidad = db.Column(db.Numeric(12, 3), nullable=False)  # magnitud POSITIVA
    referencia = db.Column(db.String(110), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)


class Compra(db.Model):
    __tablename__ = 'compras'
    id = db.Column(db.Integer, primary_key=True)
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedores.id'), nullable=False)
    proveedor = db.relationship('Proveedor')
    estado = db.Column(db.String(20), default='solicitada', nullable=False)
    creado_por = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)
    recibido_en = db.Column(db.DateTime, nullable=True)
    items = db.relationship('CompraLinea', cascade='all, delete-orphan', lazy='selectin')


class CompraLinea(db.Model):
    __tablename__ = 'compra_lineas'
    id = db.Column(db.Integer, primary_key=True)
    compra_id = db.Column(db.Integer, db.ForeignKey('compras.id'), nullable=False)
    insumo_id = db.Column(db.Integer, db.ForeignKey('insumos.id'), nullable=False)
    insumo = db.relationship('Insumo')
    cantidad = db.Column(db.Numeric(12, 3), nullable=False)
    precio = db.Column(db.Numeric(12, 2), nullable=False)


class Incidencia(db.Model):
    __tablename__ = 'incidencias'
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    area = db.Column(db.String(40), default='almacen', nullable=False)
    insumo_id = db.Column(db.Integer, db.ForeignKey('insumos.id'), nullable=True)
    insumo = db.relationship('Insumo')
    prioridad = db.Column(db.String(12), default='normal', nullable=False)
    detalle = db.Column(db.String(500), nullable=False)
    estado = db.Column(db.String(18), default='pendiente', nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)
    # PASO 76: registro durable del seguimiento sin borrar reportes de Cocina.
    responsable_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    responsable = db.relationship('Usuario', foreign_keys=[responsable_id])
    nota_atencion = db.Column(db.String(500), nullable=False, default='')
    atendido_en = db.Column(db.DateTime, nullable=True)
    atendido_por = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)


class IncidenciaSeguimiento(db.Model):
    __tablename__ = 'incidencia_seguimiento'
    id = db.Column(db.Integer, primary_key=True)
    incidencia_id = db.Column(db.Integer, db.ForeignKey('incidencias.id'), nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    estado_anterior = db.Column(db.String(18), nullable=False)
    estado_nuevo = db.Column(db.String(18), nullable=False)
    nota = db.Column(db.String(500), nullable=False)
    creado_en = db.Column(db.DateTime, nullable=False, default=now)


class Gasto(db.Model):
    __tablename__ = 'gastos'
    id = db.Column(db.Integer, primary_key=True)
    concepto = db.Column(db.String(200), nullable=False)
    importe = db.Column(db.Numeric(12, 2), nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)


class Corte(db.Model):
    __tablename__ = 'cortes'
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.Date, unique=True, nullable=False)
    ventas = db.Column(db.Numeric(12, 2), nullable=False)
    costo = db.Column(db.Numeric(12, 2), nullable=False)
    gastos = db.Column(db.Numeric(12, 2), nullable=False)
    pedidos = db.Column(db.Integer, nullable=False)
    cerrado_por = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)


# Ampliaciones de CAFORIA V13: producción, fidelidad y campañas.
class StockTerminado(db.Model):
    __tablename__ = 'stock_terminado'
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), primary_key=True)
    producto = db.relationship('Producto')
    porciones = db.Column(db.Integer, nullable=False, default=0)


class Produccion(db.Model):
    __tablename__ = 'producciones'
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    producto = db.relationship('Producto')
    lotes = db.Column(db.Integer, nullable=False)
    porciones = db.Column(db.Integer, nullable=False)
    costo = db.Column(db.Numeric(12, 2), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)


class Promocion(db.Model):
    __tablename__ = 'promociones'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(60), nullable=False)
    codigo = db.Column(db.String(16), unique=True, nullable=False, index=True)
    porcentaje = db.Column(db.Integer, nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)
    usos = db.Column(db.Integer, nullable=False, default=0)


class Campana(db.Model):
    __tablename__ = 'campanas'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(75), nullable=False)
    canal = db.Column(db.String(35), nullable=False, default='Instagram')
    presupuesto = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    gastado = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    activo = db.Column(db.Boolean, nullable=False, default=True)


class MovimientoSello(db.Model):
    __tablename__ = 'movimientos_sellos'
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    pedido_id = db.Column(db.Integer, db.ForeignKey('pedidos.id'), nullable=False)
    tipo = db.Column(db.String(12), nullable=False)  # ganado/canje
    cantidad = db.Column(db.Integer, nullable=False)  # +1 o -9
    creado_en = db.Column(db.DateTime, default=now, nullable=False)
    __table_args__ = (db.UniqueConstraint('pedido_id', 'tipo', name='uq_sello_pedido_tipo'),)

# Panel de evaluación de entrega final: datos verificables, nunca estadísticas inventadas.
class EventoWeb(db.Model):
    __tablename__ = 'eventos_web'
    id = db.Column(db.Integer, primary_key=True)
    visitante = db.Column(db.String(40), nullable=False, index=True)  # UUID anónimo de sesión
    tipo = db.Column(db.String(28), nullable=False)  # visita / menu / checkout
    canal = db.Column(db.String(30), nullable=False, default='directo')
    creado_en = db.Column(db.DateTime, nullable=False, default=now)


class Resena(db.Model):
    __tablename__ = 'resenas'
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    pedido_id = db.Column(db.Integer, db.ForeignKey('pedidos.id'), nullable=False, unique=True)
    estrellas = db.Column(db.Integer, nullable=False)
    comentario = db.Column(db.String(500), nullable=False, default='')
    creado_en = db.Column(db.DateTime, nullable=False, default=now)


class Competencia(db.Model):
    __tablename__ = 'competencia'
    id = db.Column(db.Integer, primary_key=True)
    negocio = db.Column(db.String(100), nullable=False)
    producto = db.Column(db.String(100), nullable=False)
    precio = db.Column(db.Numeric(12, 2), nullable=False)
    fuente = db.Column(db.String(350), nullable=False)
    actualizado_en = db.Column(db.DateTime, nullable=False, default=now)


class Objetivo(db.Model):
    __tablename__ = 'objetivos'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    indicador = db.Column(db.String(40), nullable=False)
    meta = db.Column(db.Numeric(12, 2), nullable=False)
    progreso_manual = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    fecha_limite = db.Column(db.Date, nullable=False)
    logrado = db.Column(db.Boolean, nullable=False, default=False)
    creado_en = db.Column(db.DateTime, nullable=False, default=now)


class Dafo(db.Model):
    __tablename__ = 'analisis_dafo'
    id = db.Column(db.Integer, primary_key=True)
    categoria = db.Column(db.String(20), nullable=False)  # fortaleza/debilidad/oportunidad/amenaza
    descripcion = db.Column(db.String(350), nullable=False)
    creado_en = db.Column(db.DateTime, nullable=False, default=now)


class MercadoReferencia(db.Model):
    __tablename__ = 'mercado_referencias'
    id = db.Column(db.Integer, primary_key=True)
    mes = db.Column(db.String(7), nullable=False, unique=True)  # AAAA-MM
    total_estimado = db.Column(db.Numeric(15, 2), nullable=False)
    fuente = db.Column(db.String(350), nullable=False)
    notas = db.Column(db.String(350), nullable=False, default='')
    actualizado_en = db.Column(db.DateTime, nullable=False, default=now)


class AjusteSello(db.Model):
    """Ajustes de fidelidad inmutables; borrar/editar = movimiento de compensación."""
    __tablename__ = 'ajustes_sellos'
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False, index=True)
    cantidad = db.Column(db.Integer, nullable=False)
    motivo = db.Column(db.String(240), nullable=False)
    creado_por = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    revierte_id = db.Column(db.Integer, db.ForeignKey('ajustes_sellos.id'), nullable=True, unique=True)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)


class CancelacionPedido(db.Model):
    """Bitácora de pedidos cancelados, una sola cancelación por pedido."""
    __tablename__ = 'cancelaciones_pedidos'
    id = db.Column(db.Integer, primary_key=True)
    pedido_id = db.Column(db.Integer, db.ForeignKey('pedidos.id'), nullable=False, unique=True)
    motivo = db.Column(db.String(240), nullable=False)
    solicitado_por = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    importe_anulado = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    creado_en = db.Column(db.DateTime, default=now, nullable=False)
