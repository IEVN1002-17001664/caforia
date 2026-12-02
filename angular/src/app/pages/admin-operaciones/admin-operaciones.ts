import { ChangeDetectorRef, Component, OnDestroy, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { ApiService, AuthService } from '../../core/api.service';
import { DialogoService } from '../../core/dialogo.service';
import { CaforiaDialogoComponent } from '../../core/dialogo.component';

interface Insumo {
  id: number; nombre: string; unidad: string; existencia: number; minimo: number;
  cantidad_paquete: number; precio_paquete: number; costo_unitario: number;
  proveedor: string; proveedor_id: number | null; alerta: boolean; activo: boolean;
}
interface Proveedor { id:number; nombre:string; telefono:string; correo:string; notas:string; activo:boolean; }
interface CompraLinea { insumo_id:number; nombre?:string; cantidad:number; precio_unitario?:number; }
interface Compra { id:number; proveedor:string; proveedor_id:number; estado:string; creado_en:string; items:CompraLinea[]; }
interface Movimiento { id:number; insumo:string; tipo:string; cantidad:number; referencia:string; creado_en:string; }
interface Incidencia { id:number; detalle:string; prioridad:string; insumo:string; insumo_id?:number|null; estado:string; creado_en:string; responsable_id?:number|null; responsable?:string; nota_atencion?:string; atendido_en?:string|null; seguimiento?:{id:number;estado_anterior:string;estado_nuevo:string;nota:string;creado_en:string}[]; }
interface Usuario { id:number; nombre:string; correo:string; telefono?:string; rol:string; activo:boolean; }
interface ProduccionResumen {producto_id:number; producto:string; rendimiento_lote:number; porciones:number; costo_por_porcion:number; costo_por_lote:number;}
interface ProduccionHecha {id:number;producto:string;lotes:number;porciones:number;costo:number;creado_en:string;}
interface ProduccionAPI {productos:ProduccionResumen[];historial:ProduccionHecha[];}
interface ClienteSellos {id:number;nombre:string;correo:string;sellos:number;sellos_disponibles:number;sellos_ganados:number;sellos_canjeados:number;canjes_realizados:number;pedidos_entregados:number;pedidos:number; movimientos:{id:number;cantidad:number;tipo:string;pedido_id:number;creado_en:string}[];ajustes?:{id:number;cantidad:number;motivo:string;revierte_id:number|null;revertido:boolean;creado_en:string}[];}
interface Promocion {id:number;nombre:string;codigo:string;porcentaje:number;activo:boolean;usos:number;}
interface Campana {id:number;nombre:string;canal:string;presupuesto:number;gastado:number;activo:boolean;}
interface Resumen { fecha:string; pedidos:number; ventas:number; costo:number; gastos:number; utilidad_estimada:number; listos:number; entregados:number; corte:boolean; zona_horaria?:string; }
interface IndicadoresMes { periodo:{desde:string;hasta:string}; kpis:{ventas:number;pedidos_pagados:number;resenas:number;calificacion_media:number|null;utilidad_estimada:number;conversion_aproximada_pct:number|null}; }
interface Pedido { id:number; folio:string; cliente:string; creado_en:string; nombre_recoge:string; estado:string; estado_pago:string; metodo_pago:string; total:number; lineas:{nombre:string;cantidad:number}[]; }

type Vista = 'dashboard'|'ordenes'|'avisos'|'inventario'|'proveedores'|'compras'|'produccion'|'clientes'|'sellos'|'promociones'|'reportes'|'corte'|'usuarios';

@Component({
  selector: 'app-admin-operaciones',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, CaforiaDialogoComponent],
  templateUrl: './admin-operaciones.html',
  styleUrl: './admin-operaciones.css'
})
export class AdminOperaciones implements OnInit, OnDestroy {
  readonly api = inject(ApiService);
  readonly dialogos = inject(DialogoService);
  readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly cdr = inject(ChangeDetectorRef);
  private subscription?: Subscription;
  vista: Vista = 'dashboard';
  cargando = false;
  guardando = false;
  error = '';
  aviso = '';
  resumen: Resumen | null = null;
  acumuladoMes: IndicadoresMes | null = null;
  insumos: Insumo[] = [];
  proveedores: Proveedor[] = [];
  compras: Compra[] = [];
  movimientos: Movimiento[] = [];
  incidencias: Incidencia[] = [];
  usuarios: Usuario[] = [];
  pedidos: Pedido[] = [];
  errorPedidos = '';
  get pedidosCancelables():Pedido[] {
    return this.pedidos.filter(p => p.estado === 'Nuevo').sort((a,b) => b.id-a.id);
  }

