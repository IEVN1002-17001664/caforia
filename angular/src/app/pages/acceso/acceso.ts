import { Component, ChangeDetectorRef, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { ApiService, AuthService, Usuario } from '../../core/api.service';

interface RespuestaLogin { token: string; usuario: Usuario; }

@Component({
  selector: 'app-acceso', standalone: true,
  imports: [FormsModule, RouterLink],
  templateUrl: './acceso.html', styleUrl: './acceso.css'
})
export class Acceso {
  private readonly cdr = inject(ChangeDetectorRef);
  private readonly router = inject(Router);
  readonly api = inject(ApiService);
  readonly auth = inject(AuthService);
  registrar = false;
  ocupado = false;
  nombre = '';
  correo = '';
  password = '';
  error = '';
  aviso = '';

  get tipoUsuario(): string {
    const nombres: Record<string,string> = {
      admin:'Administrador', cliente:'Cliente', cocina:'Personal de cocina',
      almacen:'Almacén', compras:'Compras', caja:'Caja'
    };
    return nombres[this.auth.usuario()?.rol || ''] || 'Usuario';
  }

  get destinoActual(): string {
    return this.destinoParaRol(this.auth.usuario()?.rol || 'cliente');
  }

  private destinoParaRol(rol:string):string {
    if (rol === 'cliente') return '/';
    if (rol === 'cocina') return '/cocina';
    if (rol === 'almacen') return '/almacen';
    if (rol === 'compras') return '/gestion/compras';
    if (rol === 'caja') return '/caja';
    return '/gestion/dashboard';
  }

  cambiarModo():void {
    this.registrar = !this.registrar;
    this.error = ''; this.aviso = ''; this.password = '';
  }

  async enviar():Promise<void> {
    if (this.ocupado) return;
    this.ocupado = true; this.error = ''; this.aviso = '';
    try {
      if (this.registrar) {
        await this.api.post('/auth/registro', {
          nombre:this.nombre.trim(),correo:this.correo.trim(),password:this.password
        });
        this.aviso = 'Cuenta creada. Ya puedes iniciar sesión.';
        this.registrar = false;
        this.password = '';
      } else {
        const respuesta = await this.api.post<RespuestaLogin>('/auth/login', {
          correo:this.correo.trim(), password:this.password
        });
        this.auth.guardar(respuesta.usuario,respuesta.token);
        this.password = '';
        await this.router.navigateByUrl(this.destinoParaRol(respuesta.usuario.rol));
      }
    } catch(e) { this.error = this.api.error(e); }
    finally { this.ocupado = false; this.cdr.markForCheck(); }
  }

  cerrarSesion():void {
    this.auth.salir(); this.password=''; this.error='';
    this.aviso='Sesión cerrada correctamente.';
  }
}
