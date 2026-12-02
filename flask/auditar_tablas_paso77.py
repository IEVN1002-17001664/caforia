r"""CAFORIA / Paso 77: auditar las tablas actuales SIN modificar MySQL.

Uso desde C:\IEVN1002\caforia\flask:
    .\.venv\Scripts\python.exe auditar_tablas_paso77.py

Opcional: --csv para generar un reporte LOCAL sin incluir información de usuarios.

IMPORTANTE: Una tabla sin filas no significa que sea innecesaria. Este programa
NO ejecuta DELETE, DROP, ALTER ni UPDATE, y no consulta datos personales.
"""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from sqlalchemy import inspect, text

# Importar la misma app y mapeo que utiliza CAFORIA. No crear una BD alternativa.
from app import app
from models import db

FINALIDADES = {
    'usuarios': 'Cuentas, roles y autenticación',
    'proveedores': 'Catálogo de proveedores',
    'insumos': 'Existencia, mínimos y costo de materias primas',
    'productos': 'Catálogo de menú y precios',
    'recetas_lineas': 'Ingredientes y cantidades de recetas',
    'pedidos': 'Compras, pagos, estados, recolección y folios',
    'pedido_lineas': 'Detalle histórico por producto vendido',
    'movimientos_inventario': 'Auditoría de consumos, entradas y ajustes',
    'compras': 'Órdenes a proveedores y recepción',
    'compra_lineas': 'Insumos y precios de cada orden de compra',
    'incidencias': 'Avisos de Cocina a Almacén y su atención',
    'incidencia_seguimiento': 'Bitácora de responsables y estados de avisos',
    'gastos': 'Egresos para Caja y resultados',
    'cortes': 'Cierres periódicos de Caja y responsable',
    'stock_terminado': 'Porciones disponibles de productos por lote',
    'producciones': 'Elaboración de lotes y costo',
    'promociones': 'Cupones y descuentos',
    'campanas': 'Presupuesto y gasto de marketing',
    'movimientos_sellos': 'Historial y saldo del programa de fidelidad',
    'eventos_web': 'Eventos anónimos de visitas y checkout',
    'resenas': 'Calificaciones vinculadas a pedidos entregados',
    'competencia': 'Referencias de precio con fuente',
    'objetivos': 'Metas e hitos del Dashboard',
    'analisis_dafo': 'Observaciones DAFO guardadas',
    'mercado_referencias': 'Tamaño del mercado y metodología',
    'ajustes_sellos': 'Auditoría de cambios manuales de sellos',
    'cancelaciones_pedidos': 'Historial y motivo de cancelaciones',
}


def archivos_operativos() -> list[Path]:
    carpeta = Path(__file__).resolve().parent
    # No contar definiciones de modelos, migraciones ni el propio auditor como uso operativo.
    candidatos = ('app.py', 'dashboard_ext.py', 'seed.py')
    return [carpeta / n for n in candidatos if (carpeta / n).is_file()]


def main() -> int:
    parser = argparse.ArgumentParser(description='Auditoría de tablas CAFORIA, solo lectura')
    parser.add_argument('--csv', action='store_true', help='Exportar reporte sin datos personales')
    args = parser.parse_args()

    fuentes = {p.name: p.read_text(encoding='utf-8', errors='replace') for p in archivos_operativos()}
    with app.app_context():
        inspector = inspect(db.engine)
        actuales = sorted(inspector.get_table_names())
        mapeadas = set(db.metadata.tables)
        por_modelo = {}
        for mapper in db.Model.registry.mappers:
            if mapper.local_table is not None:
                por_modelo[mapper.local_table.name] = mapper.class_.__name__
        dependencias = {tabla: [] for tabla in actuales}
        for tabla in actuales:
            for fk in inspector.get_foreign_keys(tabla):
                destino = fk.get('referred_table')
                if destino in dependencias:
                    dependencias[destino].append(tabla)

        filas = []
        with db.engine.connect() as conn:
            for tabla in actuales:
                # El nombre se obtiene del inspector de SQLAlchemy, no del usuario.
                if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', tabla):
                    print('Se omite tabla con identificador inesperado:', repr(tabla))
                    continue
                nombre_sql = conn.dialect.identifier_preparer.quote(tabla)
                try:
                    total = int(conn.execute(text(f'SELECT COUNT(*) FROM {nombre_sql}')).scalar() or 0)
                except Exception as exc:
                    total = None
                    print(f'[AVISO] No se pudo contar {tabla}: {type(exc).__name__}')
                modelo = por_modelo.get(tabla)
                referencias = [n for n, codigo in fuentes.items()
                               if modelo and re.search(r'\b'+re.escape(modelo)+r'\b', codigo)]
                definida = tabla in mapeadas
                flujo = 'Referenciada por código operativo' if referencias else (
                    'Modelo declarado; uso operativo por verificar' if definida else 'Sin modelo conocido: revisar procedencia')
                filas.append({
                    'tabla': tabla,
                    'registros': 'NO DISPONIBLE' if total is None else total,
                    'modelo': modelo or 'NO ENCONTRADO',
                    'referencias': ', '.join(referencias) or '-',
                    'dependencias': ', '.join(sorted(set(dependencias[tabla]))) or '-',
                    'finalidad': FINALIDADES.get(tabla, 'No catalogada: requiere revisión'),
                    'clasificacion': flujo,
                })
        print('\n=== CAFORIA | AUDITORÍA DE TABLAS (SOLO LECTURA) ===')
        print(f'Tablas encontradas: {len(actuales)} | Modelos declarados: {len(mapeadas)}')
        print(f'Archivos operativos examinados: {", ".join(fuentes) or "ninguno"}')
        print('\n{:<28} {:>9}  {:<23} {}'.format('TABLA', 'FILAS', 'MODELO', 'FLUJO'))
        print('-' * 96)
        for v in filas:
            print('{:<28} {:>9}  {:<23} {}'.format(v['tabla'][:28], str(v['registros']),v['modelo'][:23],v['clasificacion']))
        nuevas = sorted(set(actuales) - mapeadas)
        faltantes = sorted(mapeadas - set(actuales))
        if nuevas:
            print('\n[REVISAR] Tablas presentes en MySQL sin modelo SQLAlchemy:', ', '.join(nuevas))
        if faltantes:
            print('\n[REVISAR] Modelos sin tabla creada:', ', '.join(faltantes))
        print('\nATENCIÓN: tabla vacía ≠ tabla innecesaria; una tabla de auditoría puede empezar en cero.')
        print('Este informe NO autoriza eliminar tablas. No se ejecutó ningún cambio en MySQL.')
        if args.csv:
            salida = Path(__file__).resolve().parent / 'auditoria_tablas_paso77.csv'
            with salida.open('w',encoding='utf-8-sig',newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(filas[0]) if filas else ['tabla'])
                w.writeheader()
                w.writerows(filas)
            print('CSV local generado:', salida)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