  lotes: ProduccionResumen[] = [];
  producciones: ProduccionHecha[] = [];
  clientes: ClienteSellos[] = [];
  promociones: Promocion[] = [];
  campanas: Campana[] = [];
  produccionForm = {producto_id:0,lotes:1};
  promocionForm = {nombre:'',codigo:'',porcentaje:10};
  campanaForm = {nombre:'',canal:'Instagram',presupuesto:0,gastado:0};
  clienteExpandido = 0;
  fecha = new Date().toLocaleDateString('en-CA');

  insumoForm = {id: 0, nombre:'', unidad:'g', minimo:0, cantidad_paquete:1, precio_paquete:0, proveedor_id:0};
  proveedorForm = {id:0, nombre:'', telefono:'', correo:'', notas:''};
  compraProveedorId = 0;
  compraLineas: { insumo_id:number; cantidad:number }[] = [];
  gastoForm = {concepto:'', importe:0};
  usuarioForm = { id:0, nombre:'', correo:'', telefono:'', password:'', rol:'cliente', activo:true };
  editandoUsuario = false;
  incidenciaForm = {detalle:'', prioridad:'normal', insumo_id:0};
  ajustesForm: Record<number,{cantidad:number;motivo:string}> = {};
  verMovimientos=false;
  filtroAvisos: 'todos'|'pendiente'|'en_proceso'|'atendida' = 'todos';
  notasAvisos: Record<number,string> = {};
  verHistorialAviso: Record<number,boolean> = {};
  get avisosFiltrados():Incidencia[] {
    return this.incidencias.filter(i => this.filtroAvisos==='todos' || i.estado===this.filtroAvisos)
      .sort((a,b) => {
        const estado = (v:string) => v === 'pendiente'?0:v==='en_proceso'?1:2;
        const prioridad = (v:string) => v === 'urgente'?0:v==='alta'?1:2;
        return estado(a.estado)-estado(b.estado) || prioridad(a.prioridad)-prioridad(b.prioridad) || b.id-a.id;
      });
  }
  get avisosActivos():number {return this.incidencias.filter(i=>i.estado==='pendiente'||i.estado==='en_proceso').length;}
  get enProceso():number {return this.incidencias.filter(i=>i.estado==='en_proceso').length;}
  iniciarAtencion(i:Incidencia):void {
    if(i.estado!=='pendiente')return;
    void this.ejecutar(()=>this.api.patch(`/incidencias/${i.id}`,{estado:'en_proceso',nota:'Personal asignado al seguimiento'}),
      `Aviso #${i.id}: seguimiento iniciado y guardado en MySQL.`);
  }
  async cerrarAviso(i:Incidencia):Promise<void>{
    const nota=(this.notasAvisos[i.id]||'').trim();
    if(nota.length<10){this.error=`Escribe qué se hizo para atender el aviso #${i.id} (mínimo 10 caracteres).`;return;}
    if(!await this.dialogos.confirmar(`¿Marcar atendido el reporte #${i.id}? Comprueba que la reposición, si aplica, ya se registró en Inventario.`))return;
    void this.ejecutar(async()=>{await this.api.patch(`/incidencias/${i.id}`,{estado:'atendida',nota});delete this.notasAvisos[i.id];},
      `Aviso #${i.id}: atendido con nota y responsable registrado.`);
  }

