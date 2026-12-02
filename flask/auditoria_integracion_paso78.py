"""CAFORIA | Auditoría de integración de solo lectura.

Ejecutar desde C:\\IEVN1002\\caforia\\flask:
    .\\.venv\\Scripts\\python.exe auditoria_integracion_paso78.py

Opcional:
    .\\.venv\\Scripts\\python.exe auditoria_integracion_paso78.py --csv

No imprime PII ni tokens ni datos bancarios. No crea ni modifica tablas, pedidos o saldos.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import inspect, text

from app import app
from models import db

DIR = Path(__file__).resolve().parent
FINALIDADES = {
    'usuarios':'Cuentas y roles', 'proveedores':'Proveedores',
    'insumos':'Existencias y costos', 'productos':'Menú, precio y disponibilidad',
    'recetas_lineas':'Ingredientes de cada producto',
    'pedidos':'Pedidos, fechas, pagos internos y estados',
    'pedido_lineas':'Productos vendidos por pedido',
    'movimientos_inventario':'Trazabilidad de entradas, consumos y ajustes',
    'compras':'Solicitudes y recepciones de compra',
    'compra_lineas':'Insumos incluidos en compras',
    'incidencias':'Avisos de Cocina a Almacén',
    'incidencia_seguimiento':'Historial de atención de avisos',
    'gastos':'Egresos para reportes y corte de caja',
    'cortes':'Foto del cierre diario, registrada manualmente',
    'stock_terminado':'Porciones listas de postres',
    'producciones':'Historial de elaboración por lotes',
    'promociones':'Cupones y descuentos', 'campanas':'Presupuestos publicitarios',
    'movimientos_sellos':'Saldo e historial de fidelidad',
    'eventos_web':'Visitas, menú y checkout anónimos',
    'resenas':'Opiniones vinculadas a pedidos entregados',
    'competencia':'Precios de referencia competitiva',
    'objetivos':'Metas e hitos del Dashboard',
    'analisis_dafo':'Observaciones DAFO',
    'mercado_referencias':'Referencias externas del tamaño de mercado',
    'ajustes_sellos':'Bitácora de correcciones manuales de sellos',
    'cancelaciones_pedidos':'Bitácora de cancelaciones',
}


def siguiente_mes(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def decimal(v) -> Decimal:
    return Decimal(str(v if v is not None else '0'))


def numero(v) -> str:
    return f'{decimal(v):,.2f}'


def imprimir(titulo: str) -> None:
    print('\n' + '=' * 8 + ' ' + titulo + ' ' + '=' * 8)


def main() -> int:
    parser = argparse.ArgumentParser(description='Auditoría real de integración CAFORIA, solo lectura')
    parser.add_argument('--csv', action='store_true', help='Generar CSV de conteo de tablas, sin datos personales')
    args = parser.parse_args()
    print('CAFORIA | AUDITORÍA PASO 78 | SOLO LECTURA')
    print('No se ejecutan DELETE, DROP, INSERT, UPDATE ni migraciones.')
    hoy = date.today()
    desde = hoy.replace(day=1)
    hasta = siguiente_mes(desde)
    print(f'Día del servidor: {hoy} | Periodo de Dashboard por defecto: {desde} a {hasta - timedelta(days=1)}')
    advertencias = []
    hallazgos = []

    with app.app_context():
        engine = db.engine
        inspector = inspect(engine)
        tablas = set(inspector.get_table_names())
        columnas = {t: set(x['name'] for x in inspector.get_columns(t)) for t in tablas}
        previstas = set(FINALIDADES)
        imprimir('1. INVENTARIO DE TABLAS')
        dependencias = defaultdict(list)
        for origen in tablas:
            for fk in inspector.get_foreign_keys(origen):
                destino = fk.get('referred_table')
                if destino:
                    dependencias[destino].append(origen)

        filas_csv = []
        with engine.connect() as conexion:
            def escalar(sql: str, params: dict | None = None):
                return conexion.execute(text(sql), params or {}).scalar()

            def filas(sql: str, params: dict | None = None):
                return list(conexion.execute(text(sql), params or {}).mappings())

            def tiene(*nombres: str) -> bool:
                return all(n in tablas for n in nombres)

            for t in sorted(tablas):
                try:
                    # Nombres leídos exclusivamente del inspector SQLAlchemy (nunca del usuario).
                    name = conexion.dialect.identifier_preparer.quote(t)
                    cantidad = int(escalar(f'SELECT COUNT(*) FROM {name}') or 0)
                except Exception as e:
                    cantidad = None
                    advertencias.append(f'No se pudo contar la tabla {t}: {type(e).__name__}')
                nota = FINALIDADES.get(t, 'Tabla no catalogada: confirmar origen')
                refs = ', '.join(sorted(set(dependencias[t]))) or 'ninguna'
                estado = 'SIN FILAS (no significa sobrante)' if cantidad == 0 else 'con datos'
                print(f'{t:<27} {str(cantidad):>7}  {estado}')
                filas_csv.append({'tabla':t, 'filas':cantidad if cantidad is not None else '',
                                  'finalidad':nota, 'referenciada_por':refs,
                                  'recomendacion':'CONSERVAR / REVISAR' if t in previstas else 'IDENTIFICAR ORIGEN'})
            faltantes = sorted(previstas - tablas)
            ajenas = sorted(tablas - previstas)
            print(f'\nTablas presentes: {len(tablas)} | Esperadas según el Paso 76: {len(previstas)}')
            if faltantes:
                advertencias.append('Faltan tablas esperadas: ' + ', '.join(faltantes))
            if ajenas:
                hallazgos.append('Tablas no catalogadas (revisar origen antes de tocar): ' + ', '.join(ajenas))

            imprimir('2. RESEÑAS → DASHBOARD')
            if tiene('resenas', 'pedidos') and {'creado_en','estrellas','pedido_id'} <= columnas['resenas']:
                cuenta = int(escalar('SELECT COUNT(*) FROM resenas') or 0)
                mes = int(escalar('SELECT COUNT(*) FROM resenas WHERE creado_en >= :d AND creado_en < :h',
                                  {'d':desde,'h':hasta}) or 0)
                ult = escalar('SELECT MAX(creado_en) FROM resenas')
                media = escalar('SELECT AVG(estrellas) FROM resenas WHERE creado_en >= :d AND creado_en < :h',
                               {'d':desde,'h':hasta})
                print(f'Reseñas totales: {cuenta} | En el mes actual del servidor: {mes}')
                print(f'Última reseña (fecha guardada, sin contenido): {ult if ult else "ninguna"}')
                print(f'Promedio del mes: {numero(media) if media is not None else "SIN DATOS"}')
                if cuenta > 0 and mes == 0:
                    hallazgos.append('Hay reseñas históricas, pero no están dentro del mes que el Dashboard selecciona por defecto. Amplía el filtro Desde/Hasta.')
                elif mes > 0:
                    hallazgos.append('Existen reseñas en el mes. Si el Dashboard no las muestra, verificar GET /api/bi/resumen, cuenta admin/caja, periodo y recarga.')
                huerfanas = int(escalar('''SELECT COUNT(*) FROM resenas r
                   LEFT JOIN pedidos p ON p.id = r.pedido_id WHERE p.id IS NULL''') or 0)
                print(f'Reseñas sin pedido asociado: {huerfanas}')
                if huerfanas:
                    advertencias.append(f'{huerfanas} reseñas no encuentran su pedido.')
            else:
                advertencias.append('No es posible verificar las reseñas: faltan tabla o columnas.')

            imprimir('3. PEDIDOS PAGADOS → REPORTES → CORTE')
            if tiene('pedidos') and {'estado_pago','pagado_en','total','costo_estimado'} <= columnas['pedidos']:
                tot_p = int(escalar("SELECT COUNT(*) FROM pedidos WHERE estado_pago = 'pagado'") or 0)
                sin_fecha = int(escalar("SELECT COUNT(*) FROM pedidos WHERE estado_pago = 'pagado' AND pagado_en IS NULL") or 0)
                gan = filas('''SELECT COUNT(*) AS n, COALESCE(SUM(total),0) AS ventas,
                              COALESCE(SUM(costo_estimado),0) AS costo
                              FROM pedidos WHERE estado_pago='pagado'
                              AND pagado_en >= :d AND pagado_en < :h''', {'d':desde,'h':hasta})[0]
                print(f'Pedidos pagados de todos los periodos: {tot_p}; sin fecha de pago: {sin_fecha}')
                print(f'Mes actual: {gan["n"]} pedidos · MX${numero(gan["ventas"])} ventas · MX${numero(gan["costo"])} costos estimados')
                if sin_fecha:
                    advertencias.append(f'{sin_fecha} pedidos pagados carecen de pagado_en; no aparecerán en Reportes ni Dashboard.')
                if 'cortes' in tablas and {'fecha','ventas','pedidos','costo','gastos'} <= columnas['cortes']:
                    cortes = filas('SELECT fecha,ventas,costo,gastos,pedidos FROM cortes ORDER BY fecha DESC LIMIT 40')
                    print(f'Cortes existentes revisados: {len(cortes)} (hasta 40 recientes).')
                    if not cortes:
                        hallazgos.append('No hay cortes registrados. El cierre diario es una acción manual, no se crea al pagar.')
                    for c in cortes:
                        dia = c['fecha']
                        if isinstance(dia, str):
                            dia = date.fromisoformat(dia[:10])
                        elif isinstance(dia, datetime):
                            dia = dia.date()
                        prox = dia + timedelta(days=1)
                        suma = filas('''SELECT COUNT(*) AS n, COALESCE(SUM(total),0) AS ventas,
                               COALESCE(SUM(costo_estimado),0) AS costo FROM pedidos
                               WHERE estado_pago='pagado' AND pagado_en>=:d AND pagado_en<:h''',{'d':dia,'h':prox})[0]
                        gasto = decimal(escalar('''SELECT COALESCE(SUM(importe),0) FROM gastos
                               WHERE creado_en>=:d AND creado_en<:h''', {'d':dia,'h':prox})) if 'gastos' in tablas else Decimal('0')
                        diferencias = []
                        for k in ('ventas','costo'):
                            if abs(decimal(c[k]) - decimal(suma[k])) > Decimal('0.01'):
                                diferencias.append(k)
                        if c['pedidos'] != suma['n']:
                            diferencias.append('pedidos')
                        if abs(decimal(c['gastos']) - gasto) > Decimal('0.01'):
                            diferencias.append('gastos')
                        print(f'  Corte {dia}: {"DIFIERE EN " + ", ".join(diferencias) if diferencias else "coincide con los registros pagados actuales"}')
                        if diferencias:
                            advertencias.append(f'Corte {dia} ya no coincide con datos actuales ({", ".join(diferencias)}). No sobrescribir ni eliminar: requiere conciliación.')
            else:
                advertencias.append('No se pudo verificar ventas: faltan campos de pedidos.')

            imprimir('4. RESTO DE INTEGRACIONES')
            if tiene('incidencias'):
                for r in filas('SELECT estado,COUNT(*) AS n FROM incidencias GROUP BY estado ORDER BY estado'):
                    print(f'Avisos de Cocina/Almacén [{r["estado"]}]: {r["n"]}')
            if tiene('movimientos_inventario'):
                for r in filas('SELECT tipo, COUNT(*) AS n FROM movimientos_inventario GROUP BY tipo ORDER BY tipo'):
                    print(f'Movimientos de inventario [{r["tipo"]}]: {r["n"]}')
            if tiene('movimientos_sellos'):
                neg = int(escalar('''SELECT COUNT(*) FROM
                   (SELECT usuario_id, SUM(cantidad) AS saldo FROM movimientos_sellos
                    GROUP BY usuario_id HAVING SUM(cantidad)<0) x''') or 0)
                print(f'Cuentas con saldo negativo de sellos: {neg}')
                if neg:
                    advertencias.append(f'{neg} cuentas tienen saldos negativos de sellos.')
            if tiene('compra_lineas','compras'):
                sin_lineas = int(escalar('''SELECT COUNT(*) FROM compras c
                  LEFT JOIN compra_lineas l ON l.compra_id=c.id WHERE l.id IS NULL''') or 0)
                print(f'Órdenes de compra sin líneas: {sin_lineas}')
                if sin_lineas:
                    advertencias.append(f'{sin_lineas} órdenes de compra sin ingredientes asociados.')
            if tiene('productos','recetas_lineas'):
                sin_receta = int(escalar('''SELECT COUNT(*) FROM productos p
                  LEFT JOIN recetas_lineas r ON r.producto_id=p.id
                  WHERE p.activo=1 AND r.id IS NULL''') or 0)
                print(f'Productos activos sin receta: {sin_receta}')
                if sin_receta:
                    hallazgos.append(f'{sin_receta} productos activos no tienen receta; revisar si son válidos en el catálogo.')

            imprimir('5. API DEL DASHBOARD VS. MYSQL')
            # Solicitudes GET internas, autenticadas con un JWT efímero generado en memoria.
            # No se imprime ni conserva el token. Jamás se prueba un POST/PATCH/DELETE.
            if hasattr(app, 'test_client') and 'usuarios' in tablas and tiene('pedidos', 'resenas'):
                try:
                    import jwt
                    from datetime import timezone
                    from app import SECRET
                    admin_id = escalar("SELECT id FROM usuarios WHERE rol='admin' AND activo=1 ORDER BY id LIMIT 1")
                    if admin_id and SECRET and not SECRET.startswith('CAMBIAR_'):
                        token = jwt.encode({'sub':str(admin_id),
                                            'exp':datetime.now(timezone.utc) + timedelta(minutes=3)},
                                           SECRET, algorithm='HS256')
                        cliente = app.test_client()
                        headers = {'Authorization':'Bearer ' + token}
                        url = f'/api/bi/resumen?desde={desde.isoformat()}&hasta={(hasta-timedelta(days=1)).isoformat()}'
                        r = cliente.get(url, headers=headers)
                        print(f'Dashboard GET /api/bi/resumen: HTTP {r.status_code}')
                        if r.status_code == 200:
                            data = r.get_json(silent=True) or {}
                            kpis = data.get('kpis', {})
                            total_resenas_mes = int(escalar('SELECT COUNT(*) FROM resenas WHERE creado_en >= :d AND creado_en < :h', {'d':desde,'h':hasta}) or 0)
                            ventas_mes = decimal(escalar("SELECT COALESCE(SUM(total),0) FROM pedidos WHERE estado_pago='pagado' AND pagado_en>=:d AND pagado_en<:h",{'d':desde,'h':hasta}))
                            print(f'  Reseñas API/MySQL: {kpis.get("resenas","N/D")}/{total_resenas_mes}')
                            print(f'  Ventas API/MySQL: {numero(kpis.get("ventas"))}/{numero(ventas_mes)}')
                            if kpis.get('resenas') != total_resenas_mes or abs(decimal(kpis.get('ventas')) - ventas_mes) > Decimal('0.01'):
                                advertencias.append('El Dashboard devuelve indicadores distintos de las consultas directas a MySQL.')
                            else:
                                print('  Indicadores revisados coinciden.')
                        else:
                            advertencias.append(f'La API del Dashboard respondió HTTP {r.status_code}; revisar terminal de Flask, permisos y migraciones.')
                        hoy_url = f'/api/reportes/resumen?fecha={hoy.isoformat()}'
                        rr = cliente.get(hoy_url, headers=headers)
                        print(f'Reportes GET /api/reportes/resumen: HTTP {rr.status_code}')
                        if rr.status_code != 200:
                            advertencias.append(f'El reporte diario respondió HTTP {rr.status_code}.')
                    else:
                        hallazgos.append('Prueba interna de API omitida: no hay administrador activo o JWT_SECRET válido.')
                except Exception as e:
                    advertencias.append('No se pudo verificar la API autenticada: ' + type(e).__name__)
            else:
                hallazgos.append('Prueba de API omitida: falta Flask test_client o una tabla necesaria.')

            imprimir('6. RUTAS PRESENTES EN ESTE BACKEND')
            rutas = {r.rule + ' ' + ','.join(sorted(r.methods - {'OPTIONS','HEAD'})) for r in app.url_map.iter_rules()}
            esperadas = [('/api/bi/resenas','POST'),('/api/bi/resumen','GET'),
                         ('/api/reportes/resumen','GET'),('/api/reportes/corte','POST'),
                         ('/api/pedidos','POST'),('/api/cocina','GET'),('/api/sellos/mios','GET')]
            for ruta, metodo in esperadas:
                ok = any(r.rule == ruta and metodo in r.methods for r in app.url_map.iter_rules())
                print(f'{metodo:4} {ruta:<30} {"REGISTRADA" if ok else "FALTA"}')
                if not ok:
                    advertencias.append(f'Falta endpoint {metodo} {ruta}.')

        imprimir('7. CONCLUSIONES')
        if not advertencias:
            print('Sin alertas detectadas por estas consultas (esto NO sustituye pruebas en Angular).')
        else:
            for aviso in advertencias:
                print('REVISAR:', aviso)
        for nota in hallazgos:
            print('NOTA:', nota)
        print('NUNCA borres una tabla solo porque tenga cero filas. Este script no modifica datos.')
        if args.csv:
            salida = DIR / 'auditoria_integracion_paso78_tablas.csv'
            with salida.open('w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=['tabla','filas','finalidad','referenciada_por','recomendacion'])
                writer.writeheader()
                writer.writerows(filas_csv)
            print('CSV generado:', salida)
        print('FIN: AUDITORÍA DE SOLO LECTURA.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
