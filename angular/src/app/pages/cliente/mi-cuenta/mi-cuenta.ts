import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService, AuthService, Usuario } from '../../../core/api.service';

interface Perfil extends Usuario { telefono?: string; }
@Component({selector:'app-mi-cuenta',standalone:true,imports:[FormsModule,RouterLink],templateUrl:'./mi-cuenta.html',styleUrl:'./mi-cuenta.css'})
export class MiCuenta implements OnInit {
  auth=inject(AuthService);
  private api=inject(ApiService);
  private cdr=inject(ChangeDetectorRef);
  perfil:Perfil|null=null;
  nombre=''; telefono=''; error=''; aviso=''; cargando=false; guardando=false;
  actualPassword=''; nuevaPassword=''; repetirPassword=''; cambiandoPassword=false; avisoPassword=''; errorPassword='';
  ngOnInit():void{void this.cargar();}
  async cargar():Promise<void>{
    this.cargando=true;this.error='';
    try{const perfil=await this.api.get<Perfil>('/cuenta');this.perfil=perfil;this.nombre=perfil.nombre;this.telefono=perfil.telefono||'';}
    catch(e){this.error=this.api.error(e);}
    finally{this.cargando=false;this.cdr.markForCheck();}
  }
  async guardar():Promise<void>{
    if(this.guardando)return;
    const nombre=this.nombre.trim();const telefono=this.telefono.replace(/[^0-9]/g,'');
    if(nombre.length<2 || nombre.length>120){this.error='Escribe un nombre de 2 a 120 caracteres.';return;}
    if(telefono && !/^[0-9]{10}$/.test(telefono)){this.error='Introduce un teléfono de 10 dígitos o déjalo vacío.';return;}
    this.error='';this.aviso='';this.guardando=true;
    try{
      const actualizado=await this.api.patch<Perfil>('/cuenta',{nombre,telefono});
      this.perfil=actualizado;this.nombre=actualizado.nombre;this.telefono=actualizado.telefono||'';
      const token=this.auth.token();if(token)this.auth.guardar(actualizado,token);
      this.aviso='Tus datos se guardaron correctamente en CAFORIA.';
    }catch(e){this.error=this.api.error(e);}
    finally{this.guardando=false;this.cdr.markForCheck();}
  }
  async cambiarPassword():Promise<void>{
    if(this.cambiandoPassword)return;
    this.errorPassword='';this.avisoPassword='';
    if(!this.actualPassword){this.errorPassword='Escribe tu contraseña actual.';return;}
    if(this.nuevaPassword.length<10 || !/[A-Za-zÀ-ÿ]/.test(this.nuevaPassword) || !/\d/.test(this.nuevaPassword)){
      this.errorPassword='La nueva contraseña requiere al menos 10 caracteres, letras y números.';return;
    }
    if(this.nuevaPassword!==this.repetirPassword){this.errorPassword='Las contraseñas nuevas no coinciden.';return;}
    if(this.actualPassword===this.nuevaPassword){this.errorPassword='La contraseña nueva debe ser diferente de la actual.';return;}
    this.cambiandoPassword=true;
    try{
      await this.api.post('/cuenta/password',{password_actual:this.actualPassword,password_nueva:this.nuevaPassword});
      this.actualPassword='';this.nuevaPassword='';this.repetirPassword='';
      this.avisoPassword='Tu contraseña se actualizó correctamente.';
    }catch(e){this.errorPassword=this.api.error(e);}
    finally{this.cambiandoPassword=false;this.cdr.markForCheck();}
  }

}