  get pendientesIncidencias():Incidencia[]{return this.incidencias.filter(i=>i.estado==='pendiente');}
  get historialIncidencias():Incidencia[]{return this.incidencias.filter(i=>i.estado!=='pendiente');}
  async agregarSellosManual(c:ClienteSellos):Promise<void>{
    const f=this.ajustesForm[c.id] || {cantidad:1,motivo:''};
    if(!Number.isInteger(Number(f.cantidad)) || !Number(f.cantidad) || Math.abs(Number(f.cantidad))>50 || f.motivo.trim().length<5){
      this.error='Indica entre -50 y 50 sellos, distinto de cero, y un motivo de al menos cinco caracteres.';return;
    }
    await this.ejecutar(async()=>{
      await this.api.post(`/clientes/${c.id}/sellos/ajustes`,{cantidad:Number(f.cantidad),motivo:f.motivo.trim()});
      this.ajustesForm[c.id]={cantidad:1,motivo:''};
    },'Ajuste de sellos auditado y guardado en MySQL.');
  }
  async editarAjuste(c:ClienteSellos,a:NonNullable<ClienteSellos['ajustes']>[number]):Promise<void>{
    const valor=await this.dialogos.solicitar('Cantidad nueva para este ajuste',String(a.cantidad));
    if(valor===null)return;
    const motivo=await this.dialogos.solicitar('Motivo documentado del cambio',a.motivo);
    if(motivo===null)return;
    const cantidad=Number(valor);
    if(!Number.isInteger(cantidad)||!cantidad||Math.abs(cantidad)>50||motivo.trim().length<5){this.error='Ajuste inválido.';return;}
    void this.ejecutar(()=>this.api.patch(`/clientes/${c.id}/sellos/ajustes/${a.id}`,
      {cantidad,motivo:motivo.trim()}),'El ajuste se editó mediante dos movimientos auditables.');
  }
  async revertirAjuste(c:ClienteSellos,a:NonNullable<ClienteSellos['ajustes']>[number]):Promise<void>{
    if(!await this.dialogos.confirmar('¿Eliminar este ajuste? Se registrará una reversión; el historial seguirá visible.'))return;
    void this.ejecutar(()=>this.api.post(`/clientes/${c.id}/sellos/ajustes/${a.id}/revertir`,{}),
      'Ajuste revertido; no se borró el historial.');
  }
  async eliminarInsumo(i:Insumo):Promise<void>{
    if(!await this.dialogos.confirmar(`¿Eliminar DEFINITIVAMENTE ${i.nombre}? Solo será permitido sin existencias, recetas, compras ni movimientos. Si tiene historial, utiliza Desactivar.`))return;
    void this.ejecutar(()=>this.api.remove(`/insumos/${i.id}?definitivo=1`),'Insumo sin historial eliminado.');
  }

  get titulo(): string {
    return ({ dashboard:'Dashboard', ordenes:'Pedidos', avisos:'Avisos de Cocina', inventario:'Inventario', proveedores:'Proveedores',
      compras:'Compras', produccion:'Producción', clientes:'Clientes', sellos:'Sellos y recompensas', promociones:'Promociones',
      reportes:'Reportes', corte:'Corte de caja', usuarios:'Usuarios y roles' } as Record<Vista,string>)[this.vista];
  }

  get insumosDeProveedor(): Insumo[] {
    return this.insumos.filter(i => i.activo && i.proveedor_id === Number(this.compraProveedorId));
  }
  get insumosEnAlerta(): Insumo[] { return this.insumos.filter(i => i.activo && i.alerta); }
  get importeCompra(): number {
    return this.compraLineas.reduce((s,l)=>s+Number(l.cantidad)*Number(this.insumos.find(i=>i.id===Number(l.insumo_id))?.costo_unitario||0),0);
  }

