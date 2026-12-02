import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { ApiService, AuthService } from '../../../core/api.service';
import { DialogoService } from '../../../core/dialogo.service';
import { CaforiaDialogoComponent } from '../../../core/dialogo.component';

interface LineaPedido {
  producto_id: number;
  nombre: string;
  cantidad: number;
  precio: number;
}

interface PedidoCliente {
  id: number;
  folio: string;
  estado: string;
  estado_pago: string;
  metodo_pago: string | null;
  total: number;
  creado_en: string | null;
  pagado_en: string | null;
  entregado_en: string | null;
  minutos: number | null;
  lineas: LineaPedido[];
  qr?: string;
  codigo_recoleccion?: string;
  clave_recoleccion?: string;
}

@Component({
  selector: 'app-mis-pedidos',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, CaforiaDialogoComponent],
  templateUrl: './mis-pedidos.html',
  styleUrl: './mis-pedidos.css'
})
export class MisPedidos implements OnInit {
  readonly auth = inject(AuthService);
  private readonly api = inject(ApiService);
  readonly dialogos = inject(DialogoService);
  private readonly router = inject(Router);
  private readonly cdr = inject(ChangeDetectorRef);

  pedidos: PedidoCliente[] = [];
  cargando = false;
  error = '';
  actualizado = false;
  claveCopiada = '';
  avisoCopia = '';
  resenas: {id:number;pedido_id:number;estrellas:number;comentario:string}[] = [];
  resenasCargadas = false;
  errorResenas = '';
  resenaForm: Record<number,{estrellas:number;comentario:string}> = {};
  avisoResena = '';
  guardandoResena = false;
  cancelando = 0;
  async cancelarPedido(pedido:PedidoCliente):Promise<void> {
    if(this.cancelando || !this.puedeCancelar(pedido))return;
    const motivo=await this.dialogos.solicitar(`¿Cancelar pedido ${pedido.folio}? Escribe el motivo:`, 'Ya no necesito el pedido.');
    if(motivo===null)return;
    if(motivo.trim().length<5){this.error='Escribe un motivo de al menos cinco caracteres.';return;}
    if(!await this.dialogos.confirmar('Se cancelará el pedido. Los pagos digitales escolares, inventario y sellos se conciliarán en MySQL. ¿Confirmas?'))return;
    this.cancelando=pedido.id;this.error='';
    try {
      await this.api.post(`/pedidos/${pedido.id}/cancelar`,{motivo:motivo.trim()});
      await this.actualizar();
      this.avisoResena='Pedido cancelado y operaciones internas conciliadas.';
    } catch(e){this.error=this.api.error(e);}
    finally{this.cancelando=0;this.cdr.markForCheck();}
  }
  puedeCancelar(p:PedidoCliente):boolean {
    return (p.estado==='Nuevo' && p.estado_pago==='pagado') || (p.estado==='PendientePago' && p.estado_pago==='pendiente');
  }
  tieneResena(id:number):boolean{return this.resenas.some(r=>r.pedido_id===id);}
  resenaDe(id:number): {id:number;pedido_id:number;estrellas:number;comentario:string}|undefined {
    return this.resenas.find(r=>r.pedido_id===id);
  }
  async enviarResena(id:number):Promise<void>{
    if(this.guardandoResena || this.tieneResena(id))return;
    this.guardandoResena=true;this.avisoResena='';
    try{
      const f=this.resenaForm[id] || {estrellas:5,comentario:''};
      await this.api.post('/bi/resenas',{pedido_id:id,estrellas:Number(f.estrellas),comentario:f.comentario});
      this.resenas=await this.api.get<typeof this.resenas>('/bi/resenas/mias');
      this.resenasCargadas=true;
      this.errorResenas='';
      // El pedido sigue entregado en MySQL: solamente cambia de pestaña.
      if (this.tieneResena(id)) {
        this.seccion='entregados';
        this.avisoResena='Gracias, tu opinión se guardó. El pedido ahora aparece en Entregados.';
      } else {
        this.avisoResena='La opinión se envió, pero aún no se refleja en tu historial. Pulsa Actualizar pedidos.';
      }
    }catch(e){this.avisoResena=this.api.error(e);}
    finally{this.guardandoResena=false;this.cdr.markForCheck();}
  }
  sellos = 0;
  canjesRealizados = 0;
  sellosCanjeados = 0;
  seccion: 'pendientes'|'entregados'|'cancelados'|'sin_resena' = 'pendientes';
  movimientosSellos: {id:number;cantidad:number;tipo:string;pedido_id:number}[] = []; 

  readonly etapas = ['Nuevo', 'Preparando', 'Listo', 'Entregado'];

  ngOnInit(): void {
    void this.actualizar();
  }

