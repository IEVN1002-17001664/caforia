import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ApiService, AuthService } from '../../core/api.service';

interface Incidencia {
  id: number; area: string; insumo_id: number|null; insumo: string;
  detalle: string; prioridad: 'normal'|'alta'|'urgente';
  estado: string; creado_en: string;
}
interface Insumo {
  id: number; nombre: string; existencia: number; minimo: number;
  unidad: string; activo: boolean; alerta: boolean;
}
interface Receta {
  id: number; nombre: string; categoria: string; precio: number;
  receta: {insumo_id:number;nombre:string;cantidad:number;unidad:string}[];
}

@Component({
  selector:'app-almacen', standalone:true,
  imports:[CommonModule,RouterLink],
  templateUrl:'./almacen.html',styleUrl:'./almacen.css'
})
export class Almacen implements OnInit {
  private readonly api=inject(ApiService);
  private readonly cd=inject(ChangeDetectorRef);
  private readonly router=inject(Router);
  readonly auth=inject(AuthService);
  avisos:Incidencia[]=[];
  insumos:Insumo[]=[];
  recetas:Receta[]=[];
  cargando=false;
  procesandoId=0;
  error='';
  mensaje='';
  verHistorial=false;
  recetasAbiertas=false;

  ngOnInit():void {void this.actualizar();}
  get pendientes():Incidencia[] {
    const pesos:Record<string,number>={urgente:0,alta:1,normal:2};
    return this.avisos.filter(a=>a.estado==='pendiente').sort((a,b)=>
      (pesos[a.prioridad]??3)-(pesos[b.prioridad]??3) || Date.parse(b.creado_en)-Date.parse(a.creado_en));
  }
  get atendidas():Incidencia[]{return this.avisos.filter(a=>a.estado==='atendida');}
  get bajoMinimo():Insumo[]{return this.insumos.filter(i=>i.activo&&i.alerta);}

  async actualizar():Promise<void>{
    if(this.cargando)return;
    this.cargando=true;this.error='';
    try{
      const [avisos,insumos]=await Promise.all([
        this.api.get<Incidencia[]>('/incidencias'),this.api.get<Insumo[]>('/insumos')
      ]);
      if(!Array.isArray(avisos)||!Array.isArray(insumos))throw new Error('El servidor no devolvió los datos esperados.');
      this.avisos=avisos.filter(a=>a.area==='almacen');
      this.insumos=insumos;
    }catch(e){this.error=this.errorDe(e);}
    finally{this.cargando=false;this.cd.markForCheck();}
  }

  async atender(aviso:Incidencia):Promise<void>{
    if(this.procesandoId || aviso.estado!=='pendiente')return;
    if(!confirm(`¿Marcar como atendido el aviso #${aviso.id}? Esto NO modifica el inventario.`))return;
    this.procesandoId=aviso.id;this.error='';this.mensaje='';
    try{
      await this.api.patch(`/incidencias/${aviso.id}`,{estado:'atendida'});
      await this.actualizar();
      this.mensaje=`Aviso #${aviso.id} atendido y actualizado en MySQL.`;
    }catch(e){this.error=this.errorDe(e);}
    finally{this.procesandoId=0;this.cd.markForCheck();}
  }

  async consultarRecetas():Promise<void>{
    this.recetasAbiertas=!this.recetasAbiertas;
    if(!this.recetasAbiertas || this.recetas.length)return;
    this.error='';
    try{
      this.recetas=await this.api.get<Receta[]>('/productos?todos=1');
    }catch(e){this.error=this.errorDe(e);}
    finally{this.cd.markForCheck();}
  }

  cerrarSesion():void{this.auth.salir();void this.router.navigateByUrl('/acceso');}
  private errorDe(e:unknown):string{
    return e&&typeof e==='object'&&'status' in e ? this.api.error(e)
      :e instanceof Error?e.message:'No se pudo completar la operación.';
  }
}