  ngOnInit(): void {
    this.subscription = this.route.data.subscribe(data => {
      this.vista = (data['vista'] || 'dashboard') as Vista;
      // La ruta antigua permanece como alias por compatibilidad: ya no existe su pantalla independiente.
      if (this.vista === 'ordenes') {
        void this.router.navigateByUrl('/gestion/dashboard');
        return;
      }
      void this.cargar();
    });
  }
  ngOnDestroy(): void { this.subscription?.unsubscribe(); }

  async cargar(): Promise<void> {
    this.cargando = true; this.error = ''; this.aviso = '';
    try {
      switch(this.vista) {
        case 'dashboard':
          if (this.auth.tieneRol('admin','caja')) {
            const desde = `${this.fecha.slice(0, 7)}-01`;
            [this.resumen, this.acumuladoMes] = await Promise.all([
              this.api.get<Resumen>(`/reportes/resumen?fecha=${this.fecha}`),
              this.api.get<IndicadoresMes>(`/bi/resumen?desde=${desde}&hasta=${this.fecha}`)
            ]);
          }
          if (this.auth.tieneRol('admin','almacen')) {
            [this.insumos,this.incidencias] = await Promise.all([this.api.get<Insumo[]>('/insumos'),this.api.get<Incidencia[]>('/incidencias')]);
          }
          if (this.auth.tieneRol('admin')) {
            this.errorPedidos = '';
            try {
              this.pedidos = await this.api.get<Pedido[]>('/pedidos/mios');
            } catch (e) {
              this.pedidos = [];
              this.errorPedidos = this.api.error(e);
            }
          }
          break;
        case 'avisos':
          [this.incidencias,this.insumos]=await Promise.all([this.api.get<Incidencia[]>('/incidencias'),this.api.get<Insumo[]>('/insumos')]);
          break;
        case 'inventario':
          [this.insumos,this.movimientos,this.proveedores,this.incidencias] = await Promise.all([
            this.api.get<Insumo[]>('/insumos'),this.api.get<Movimiento[]>('/movimientos'),
            this.api.get<Proveedor[]>('/proveedores'),this.api.get<Incidencia[]>('/incidencias')
          ]);
          break;
        case 'proveedores': this.proveedores = await this.api.get<Proveedor[]>('/proveedores'); break;
        case 'compras':
          [this.compras,this.insumos,this.proveedores] = await Promise.all([
            this.api.get<Compra[]>('/compras'),this.api.get<Insumo[]>('/insumos'),this.api.get<Proveedor[]>('/proveedores')
          ]);break;
        case 'usuarios': this.usuarios = await this.api.get<Usuario[]>('/usuarios');break;
        case 'reportes': case 'corte': this.resumen = await this.api.get<Resumen>(`/reportes/resumen?fecha=${this.fecha}`);break;
        case 'produccion': {
          const datos = await this.api.get<ProduccionAPI>('/produccion');
          this.lotes = datos.productos;
          this.producciones = datos.historial;
          if (!this.produccionForm.producto_id && this.lotes.length) this.produccionForm.producto_id = this.lotes[0].producto_id;
          break;
        }
        case 'clientes': case 'sellos': this.clientes = await this.api.get<ClienteSellos[]>('/clientes'); break;
        case 'promociones': {
          [this.promociones, this.campanas] = await Promise.all([
            this.api.get<Promocion[]>('/promociones'),this.api.get<Campana[]>('/campanas')]);
          break;
        }
        default: break;
      }
    } catch (error) { this.error = this.api.error(error); }
    finally { this.cargando = false; this.cdr.markForCheck(); }
  }

  private async ejecutar(accion: () => Promise<unknown>, exito: string): Promise<void> {
    if(this.guardando) return;
    this.error = ''; this.aviso = ''; this.guardando = true;
    try { await accion(); await this.cargar(); this.aviso = exito; }
    catch(error) { this.error = this.api.error(error); }
    finally { this.guardando = false; this.cdr.markForCheck(); }
  }

