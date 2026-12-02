import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { ApiService, AuthService } from '../../../core/api.service';

interface MovimientoSello { id:number; tipo:string; cantidad:number; pedido_id:number; creado_en:string; }
interface ResumenSellos {
  id:number; nombre:string; correo:string; sellos:number;
  sellos_disponibles:number; sellos_ganados:number; sellos_canjeados:number;
  canjes_realizados:number; pedidos_entregados:number; pedidos:number;
  movimientos:MovimientoSello[];
}

@Component({
  selector: 'app-sellos', standalone:true, imports:[CommonModule, RouterLink],
  templateUrl:'./sellos.html', styleUrl:'./sellos.css'
})
export class Sellos implements OnInit {
  auth = inject(AuthService);
  private api = inject(ApiService);
  private cdr = inject(ChangeDetectorRef);
  datos: ResumenSellos | null = null;
  cargando = false;
  error = '';
  ngOnInit():void { void this.actualizar(); }
  get actuales():number { return Math.max(0, Number(this.datos?.sellos ?? 0)); }
  get canjes():number { return Number(this.datos?.canjes_realizados ?? 0); }
  get sellosCanjeados():number { return Number(this.datos?.sellos_canjeados ?? 0); }
  get ganados():number { return Number(this.datos?.sellos_ganados ?? 0); }
  get entregados():number { return Number(this.datos?.pedidos_entregados ?? 0); }
  get recompensaDisponible():boolean { return this.actuales >= 9; }
  get avance():number { return this.actuales % 9; }
  get faltantes():number { return this.recompensaDisponible ? 0 : 9-this.avance; }
  get casillas():boolean[] { return Array.from({length:9}, (_,i)=>i<(this.recompensaDisponible ? 9 : this.avance)); }
  async actualizar():Promise<void> {
    if(this.cargando) return;
    this.cargando=true;this.error='';
    try {this.datos=await this.api.get<ResumenSellos>('/sellos/mios');}
    catch(e) {
      this.datos=null;
      this.error=this.api.error(e);
      if ((e as {status?:number})?.status===404) this.error='La versión de Flask que está ejecutándose no tiene la API de sellos. Reinicia el backend actualizado.';
      if ((e as {status?:number})?.status===500) this.error='Flask tuvo un error al consultar los sellos. Ejecuta diagnosticar_sellos.py y revisa la migración de MySQL.';
    }
    finally {this.cargando=false;this.cdr.markForCheck();}
  }
}
