"""Solo lectura. Diagnóstico real del error de Mis sellos. No cambia ni crea datos."""
import jwt
from datetime import datetime, timezone, timedelta
from sqlalchemy import inspect
from app import app, db, SECRET
from models import Usuario, MovimientoSello


def revisar():
    print('=== CAFORIA | Diagnóstico Mis sellos (solo lectura) ===')
    with app.app_context():
        tablas = set(inspect(db.engine).get_table_names())
        for name in ('usuarios','pedidos','movimientos_sellos','promociones','campanas'):
            print(('[OK]' if name in tablas else '[FALTA]'), name)
        rutas = {r.rule for r in app.url_map.iter_rules()}
        print(('[OK]' if '/api/sellos/mios' in rutas else '[FALTA]'), 'API /api/sellos/mios')
        if 'movimientos_sellos' not in tablas:
            print('DIAGNÓSTICO: falta migración de producción y sellos (migrar_paso62.py).')
            return
        cuenta = Usuario.query.filter_by(rol='cliente', activo=True).first()
        if not cuenta:
            print('No hay un cliente activo para verificar la ruta; crea uno desde Angular.')
            return
        print('Filas de movimientos_sellos:', db.session.query(MovimientoSello.id).count())
        if not SECRET:
            print('Falta JWT_SECRET. No se prueba autenticación.');return
        token = jwt.encode({'sub': str(cuenta.id), 'exp': datetime.now(timezone.utc)+timedelta(minutes=3)}, SECRET, algorithm='HS256')
        with app.test_client() as cliente:
            res = cliente.get('/api/sellos/mios', headers={'Authorization': 'Bearer '+token})
            print('HTTP /api/sellos/mios:', res.status_code)
            if res.status_code == 200:
                j=res.get_json() or {}
                print('Saldo de sellos:',j.get('sellos'),'· Movimientos:',len(j.get('movimientos') or []))
                print('Ruta de sellos: OPERATIVA. Si Angular falla, revisa servidor Flask, red y sesión JWT.')
            else:
                mensaje=(res.get_json(silent=True) or {}).get('error','Error interno en Flask, revisar consola.')
                print('Respuesta del servidor:',mensaje)
    print('FIN de diagnóstico. Ninguna fila modificada.')

if __name__=='__main__':
    revisar()