  nuevoInsumo(): void { this.insumoForm = {id:0,nombre:'',unidad:'g',minimo:0,cantidad_paquete:1,precio_paquete:0,proveedor_id:0}; }
  editarInsumo(i: Insumo): void {
    this.insumoForm = { id:i.id,nombre:i.nombre,unidad:i.unidad,minimo:i.minimo,cantidad_paquete:i.cantidad_paquete,
      precio_paquete:i.precio_paquete,proveedor_id:i.proveedor_id || 0 };
  }
  guardarInsumo(): void {
    const f = this.insumoForm;
    if(!f.nombre.trim() || !f.unidad.trim() || Number(f.cantidad_paquete)<=0 || Number(f.minimo)<0 || Number(f.precio_paquete)<0) {
      this.error='Revisa nombre, unidad y cantidades del insumo.';return;
    }
    const datos = {...f,proveedor_id: f.proveedor_id || null};
    void this.ejecutar(()=>f.id ? this.api.put(`/insumos/${f.id}`,datos) : this.api.post('/insumos',datos), 'Insumo guardado en MySQL.');
  }
  async desactivarInsumo(i:Insumo):Promise<void>{
    if(!await this.dialogos.confirmar(`¿Desactivar ${i.nombre}? Sus movimientos anteriores se conservarán.`))return;
    void this.ejecutar(()=>this.api.remove(`/insumos/${i.id}`),'Insumo desactivado.');
  }

