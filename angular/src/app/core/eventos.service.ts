import { Injectable, inject } from '@angular/core';
import { Router, NavigationEnd } from '@angular/router';
import { filter } from 'rxjs';
import { ApiService } from './api.service';

/** Contador anónimo de sesiones. Nunca se almacena nombre, email ni IP del cliente. */
@Injectable({providedIn:'root'})
export class EventosService {
  private api = inject(ApiService);
  private router = inject(Router);
  private visitante = this.crearId();
  constructor(){
    this.router.events.pipe(filter((e):e is NavigationEnd=>e instanceof NavigationEnd)).subscribe(e=>{
      if(e.urlAfterRedirects==='/')void this.registrar('visita');
      if(e.urlAfterRedirects==='/sellos' || e.urlAfterRedirects==='/pedidos')void this.registrar('menu');
    });
  }
  private crearId():string {
    try {let id=sessionStorage.getItem('caforia_anonimo');
      if(!id){id=crypto.randomUUID();sessionStorage.setItem('caforia_anonimo',id);} return id;
    } catch {return '00000000-0000-4000-8000-000000000000';}
  }
  async registrar(tipo:'visita'|'menu'|'checkout'):Promise<void>{
    try{await this.api.post('/bi/evento',{tipo,visitante:this.visitante,canal:'directo'});}
    catch{/* El monitoreo nunca debe impedir una compra ni el uso del menú. */}
  }
}
