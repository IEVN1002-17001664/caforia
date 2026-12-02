import { Injectable, signal } from '@angular/core';

export interface PeticionDialogo {
  tipo: 'confirmacion' | 'entrada';
  titulo: string;
  mensaje: string;
  valorInicial: string;
}

@Injectable({providedIn: 'root'})
export class DialogoService {
  readonly actual = signal<PeticionDialogo|null>(null);
  readonly valor = signal('');
  private resolver: ((respuesta:boolean|string|null)=>void)|null = null;

  private abrir(tipo:PeticionDialogo['tipo'], mensaje:string, valorInicial='', titulo='Confirmar acción'):Promise<boolean|string|null> {
    // Una sola confirmación a la vez; nunca reemplazamos una confirmación pendiente.
    if(this.actual()) return Promise.reject(new Error('Ya hay una confirmación pendiente.'));
    this.valor.set(valorInicial);
    this.actual.set({tipo,titulo,mensaje,valorInicial});
    return new Promise(resolve=>{this.resolver=resolve;});
  }
  async confirmar(mensaje:string, titulo='Confirmar acción'):Promise<boolean> {
    return (await this.abrir('confirmacion',mensaje,'',titulo)) === true;
  }
  async solicitar(mensaje:string, valorInicial='', titulo='Ingresar datos'):Promise<string|null> {
    const r=await this.abrir('entrada',mensaje,valorInicial,titulo);
    return typeof r === 'string' ? r : null;
  }
  responder(aceptar:boolean):void {
    const peticion=this.actual();
    if(!peticion)return;
    const resultado=aceptar ? (peticion.tipo==='entrada'?this.valor():true) : (peticion.tipo==='entrada'?null:false);
    this.actual.set(null);
    const fn=this.resolver;this.resolver=null;fn?.(resultado);
  }
}
