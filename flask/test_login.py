
import getpass
import requests

# ======================================
# CAFORIA - PRUEBA DE INICIO DE SESION
# ======================================

API_URL = "http://127.0.0.1:5000/api"


def probar_login():
    print("================================")
    print("CAFORIA - PRUEBA DE AUTENTICACION")
    print("================================")

    correo = input("Correo del administrador: ").strip()
    password = getpass.getpass("Contraseña: ")

    try:
        respuesta = requests.post(
            f"{API_URL}/auth/login",
            json={
                "correo": correo,
                "password": password
            },
            timeout=10
        )

        datos = respuesta.json()

        if respuesta.status_code != 200:
            print("Error al iniciar sesión:")
            print(datos.get("error", datos.get("mensaje", "Error desconocido")))
            return

        token = datos.get("token")

        if not token:
            print("Error: el servidor no devolvió un token.")
            return

        verificacion = requests.get(
            f"{API_URL}/auth/yo",
            headers={
                "Authorization": f"Bearer {token}"
            },
            timeout=10
        )

        if verificacion.status_code != 200:
            print("Error al verificar la sesión.")
            return

        usuario = verificacion.json()

        print("\n¡INICIO DE SESIÓN EXITOSO!")
        print("Nombre:", usuario.get("nombre"))
        print("Correo:", usuario.get("correo"))
        print("Rol:", usuario.get("rol"))
        print("Cuenta activa:", usuario.get("activo"))
        print("Token de autenticación: generado y validado")

    except requests.RequestException as error:
        print("No se pudo conectar con Flask.")
        print(type(error).__name__)


if __name__ == "__main__":
    probar_login()