  nuevoProveedor():void {this.proveedorForm={id:0,nombre:'',telefono:'',correo:'',notas:''};}
  editarProveedor(p:Proveedor):void {this.proveedorForm={id:p.id,nombre:p.nombre,telefono:p.telefono,correo:p.correo,notas:p.notas};}
  guardarProveedor():void {
    const f=this.proveedorForm;
    if(!f.nombre.trim()){this.error='Escribe el nombre del proveedor.';return;}
    void this.ejecutar(async()=>{
      if(f.id) await this.api.put(`/proveedores/${f.id}`,{...f});
      else await this.api.post('/proveedores',{...f});
      this.nuevoProveedor();
    }, 'Proveedor guardado. El formulario quedó limpio.');
  }
  async desactivarProveedor(p:Proveedor):Promise<void>{
    if(!await this.dialogos.confirmar(`¿Desactivar ${p.nombre}?`))return;
    void this.ejecutar(()=>this.api.remove(`/proveedores/${p.id}`),'Proveedor desactivado.');
  }
  agregarLineaCompra():void {
    const i=this.insumosDeProveedor.find(x=>!this.compraLineas.some(l=>Number(l.insumo_id)===x.id));
    if(i)this.compraLineas=[...this.compraLineas,{insumo_id:i.id,cantidad:1}];
  }
  eliminarLineaCompra(i:number):void {this.compraLineas=this.compraLineas.filter((_,j)=>i!==j);}
  crearCompra():void {
    if(!this.compraProveedorId || !this.compraLineas.length || this.compraLineas.some(l=>!l.insumo_id || !Number.isFinite(Number(l.cantidad)) || Number(l.cantidad)<=0) || new Set(this.compraLineas.map(l=>Number(l.insumo_id))).size!==this.compraLineas.length){
      this.error='Selecciona un proveedor y agrega insumos con cantidades válidas.';return;
    }
    const d={proveedor_id:Number(this.compraProveedorId),items:this.compraLineas.map(l=>({insumo_id:Number(l.insumo_id),cantidad:Number(l.cantidad)}))};
    void this.ejecutar(async()=>{await this.api.post('/compras',d);this.compraLineas=[];},'Orden de compra creada. No aumenta existencias hasta recibirla.');
  }
  async recibirCompra(c:Compra):Promise<void>{
    if(!await this.dialogos.confirmar(`¿Marcar compra #${c.id} como recibida? Se registrará la entrada al inventario.`))return;
    void this.ejecutar(()=>this.api.patch(`/compras/${c.id}/recibir`),'Compra recibida y existencias actualizadas.');
  }
  async cancelarOrden(p:Pedido):Promise<void>{
    if (!this.auth.tieneRol('admin') || p.estado!=='Nuevo') return;
    const motivo=await this.dialogos.solicitar(`Motivo para cancelar ${p.folio}`, 'Cancelación autorizada desde Administración.');
    if(motivo===null || motivo.trim().length<5){this.error='Escribe un motivo válido.';return;}
    if(!await this.dialogos.confirmar('¿Cancelar el pedido antes de preparar? CAFORIA ajustará existencias, promociones y sellos de pagos académicos.'))return;
    void this.ejecutar(()=>this.api.post(`/pedidos/${p.id}/cancelar`,{motivo:motivo.trim()}),
      'Pedido cancelado; registros reconciliados en MySQL.');
  }
  guardarGasto():void {
    if(!this.gastoForm.concepto.trim()||Number(this.gastoForm.importe)<=0){this.error='Escribe concepto e importe positivo.';return;}
    void this.ejecutar(async()=>{await this.api.post('/reportes/gastos',this.gastoForm);this.gastoForm={concepto:'',importe:0};},'Gasto registrado.');
  }
  async cerrarCorte():Promise<void>{
    if(!this.resumen || this.resumen.corte || !await this.dialogos.confirmar(`¿Registrar el corte de ${this.fecha}? Esta acción no se puede repetir.`))return;
    void this.ejecutar(()=>this.api.post('/reportes/corte',{fecha:this.fecha}),'Corte registrado.');
  }
  nuevoUsuario():void {
    this.usuarioForm={id:0,nombre:'',correo:'',telefono:'',password:'',rol:'cliente',activo:true};
    this.editandoUsuario=false;
  }
  editarUsuario(u:Usuario):void {
    this.usuarioForm={id:u.id,nombre:u.nombre,correo:u.correo,telefono:u.telefono||'',
                      password:'',rol:u.rol,activo:u.activo};
    this.editandoUsuario=true;
    this.aviso='Estás editando la cuenta de '+u.nombre+'. La contraseña solo cambia si escribes una nueva.';
    this.error='';
  }
  guardarUsuario():void {
    const f=this.usuarioForm;
    if(!f.nombre.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.correo.trim())) {
      this.error='Nombre y correo válido son obligatorios.';return;
    }
    if(f.telefono && !/^[0-9]{10}$/.test(f.telefono.replace(/\D/g,''))){
      this.error='El teléfono debe tener diez dígitos.';return;
    }
    if((!f.id || !!f.password) &&
       (f.password.length<10 || !/[A-Za-zÀ-ÿ]/.test(f.password) || !/\d/.test(f.password))) {
      this.error='La contraseña debe tener al menos 10 caracteres, letras y números.';return;
    }
    const data={nombre:f.nombre.trim(),correo:f.correo.trim().toLowerCase(),
                telefono:f.telefono.replace(/\D/g,''),password:f.password,rol:f.rol,activo:f.activo};
    void this.ejecutar(async()=>{
      if(f.id) await this.api.patch(`/usuarios/${f.id}`,data);
      else await this.api.post('/usuarios',data);
      this.nuevoUsuario();
    },f.id?'Usuario actualizado correctamente.':'Usuario registrado en MySQL.');
  }
  actualizarUsuario(u:Usuario):void {
    void this.ejecutar(()=>this.api.patch(`/usuarios/${u.id}`,{rol:u.rol,activo:u.activo}),
      'Rol y estado actualizados.');
  }
  async eliminarUsuario(u:Usuario):Promise<void>{
    if(!await this.dialogos.confirmar(`¿Eliminar definitivamente a ${u.nombre}? Solo se permitirá si no tiene operaciones históricas. Si tiene pedidos, utiliza Desactivar.`))return;
    void this.ejecutar(async()=>{
      await this.api.remove(`/usuarios/${u.id}`);
      if(this.usuarioForm.id===u.id) this.nuevoUsuario();
    },'Usuario sin registros asociados eliminado.');
  }


  async producir():Promise<void>{
    const f = this.produccionForm;
    if (!f.producto_id || !Number.isInteger(Number(f.lotes)) || Number(f.lotes)<1 || Number(f.lotes)>25) {
      this.error = 'Selecciona un postre y de 1 a 25 lotes.'; return;
    }
    if (!await this.dialogos.confirmar('La producción descontará insumos y sumará porciones terminadas. ¿Continuar?')) return;
    void this.ejecutar(()=>this.api.post('/produccion',{producto_id:Number(f.producto_id),lotes:Number(f.lotes)}),
      'Producción registrada en MySQL. Insumos descontados y porciones agregadas.');
  }
  guardarPromocion():void {
    const f=this.promocionForm;
    if(!f.nombre.trim() || !/^[A-Z0-9]{3,16}$/.test(f.codigo.trim().toUpperCase()) ||
       !Number.isInteger(Number(f.porcentaje)) || Number(f.porcentaje)<1 || Number(f.porcentaje)>40) {
      this.error='Escribe nombre, código de 3-16 letras/números y descuento entero de 1-40 %.';return;
    }
    void this.ejecutar(async()=>{
      await this.api.post('/promociones', {...f,codigo:f.codigo.toUpperCase()});
      this.promocionForm={nombre:'',codigo:'',porcentaje:10};
    }, 'Cupón guardado en MySQL.');
  }
  async editarPromocion(p:Promocion):Promise<void>{
    const nombre = await this.dialogos.solicitar('Nombre del cupón',p.nombre);
    if (nombre === null) return;
    const porcentaje = await this.dialogos.solicitar('Descuento entero entre 1 y 40 %',String(p.porcentaje));
    if (porcentaje === null) return;
    const pct=Number(porcentaje);
    if(!nombre.trim() || !Number.isInteger(pct) || pct<1 || pct>40){ this.error='Datos inválidos.';return; }
    void this.ejecutar(()=>this.api.patch(`/promociones/${p.id}`,{nombre:nombre.trim(),porcentaje:pct}),
      'Promoción actualizada en MySQL.');
  }
  alternarPromocion(p:Promocion):void {
    void this.ejecutar(()=>this.api.patch(`/promociones/${p.id}`,{activo:!p.activo}),
      p.activo?'Cupón desactivado.':'Cupón activado.');
  }
  guardarCampana():void {
    const f=this.campanaForm;
    if(!f.nombre.trim() || Number(f.presupuesto)<0 || Number(f.gastado)<0){this.error='Datos de campaña incorrectos.';return;}
    void this.ejecutar(async()=>{
      await this.api.post('/campanas',f);
      this.campanaForm={nombre:'',canal:'Instagram',presupuesto:0,gastado:0};
    },'Campaña registrada en MySQL.');
  }
  async editarCampana(c:Campana):Promise<void>{
    const gasto=await this.dialogos.solicitar(`Gasto actual de ${c.nombre} (MXN)`,String(c.gastado));
    if(gasto===null) return;
    const amount=Number(gasto);
    if(!Number.isFinite(amount)||amount<0){this.error='Importe incorrecto.';return;}
    void this.ejecutar(()=>this.api.patch(`/campanas/${c.id}`,{gastado:amount}),
      'Gasto de campaña actualizado.');
  }
  alternarCampana(c:Campana):void {
    void this.ejecutar(()=>this.api.patch(`/campanas/${c.id}`,{activo:!c.activo}),
      'Estado de la campaña actualizado.');
  }

  registrarIncidencia():void {
    if(!this.incidenciaForm.detalle.trim()){this.error='Describe la incidencia.';return;}
    const f=this.incidenciaForm;
    void this.ejecutar(async()=>{await this.api.post('/incidencias',{detalle:f.detalle,prioridad:f.prioridad,insumo_id:f.insumo_id||null});this.incidenciaForm={detalle:'',prioridad:'normal',insumo_id:0};},'Incidencia registrada.');
  }
  atenderIncidencia(i:Incidencia):void {
    this.cerrarAviso(i);
  }
}
