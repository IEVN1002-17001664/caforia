"""CAFORIA | Dashboard final verificable.
Se registra sobre el mismo objeto Flask del proyecto; sin segunda BD ni segunda app.
Importante: jamás se atribuyen ventas a campañas sin evidencias de atribución.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import re
from flask import request, jsonify
from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from models import (Pedido, PedidoLinea, Usuario, Campana, Gasto, EventoWeb,
                    Resena, Competencia, Objetivo, Dafo, MercadoReferencia, Insumo, MovimientoSello, now)
from caforia_fechas import hoy_negocio, rango_utc, limite_utc, fecha_negocio


def registrar_dashboard(app, login_required, db):
    def numero(x):
        return float(x or 0)

    def err(mensaje, status=400):
        return jsonify({'error': mensaje}), status

    def datos():
        return request.get_json(silent=True) or {}

    def periodo():
        try:
            hoy = hoy_negocio()
            inicio = date.fromisoformat(request.args.get('desde', hoy.replace(day=1).isoformat()))
            fin = date.fromisoformat(request.args.get('hasta', hoy.isoformat()))
            if inicio > fin or (fin - inicio).days > 366:
                raise ValueError()
        except ValueError:
            raise ValueError('Selecciona fechas válidas (hasta 366 días).')
        return inicio, fin, *rango_utc(inicio, fin)

    def feedback_json(r):
        return {'id': r.id, 'pedido_id': r.pedido_id, 'estrellas': r.estrellas,
                'comentario': r.comentario, 'creado_en': r.creado_en.isoformat()}

    @app.post('/api/bi/evento')
    def registrar_evento():
        # Contador de navegación anónimo: no acepta datos personales ni parámetros arbitrarios.
        d = datos()
        tipo = str(d.get('tipo', ''))
        visitante = str(d.get('visitante', ''))
        canal = str(d.get('canal', 'directo')).lower()
        if tipo not in ('visita', 'menu', 'checkout') or not re.fullmatch(r'[a-f0-9-]{32,36}', visitante):
            return err('Evento inválido.')
        if canal not in ('directo', 'instagram', 'facebook', 'google', 'otro'):
            canal = 'otro'
        # Un evento por tipo/sesión/día evita duplicados accidentales de una recarga.
        desde = limite_utc(hoy_negocio())
        if EventoWeb.query.filter_by(visitante=visitante, tipo=tipo).filter(EventoWeb.creado_en >= desde).first():
            return jsonify({'registrado': False, 'motivo': 'Ya registrado hoy.'})
        db.session.add(EventoWeb(visitante=visitante, tipo=tipo, canal=canal))
        db.session.commit()
        return jsonify({'registrado': True}), 201

    @app.get('/api/bi/resumen')
    @login_required('admin', 'caja')
    def dashboard_avanzado(usuario):
        try:
            desde, hasta, inicio, fin = periodo()
        except ValueError as e:
            return err(str(e))
        pagados = Pedido.query.filter(Pedido.estado_pago == 'pagado', Pedido.pagado_en >= inicio, Pedido.pagado_en < fin).all()
        pedidos = len(pagados)
        # Bebidas gratis canjeadas: pedidos REALES pagados del periodo, nunca
        # pendientes ni cancelados. El canje se asocia al pedido, no a 9
        # movimientos individuales. Se cuenta UNA sola bebida por pedido.
        # Compatibilidad histórica: algunas versiones registraron el descuento
        # en pedidos antes de generar el movimiento en movimientos_sellos.
        # Consideramos evidencia de canje el indicador del pedido con descuento
        # aplicado o un movimiento tipo 'canje' existente. No restauramos sellos,
        # ni escribimos en la base de datos desde el dashboard.
        ids_pagados = [p.id for p in pagados if p.estado != 'Cancelado']
        movimientos_canje = (db.session.query(MovimientoSello.pedido_id,
                                MovimientoSello.tipo)
            .filter(MovimientoSello.pedido_id.in_(ids_pagados),
                    MovimientoSello.tipo.in_(('canje', 'reversion')))
            .all() if ids_pagados else [])
        ids_mov_canjes = {pid for pid, tipo in movimientos_canje if tipo == 'canje'}
        ids_revertidos = {pid for pid, tipo in movimientos_canje if tipo == 'reversion'}
        bebidas_gratis_canjeadas = sum(
            1 for p in pagados
            if p.estado != 'Cancelado'
            and p.id not in ids_revertidos
            and (p.id in ids_mov_canjes
                 or (bool(p.canje_sellos) and Decimal(str(p.descuento_sellos or 0)) > 0))
        )
        # Tasa de cancelacion por cohorte: incluye TODOS los pedidos creados
        # dentro de las fechas seleccionadas, independientemente de cuándo
        # hayan sido cancelados. rango_utc() incluye el último día completo
        # según America/Mexico_City, con limite superior exclusivo.
        pedidos_periodo = Pedido.query.filter(
            Pedido.creado_en >= inicio,
            Pedido.creado_en < fin,
        )
        pedidos_registrados = pedidos_periodo.count()
        pedidos_cancelados = pedidos_periodo.filter(or_(
            Pedido.estado == 'Cancelado',
            Pedido.estado_pago == 'cancelado',
        )).count()
        tasa_cancelacion = (
            round(100.0 * pedidos_cancelados / pedidos_registrados, 1)
            if pedidos_registrados else 0.0
        )
        venta = sum((Decimal(str(p.total)) for p in pagados), Decimal('0'))
        costo = sum((Decimal(str(p.costo_estimado)) for p in pagados), Decimal('0'))
        gastos = Gasto.query.filter(Gasto.creado_en >= inicio, Gasto.creado_en < fin).all()
        gastos_total = sum((Decimal(str(x.importe)) for x in gastos), Decimal('0'))
        clientes_actuales = {p.usuario_id for p in pagados}
        clientes_unicos = len(clientes_actuales)
        # Retención por recompra entre periodos de igual duración: no es una encuesta.
        duracion = fin - inicio
        anteriores = (db.session.query(Pedido.usuario_id).filter(
            Pedido.estado_pago == 'pagado',
            Pedido.pagado_en >= inicio - duracion, Pedido.pagado_en < inicio).distinct().all())
        clientes_anteriores = {fila[0] for fila in anteriores}
        clientes_regresan = len(clientes_anteriores.intersection(clientes_actuales))
        retencion = (round(100 * clientes_regresan / len(clientes_anteriores), 1)
                     if clientes_anteriores else None)
        historicos = db.session.query(Pedido.usuario_id, func.count(Pedido.id)).filter(
            Pedido.estado_pago == 'pagado', Pedido.pagado_en < fin).group_by(Pedido.usuario_id).all()
        recurrentes = sum(1 for _, n in historicos if n >= 2)
        usuarios_nuevos = Usuario.query.filter(Usuario.rol == 'cliente', Usuario.creado_en >= inicio,
                                              Usuario.creado_en < fin).count()
        visitas = EventoWeb.query.filter(EventoWeb.creado_en >= inicio, EventoWeb.creado_en < fin).all()
        unicos_visita = len({x.visitante for x in visitas if x.tipo == 'visita'})
        inicios = len({x.visitante for x in visitas if x.tipo == 'checkout'})
        # Solo conversión aproximada, nunca se afirma que pedidos y sesiones fueron emparejados.
        # No hay vínculo entre un visitante de checkout y el ID del pedido.
        # Dividir pedidos totales entre un único evento daría 1000 % falso.
        conversion = None
        resenas = Resena.query.filter(Resena.creado_en >= inicio, Resena.creado_en < fin).all()
        calificacion = round(sum(r.estrellas for r in resenas) / len(resenas), 2) if resenas else None
        por_dia = defaultdict(lambda: {'ventas': 0., 'pedidos': 0})
        ranking = Counter()
        for p in pagados:
            fecha = fecha_negocio(p.pagado_en).isoformat() if p.pagado_en else ''
            por_dia[fecha]['ventas'] += numero(p.total)
            por_dia[fecha]['pedidos'] += 1
            for linea in p.lineas:
                ranking[linea.nombre_producto] += linea.cantidad
        campanas = Campana.query.order_by(Campana.id.desc()).all()
        campanas_json = [{'id': c.id, 'nombre': c.nombre, 'canal': c.canal,
                         'presupuesto': numero(c.presupuesto), 'gastado': numero(c.gastado),
                         'activo': c.activo, 'roi': None} for c in campanas]
        objetivos = Objetivo.query.order_by(Objetivo.id.desc()).all()
        objetivos_json = [{'id': x.id, 'nombre': x.nombre, 'indicador': x.indicador,
                           'meta': numero(x.meta), 'progreso_manual': numero(x.progreso_manual),
                           'fecha_limite': x.fecha_limite.isoformat(), 'logrado': x.logrado} for x in objetivos]
        comp = Competencia.query.order_by(Competencia.id.desc()).limit(30).all()
        dafo = Dafo.query.order_by(Dafo.id.desc()).limit(60).all()
        mercado = MercadoReferencia.query.filter_by(mes=desde.strftime('%Y-%m')).first() if desde.year == hasta.year and desde.month == hasta.month else None
        participacion = None
        # Las comparaciones solo son válidas si el periodo solicitado coincide con un mes completo.
        primer = desde.day == 1
        siguiente = (desde.replace(day=28) + timedelta(days=4)).replace(day=1)
        mes_completo = primer and hasta == siguiente - timedelta(days=1)
        if mercado and mes_completo and mercado.total_estimado > 0:
            participacion = round(numero(venta / mercado.total_estimado * 100), 3)
        eventos_por_canal = Counter(x.canal for x in visitas if x.tipo == 'visita')
        # DAFO orientativo únicamente con señales observadas. No inferir competidores
        # ni amenazas macroeconómicas sin fuentes externas.
        dafo_auto=[]
        def regla(categoria, texto, evidencia):
            dafo_auto.append({'categoria':categoria,'descripcion':texto,'evidencia':evidencia,'origen':'regla'})
        if pedidos >= 1:
            regla('fortaleza',f'El canal digital registró {pedidos} pedido(s) pagado(s) en el periodo.',
                  'Tabla pedidos, fecha de acreditación')
        else:
            regla('debilidad','No se registraron compras pagadas durante el periodo seleccionado.',
                  'Tabla pedidos; no implica ausencia de clientes potenciales')
        if pedidos >= 1 and Decimal(str(venta)) < Decimal(str(costo+gastos_total)):
            regla('debilidad','Los costos y gastos registrados superan las ventas del periodo.',
                  'Ventas menos costos estimados y gastos registrados')
        if len(clientes_anteriores)>=3 and retencion is not None and retencion < 20:
            regla('debilidad',f'Recompra de clientes del periodo anterior: {retencion} % (<20 %).',
                  'Comparación de dos periodos consecutivos del mismo tamaño')
        alertas = Insumo.query.filter(Insumo.activo.is_(True),Insumo.existencia < Insumo.minimo).count()
        if alertas:
            regla('amenaza',f'{alertas} insumo(s) están por debajo de su mínimo y pueden afectar la operación.',
                  'Tabla insumos, existencias y stock mínimo')
        if usuarios_nuevos and not campanas:
            regla('oportunidad',f'Hay {usuarios_nuevos} cliente(s) nuevo(s); se puede evaluar una campaña con medición de resultados.',
                  'Altas de usuarios; es una sugerencia, no una venta atribuida')
        if resenas and calificacion is not None and calificacion >= 4.5:
            regla('fortaleza',f'Calificación media {calificacion}/5 en {len(resenas)} reseña(s).',
                  'Tabla reseñas; muestra limitada al periodo')
        return jsonify({
            'periodo': {'desde': desde.isoformat(), 'hasta': hasta.isoformat(), 'zona_horaria': 'America/Mexico_City'},
            'kpis': {'ventas': numero(venta), 'pedidos_pagados': pedidos,
                     'bebidas_gratis_canjeadas': bebidas_gratis_canjeadas,
                     'pedidos_registrados': pedidos_registrados,
                     'pedidos_cancelados': pedidos_cancelados,
                     'tasa_cancelacion_pct': tasa_cancelacion,
                     'ticket_promedio': round(numero(venta) / pedidos, 2) if pedidos else 0,
                     'costo_estimado': numero(costo), 'gastos': numero(gastos_total),
                     'utilidad_estimada': numero(venta-costo-gastos_total),
                     'clientes_unicos': clientes_unicos, 'clientes_nuevos': usuarios_nuevos,
                     'clientes_recurrentes_historicos': recurrentes,
                     'clientes_periodo_anterior': len(clientes_anteriores),
                     'clientes_que_regresaron': clientes_regresan,
                     'retencion_entre_periodos_pct': retencion,
                     'visitantes_unicos_registrados': unicos_visita, 'inicios_checkout_registrados': inicios,
                     'conversion_aproximada_pct': conversion, 'resenas': len(resenas),
                     'calificacion_media': calificacion, 'participacion_mercado_pct': participacion},
            'tendencia': [{'fecha': dia, **v} for dia, v in sorted(por_dia.items())],
            'productos_populares': [{'nombre': nombre, 'unidades': qty} for nombre, qty in ranking.most_common(8)],
            # Es una única sucursal, con checkout en línea. NO se recopila ciudad del cliente.
            'distribucion': {'canal': 'Sitio web CAFORIA', 'sucursales': 1,
                             'ventas_en_linea': numero(venta),
                             'geografia_cliente': None,
                             'demografia_cliente': None},
            'marketing': {'campanas': campanas_json, 'visitas_por_canal': dict(eventos_por_canal),
                          'roi': None, 'nota_roi': 'No calculable sin atribución comprobada de ventas a campañas.'},
            'feedback': [feedback_json(r) for r in sorted(resenas, key=lambda x:x.id, reverse=True)[:20]],
            'competencia': [{'id':c.id,'negocio':c.negocio,'producto':c.producto,
                             'precio':numero(c.precio),'fuente':c.fuente,'actualizado_en':c.actualizado_en.isoformat()} for c in comp],
            'dafo': [{'id':d.id,'categoria':d.categoria,'descripcion':d.descripcion} for d in dafo],
            'dafo_auto': dafo_auto,
            'objetivos': objetivos_json,
            'mercado': ({'mes':mercado.mes,'total_estimado':numero(mercado.total_estimado),
                         'fuente':mercado.fuente, 'notas':mercado.notas} if mercado else None),
            'advertencias': ['Las compras y pagos son operaciones internas de una aplicación académica.',
                             'No se puede calcular ROI sin asociar ingresos verificados a campañas.',
                             'La participación de mercado solo se muestra cuando existe fuente y mes completo.',
                             'No se recopilan edad, género ni ubicación del cliente: no se muestran valores demográficos ficticios.',
                             'No se mide aún el tiempo de permanencia ni las descargas efectivas de la PWA.',
                             'La conversión se muestra como N/D hasta enlazar sesiones de checkout con pedidos de forma verificable.']
        })

    @app.post('/api/bi/resenas')
    @login_required('cliente')
    def crear_resena(u):
        d = datos()
        try:
            pedido_id = int(d.get('pedido_id', 0)); stars = int(d.get('estrellas', 0))
        except (ValueError, TypeError):
            return err('Pedido o calificación incorrectos.')
        texto = str(d.get('comentario', '')).strip()
        pedido = db.session.get(Pedido, pedido_id)
        if not pedido or pedido.usuario_id != u.id or pedido.estado != 'Entregado' or pedido.estado_pago != 'pagado':
            return err('Solo puedes opinar sobre un pedido tuyo pagado y entregado.', 403)
        if not 1 <= stars <= 5 or len(texto) > 500:
            return err('Califica de 1 a 5 estrellas y escribe hasta 500 caracteres.')
        if Resena.query.filter_by(pedido_id=pedido.id).first():
            return err('Ya calificaste este pedido.', 409)
        r = Resena(usuario_id=u.id, pedido_id=pedido_id, estrellas=stars, comentario=texto)
        db.session.add(r); db.session.commit()
        return jsonify(feedback_json(r)), 201

    @app.get('/api/bi/resenas/mias')
    @login_required('cliente')
    def mis_resenas(u):
        return jsonify([feedback_json(r) for r in Resena.query.filter_by(usuario_id=u.id).order_by(Resena.id.desc()).all()])

    @app.post('/api/bi/competencia')
    @login_required('admin')
    def agregar_competidor(u):
        d = datos()
        try: price = Decimal(str(d.get('precio', 0)))
        except Exception: return err('Precio incorrecto.')
        negocio = str(d.get('negocio', '')).strip(); producto = str(d.get('producto', '')).strip()
        fuente = str(d.get('fuente', '')).strip()
        if not (2 <= len(negocio) <= 100 and 2 <= len(producto) <= 100 and 5 <= len(fuente) <= 350 and price.is_finite() and price >= 0):
            return err('Escribe negocio, producto, precio y la fuente verificable.')
        x = Competencia(negocio=negocio, producto=producto, precio=price, fuente=fuente)
        db.session.add(x); db.session.commit()
        return jsonify({'id':x.id}), 201

    @app.post('/api/bi/objetivos')
    @login_required('admin')
    def crear_objetivo(u):
        d = datos(); nombre = str(d.get('nombre','')).strip(); indicador = str(d.get('indicador','')).strip()
        try: meta = Decimal(str(d.get('meta',0))); fecha = date.fromisoformat(str(d.get('fecha_limite','')))
        except (ValueError, ArithmeticError): return err('Meta o fecha incorrecta.')
        if not 3 <= len(nombre) <= 150 or indicador not in ('ventas','pedidos','clientes','manual') or not meta.is_finite() or meta <= 0:
            return err('Nombre, indicador o meta inválidos.')
        x=Objetivo(nombre=nombre, indicador=indicador, meta=meta, fecha_limite=fecha)
        db.session.add(x); db.session.commit()
        return jsonify({'id':x.id}), 201

    @app.patch('/api/bi/objetivos/<int:oid>')
    @login_required('admin')
    def cambiar_objetivo(u, oid):
        x=db.session.get(Objetivo,oid)
        if not x:return err('Objetivo no encontrado.',404)
        d=datos()
        if 'logrado' in d: x.logrado = d['logrado'] is True
        if 'progreso_manual' in d:
            try: v=Decimal(str(d['progreso_manual']))
            except Exception: return err('Progreso incorrecto.')
            if not v.is_finite() or v < 0:return err('Progreso incorrecto.')
            x.progreso_manual = v
        db.session.commit();return jsonify({'id':x.id, 'logrado':x.logrado})

    @app.post('/api/bi/dafo')
    @login_required('admin')
    def nuevo_dafo(u):
        d=datos(); categoria=str(d.get('categoria','')).strip(); desc=str(d.get('descripcion','')).strip()
        if categoria not in ('fortaleza','debilidad','oportunidad','amenaza') or not 3 <= len(desc) <= 350:
            return err('Elige una categoría DAFO e introduce su descripción.')
        x=Dafo(categoria=categoria, descripcion=desc)
        db.session.add(x);db.session.commit();return jsonify({'id':x.id}),201

    @app.post('/api/bi/mercado')
    @login_required('admin')
    def guardar_mercado(u):
        d=datos(); mes=str(d.get('mes','')).strip(); fuente=str(d.get('fuente','')).strip(); notas=str(d.get('notas','')).strip()
        try: total=Decimal(str(d.get('total_estimado',0))); date.fromisoformat(mes+'-01')
        except Exception:return err('Mes o valor de referencia incorrectos.')
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',mes) or not total.is_finite() or total<=0 or not 6<=len(fuente)<=350 or len(notas)>350:
            return err('Indica mes, monto positivo y fuente comprobable.')
        x=MercadoReferencia.query.filter_by(mes=mes).first()
        if x is None: x=MercadoReferencia(mes=mes);db.session.add(x)
        x.total_estimado=total;x.fuente=fuente;x.notas=notas;x.actualizado_en=now()
        db.session.commit();return jsonify({'id':x.id,'mes':mes})