  get pendientes(): PedidoCliente[] {
    return this.pedidos.filter(p => p.estado !== 'Entregado' && p.estado !== 'Cancelado');
  }

  get entregados(): PedidoCliente[] {
    // Entregados es el historial normal de compras ya opinadas.
    // Si falla la API de opiniones, mostramos todo el historial para no ocultar pedidos.
    return this.pedidos.filter(p => p.estado === 'Entregado' && (
      !this.resenasCargadas || p.estado_pago !== 'pagado' || this.tieneResena(p.id)
    ));
  }

  get cancelados(): PedidoCliente[] {
    return this.pedidos.filter(p => p.estado === 'Cancelado');
  }

  // No suponer que una reseña no existe si el endpoint de opiniones falla.
  get entregadosSinResena(): PedidoCliente[] {
    if (!this.resenasCargadas) return [];
    return this.pedidos.filter(p => p.estado === 'Entregado' && p.estado_pago === 'pagado' && !this.tieneResena(p.id));
  }

  get entregadosVisibles(): PedidoCliente[] {
    if (this.seccion === 'sin_resena') return this.entregadosSinResena;
    return this.entregados;
  }

  get tituloEntregados(): string {
    if (this.seccion === 'sin_resena') return 'Pedidos sin reseña';
    return 'Pedidos entregados';
  }


  async actualizar(): Promise<void> {
    if (this.cargando) return;
    this.cargando = true;
    this.error = '';
    this.actualizado = false;
    this.cdr.markForCheck();

    try {
      const datos = await this.api.get<PedidoCliente[]>('/pedidos/mios');
      if (!Array.isArray(datos)) {
        throw new Error('El servidor no devolvió una lista de pedidos.');
      }
      this.pedidos = datos;
      for (const pedido of datos) {
        if (!this.resenaForm[pedido.id]) this.resenaForm[pedido.id] = {estrellas:5, comentario:''};
      }
      try {
        this.resenas = await this.api.get<typeof this.resenas>('/bi/resenas/mias');
        this.resenasCargadas = true;
        this.errorResenas = '';
      } catch {
        this.resenasCargadas = false;
        this.errorResenas = 'No se pudieron consultar las reseñas. Pulsa Actualizar pedidos para reintentarlo.';
      }
      try {
        const fidelidad = await this.api.get<{sellos:number;canjes_realizados:number;sellos_canjeados:number;movimientos:{id:number;cantidad:number;tipo:string;pedido_id:number}[]}>('/sellos/mios');
        this.sellos = fidelidad.sellos;
        this.canjesRealizados = fidelidad.canjes_realizados;
        this.sellosCanjeados = fidelidad.sellos_canjeados;
        this.movimientosSellos = fidelidad.movimientos;
      } catch { /* Nunca ocultar pedidos si falla la tarjeta de sellos */ }
      this.actualizado = true;
    } catch (e) {
      // No ocultamos pedidos existentes ante un error temporal de conexión.
      this.error = (e && typeof e === 'object' && 'status' in e)
        ? this.api.error(e)
        : 'No se pudieron consultar tus pedidos. Revisa la conexión con Flask.';
    } finally {
      this.cargando = false;
      this.cdr.markForCheck();
    }
  }

  estadoVisible(pedido: PedidoCliente): string {
    if (pedido.estado === 'Cancelado') return 'Cancelado';
    if (pedido.estado_pago !== 'pagado') return 'Pendiente de pago';
    const etiquetas: Record<string, string> = {
      Nuevo: 'Recibido en cocina',
      Preparando: 'En preparación',
      Listo: 'Listo para recoger',
      Entregado: 'Entregado',
      Cancelado: 'Cancelado'
    };
    return etiquetas[pedido.estado] || pedido.estado;
  }

  etapaIndice(estado: string): number {
    return this.etapas.indexOf(estado);
  }

  pagoConfirmado(pedido: PedidoCliente): boolean {
    return pedido.estado_pago === 'pagado';
  }

  mostrarCodigo(pedido: PedidoCliente): boolean {
    return this.pagoConfirmado(pedido)
      && pedido.estado !== 'Entregado'
      && pedido.estado !== 'Cancelado'
      && !!pedido.qr
      && !!pedido.clave_recoleccion;
  }

  async copiarClave(clave: string): Promise<void> {
    this.avisoCopia = '';
    try {
      await navigator.clipboard.writeText(clave);
      this.claveCopiada = clave;
    } catch {
      this.claveCopiada = '';
      this.avisoCopia = 'Puedes seleccionar la clave y copiarla manualmente.';
    }
    this.cdr.markForCheck();
  }

  cerrarSesion(): void {
    this.auth.salir();
    void this.router.navigateByUrl('/acceso');
  }
}
