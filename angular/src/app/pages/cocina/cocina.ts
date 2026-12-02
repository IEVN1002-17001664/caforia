import { ChangeDetectorRef, Component, OnDestroy, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { ApiService, AuthService } from '../../core/api.service';

interface LineaPedido { nombre: string; cantidad: number; precio: number; }
interface PedidoCocina {
  id: number; folio: string; cliente: string; nombre_recoge: string;
  nota_cocina: string; telefono_contacto?: string; estado: string;
  estado_pago: string; creado_en: string; minutos: number; total: number;
  lineas: LineaPedido[];
}
interface InsumoCocina {
  id: number; nombre: string; unidad: string; existencia: number;
  minimo: number; alerta: boolean; activo: boolean;
}
interface AvisoAlmacen {
  id: number; detalle: string; prioridad: 'normal'|'alta'|'urgente';
  area: string; insumo_id: number|null; insumo: string;
  estado: string; creado_en: string;
}
interface ProductoReceta {
  id: number; nombre: string; categoria: string; activo: boolean;
  precio: number; costo: number;
  receta: { insumo_id: number; nombre: string; unidad: string; cantidad: number }[];
}
interface DetectorQR {
  detect(source: HTMLVideoElement): Promise<{rawValue:string}[]>;
}
type DetectorConstructor = new (config: {formats:string[]}) => DetectorQR;

@Component({
  selector: 'app-cocina', standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './cocina.html', styleUrl: './cocina.css'
})
export class Cocina implements OnInit, OnDestroy {
  private readonly api = inject(ApiService);
  private readonly cd = inject(ChangeDetectorRef);
  private readonly router = inject(Router);
  readonly auth = inject(AuthService);

  pestana: 'pedidos'|'recetas'|'avisos' = 'pedidos';
  pedidos: PedidoCocina[] = [];
  insumos: InsumoCocina[] = [];
  avisos: AvisoAlmacen[] = [];
  recetas: ProductoReceta[] = [];
  recetaSeleccionada = 0;
  codigo = '';
  validado: PedidoCocina|null = null;
  cargando = false;
  cargandoAvisos = false;
  cargandoRecetas = false;
  procesando = false;
  reportando = false;
  mostrarReporte = false;
  error = '';
  errorAvisos = '';
  errorRecetas = '';
  mensaje = '';
  camaraActiva = false;
  errorCamara = '';
  private stream: MediaStream|null = null;
  private frame = 0;
  private detector: DetectorQR|null = null;
  reporte = {detalle:'', prioridad:'normal' as 'normal'|'alta'|'urgente', insumo_id:0};

  ngOnInit(): void { void this.actualizar(); }
  ngOnDestroy(): void { this.detenerCamara(); }

  get columnas(): {estado:string;titulo:string;pedidos:PedidoCocina[]}[] {
    return [
      {estado:'Nuevo',titulo:'● Nuevos',pedidos:this.nuevos},
      {estado:'Preparando',titulo:'♨ Preparando',pedidos:this.preparando},
      {estado:'Listo',titulo:'✓ Listos',pedidos:this.listos}
    ];
  }
  get nuevos(): PedidoCocina[] { return this.pedidos.filter(p => p.estado === 'Nuevo'); }
  get preparando(): PedidoCocina[] { return this.pedidos.filter(p => p.estado === 'Preparando'); }
  get listos(): PedidoCocina[] { return this.pedidos.filter(p => p.estado === 'Listo'); }
  get alertasStock(): InsumoCocina[] { return this.insumos.filter(i => i.activo && i.alerta); }
  get avisosPendientes(): AvisoAlmacen[] { return this.avisos.filter(i => i.estado === 'pendiente'); }
  get recetaActual(): ProductoReceta|null {
    return this.recetas.find(p => p.id === Number(this.recetaSeleccionada)) || null;
  }

  cambiarPestana(destino: 'pedidos'|'recetas'|'avisos'): void {
    this.pestana = destino;
    if(destino === 'recetas' && !this.recetas.length) void this.cargarRecetas();
    if(destino === 'avisos') void this.actualizarAvisos();
  }

  async actualizar(): Promise<void> {
    if(this.cargando) return;
    this.cargando = true; this.error = ''; this.mensaje = '';
    try {
      const data = await this.api.get<PedidoCocina[]>('/cocina');
      if(!Array.isArray(data)) throw new Error('El servidor no devolvió una lista de pedidos.');
      this.pedidos = data.sort((a,b) => Date.parse(b.creado_en) - Date.parse(a.creado_en));
    } catch(e) { this.error = this.errorDe(e); }
    finally { this.cargando = false; this.cd.markForCheck(); }
    await this.actualizarAvisos();
  }

  async actualizarAvisos(): Promise<void> {
    if(this.cargandoAvisos) return;
    this.cargandoAvisos = true; this.errorAvisos = '';
    try {
      const [insumos, avisos] = await Promise.all([
        this.api.get<InsumoCocina[]>('/insumos'),
        this.api.get<AvisoAlmacen[]>('/incidencias')
      ]);
      if(!Array.isArray(insumos) || !Array.isArray(avisos)) throw new Error('Respuesta inválida de Almacén.');
      this.insumos = insumos;
      this.avisos = avisos.filter(a => a.area === 'almacen');
    } catch(e) { this.errorAvisos = this.errorDe(e); }
    finally { this.cargandoAvisos = false; this.cd.markForCheck(); }
  }

  async cargarRecetas(): Promise<void> {
    if(this.cargandoRecetas) return;
    this.cargandoRecetas = true; this.errorRecetas = '';
    try {
      const data = await this.api.get<ProductoReceta[]>('/productos?todos=1');
      if(!Array.isArray(data)) throw new Error('No se pudieron consultar las recetas.');
      this.recetas = data;
      if(!this.recetaSeleccionada && data.length) this.recetaSeleccionada = data[0].id;
    } catch(e) { this.errorRecetas = this.errorDe(e); }
    finally { this.cargandoRecetas = false; this.cd.markForCheck(); }
  }

  async avanzar(pedido: PedidoCocina): Promise<void> {
    if(this.procesando) return;
    const siguiente = pedido.estado === 'Nuevo' ? 'Preparando' : pedido.estado === 'Preparando' ? 'Listo' : '';
    if(!siguiente) return;
    this.procesando = true; this.error = ''; this.mensaje = '';
    try {
      await this.api.patch(`/pedidos/${pedido.id}/estado`, {estado:siguiente});
      await this.actualizar();
      this.mensaje = `${pedido.folio} actualizado a ${siguiente}.`;
    } catch(e) { this.error = this.errorDe(e); }
    finally { this.procesando = false; this.cd.markForCheck(); }
  }

  async escanear(): Promise<void> {
    const valor = this.codigo.trim();
    if(!valor || this.procesando) return;
    this.procesando = true; this.error = ''; this.mensaje = ''; this.validado = null;
    try {
      this.validado = await this.api.post<PedidoCocina>('/cocina/escanear', {codigo:valor});
      if(this.validado.estado !== 'Listo') this.error = 'El pedido todavía no está listo para entregar.';
    } catch(e) { this.error = this.errorDe(e); }
    finally { this.procesando = false; this.cd.markForCheck(); }
  }

  async entregar(): Promise<void> {
    if(!this.validado || this.validado.estado !== 'Listo' || this.procesando) return;
    this.procesando = true; this.error = ''; this.mensaje = '';
    try {
      const p = await this.api.post<PedidoCocina>('/cocina/entregar',{codigo:this.codigo.trim()});
      this.validado = null; this.codigo = '';
      await this.actualizar();
      this.mensaje = `Pedido ${p.folio} entregado. El QR y la clave corta quedan invalidados.`;
    } catch(e) { this.error = this.errorDe(e); }
    finally { this.procesando = false; this.cd.markForCheck(); }
  }

  async iniciarCamara(): Promise<void> {
    if(this.camaraActiva) return;
    this.errorCamara = '';
    const Detector = (window as unknown as {BarcodeDetector?: DetectorConstructor}).BarcodeDetector;
    if(!Detector || !navigator.mediaDevices?.getUserMedia) {
      this.errorCamara = 'El navegador no admite el lector de cámara. Usa un lector USB o pega el código.';
      return;
    }
    try {
      this.detector = new Detector({formats:['qr_code']});
      this.stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
      this.camaraActiva = true;
      this.cd.detectChanges();
      const video = document.getElementById('caforia-lector-video') as HTMLVideoElement|null;
      if(!video) throw new Error('No se pudo abrir el visor de la cámara.');
      video.srcObject = this.stream;
      await video.play();
      this.leerFotograma(video);
    } catch(e) {
      this.detenerCamara();
      this.errorCamara = e instanceof Error ? e.message : 'No fue posible acceder a la cámara.';
      this.cd.markForCheck();
    }
  }

  private leerFotograma(video: HTMLVideoElement): void {
    if(!this.camaraActiva || !this.detector) return;
    this.frame = window.requestAnimationFrame(async () => {
      if(!this.camaraActiva || !this.detector) return;
      try {
        const encontrados = await this.detector.detect(video);
        if(encontrados.length && encontrados[0].rawValue) {
          this.codigo = encontrados[0].rawValue;
          this.detenerCamara();
          this.cd.markForCheck();
          await this.escanear();
          return;
        }
      } catch { /* Si un fotograma falla se permite el siguiente. */ }
      if(this.camaraActiva) this.leerFotograma(video);
    });
  }

  detenerCamara(): void {
    this.camaraActiva = false;
    if(this.frame) window.cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.stream?.getTracks().forEach(t => t.stop());
    this.stream = null;
    this.detector = null;
  }

  async enviarReporte(): Promise<void> {
    if(this.reportando) return;
    const detalle = this.reporte.detalle.trim();
    if(!detalle || detalle.length > 500) {this.errorAvisos='Describe el problema en 500 caracteres como máximo.';return;}
    this.reportando = true; this.errorAvisos = ''; this.mensaje = '';
    try {
      await this.api.post('/incidencias',{
        detalle, prioridad:this.reporte.prioridad,
        insumo_id:this.reporte.insumo_id || null
      });
      this.reporte = {detalle:'',prioridad:'normal',insumo_id:0};
      this.mostrarReporte = false;
      await this.actualizarAvisos();
      this.mensaje = 'Aviso registrado en MySQL para Almacén.';
    } catch(e) {this.errorAvisos = this.errorDe(e);}
    finally {this.reportando = false;this.cd.markForCheck();}
  }

  cerrarSesion(): void {this.detenerCamara();this.auth.salir();void this.router.navigateByUrl('/acceso');}
  private errorDe(e:unknown):string {
    return e && typeof e === 'object' && 'status' in e ? this.api.error(e)
      : e instanceof Error ? e.message : 'No se pudo completar la operación.';
  }
}
