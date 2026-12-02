import { ChangeDetectorRef, Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { API_BASE, ApiService, AuthService } from '../../../core/api.service';

interface ProductoMenu {
  id: number;
  nombre: string;
  categoria: string;
  descripcion: string;
  imagen: string;
  precio: number;
  activo?: boolean;
}

interface LineaCarrito {
  producto: ProductoMenu;
  cantidad: number;
}

interface CarritoGuardado {
  id: number;
  cantidad: number;
}

interface EstadoAPI {
  ok: boolean;
  modo_pruebas: boolean;
  pagos_academicos_habilitados?: boolean;
}

interface PedidoCreado {
  id: number;
  folio?: string;
  estado?: string;
  estado_pago?: string;
  metodo_pago?: string;
  referencia_pago?: string;
  qr?: string;
  codigo_recoleccion?: string;
  nombre_recoge?: string;
  correo_contacto?: string;
  telefono_contacto?: string;
  minutos?: number;
  total?: number;
}

type MetodoDigital = 'Mercado Pago' | 'Google Pay' | 'Apple Pay' | 'Tarjeta digital' | 'Transferencia SPEI';
interface OpcionPago { id: MetodoDigital; icono: string; descripcion: string; }

@Component({
  selector: 'app-inicio',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './inicio.html',
  styleUrl: './inicio.css'
})
export class Inicio implements OnInit {
  readonly auth = inject(AuthService);
  private readonly api = inject(ApiService);
  private readonly router = inject(Router);
  private readonly cdr = inject(ChangeDetectorRef);
  readonly vistaCarrito = this.router.url.split('?')[0] === '/carrito';

  private readonly CLAVE_CARRITO = 'caforia_carrito';
  private readonly MAX_UNIDADES_PRODUCTO = 20; // Límite del carrito V13.
  private readonly MAX_UNIDADES_PEDIDO = 60; // Límite del backend actual.
  private readonly carritoEstado = signal<LineaCarrito[]>([]);

  productos: ProductoMenu[] = [];
  cantidadesPorProducto:Record<number,number> = {};
  categoria = 'Todos';
  error = '';
  mensaje = '';
  cargando = true;
  enviando = false;
  moduloPagosActivo = false;
  metodoPago: MetodoDigital = 'Mercado Pago';
  referenciaTransferencia = '';
  // Tarjeta ficticia solo en memoria del componente; no se envía a la API ni se guarda.
  numeroTarjetaDemo = '';
  nombreTarjetaDemo = '';
  vencimientoTarjetaDemo = '';
  codigoTarjetaDemo = '';
  private readonly tarjetaFicticia = '4242424242424242';
  get esTarjetaDemo(): boolean { return this.metodoPago === 'Tarjeta digital'; }
  get ultimosCuatroDemo(): string { return this.numeroTarjetaDemo.replace(/\D/g, '').slice(-4); }

  usarTarjetaDemo(): void {
    this.numeroTarjetaDemo = '4242 4242 4242 4242';
    this.nombreTarjetaDemo = 'CLIENTE CAFORIA';
    this.vencimientoTarjetaDemo = '12/30';
    this.codigoTarjetaDemo = '123';
    this.errorCheckout = '';
  }

  private limpiarTarjetaDemo(): void {
    this.numeroTarjetaDemo = '';
    this.nombreTarjetaDemo = '';
    this.vencimientoTarjetaDemo = '';
    this.codigoTarjetaDemo = '';
  }

  private tarjetaDemoValida(): boolean {
    return this.numeroTarjetaDemo.replace(/\D/g, '') === this.tarjetaFicticia
      && this.nombreTarjetaDemo.trim().length >= 2
      && this.vencimientoTarjetaDemo.trim() === '12/30'
      && this.codigoTarjetaDemo === '123';
  }
  confirmacion: PedidoCreado | null = null;
  readonly opcionesPago: OpcionPago[] = [
    { id: 'Mercado Pago', icono: '💙', descripcion: 'Billetera digital' },
    { id: 'Google Pay', icono: '🌐', descripcion: 'Pago desde tu cuenta' },
    { id: 'Apple Pay', icono: '🍎', descripcion: 'Pago desde tu dispositivo' },
    { id: 'Tarjeta digital', icono: '💳', descripcion: 'Tarjeta de débito o crédito' }
  ];
  checkoutAbierto = false;
  nombreRecoge = '';
  correoContacto = '';
  telefonoContacto = '';
  aceptaCondiciones = false;
  notaCocina = '';
  minutosRecogida = 30;
  errorCheckout = '';
  codigoPromocion = '';
  promocionAplicada: { codigo: string; porcentaje: number } | null = null;
  canjearSellos = false;
  saldoSellos = 0;
  avisoSellos = '';
  consultandoPromocion = false;
  avisoPromocion = '';

  // Se conserva el nombre "carrito" que utiliza el inicio.html actual.
  // Leer la señal a través del getter conecta la plantilla con sus cambios.
  get carrito(): LineaCarrito[] {
    return this.carritoEstado();
  }

  ngOnInit(): void {
    void this.cargarMenu();
  }

  async cargarMenu(): Promise<void> {
    this.cargando = true;
    this.error = '';

    try {
      const productos = await this.api.get<ProductoMenu[]>('/productos');
      if (!Array.isArray(productos)) {
        throw new Error('La API de productos no devolvió una lista.');
      }

      this.productos = productos.filter(p => p && p.activo !== false);
      this.restaurarCarrito();
    } catch (error) {
      this.productos = [];
      this.error = this.mensajeError(error, 'No se pudo cargar el menú desde Flask.');
    }

    // Si el servidor de pagos no responde, el catálogo debe seguir visible.
    try {
      const estado = await this.api.get<EstadoAPI>('/health');
      this.moduloPagosActivo = estado.pagos_academicos_habilitados === true;
    } catch {
      this.moduloPagosActivo = false;
    } finally {
      this.cargando = false;
      this.cdr.markForCheck();
    }
  }

  private mensajeError(error: unknown, respaldo: string): string {
    if (error && typeof error === 'object' && 'status' in error) {
      return this.api.error(error);
    }
    return error instanceof Error ? error.message : respaldo;
  }

  imagenProducto(ruta: string): string {
    if (!ruta) return '/imagenes/logo.png';
    return ruta.startsWith('/uploads/') ? `${API_BASE}${ruta}` : ruta;
  }

  get categorias(): string[] {
    return ['Todos', ...new Set(this.productos.map(p => p.categoria))];
  }

  get filtrados(): ProductoMenu[] {
    return this.categoria === 'Todos'
      ? this.productos
      : this.productos.filter(p => p.categoria === this.categoria);
  }

  get cantidad(): number {
    return this.carrito.reduce((total, item) => total + item.cantidad, 0);
  }

  get total(): number {
    return this.carrito.reduce(
      (total, item) => total + item.cantidad * Number(item.producto.precio),
      0
    );
  }

  get descuentoPromocion(): number {
    return this.promocionAplicada
      ? Math.round(this.total * this.promocionAplicada.porcentaje) / 100 : 0;
  }

  get precioBebidaElegible(): number {
    const precios = this.carrito.filter(item =>
      ['Café', 'Matcha', 'Malteadas'].includes(item.producto.categoria))
      .map(item => Number(item.producto.precio));
    return precios.length ? Math.min(...precios) : 0;
  }

  get descuentoSellos(): number {
    return this.canjearSellos && this.saldoSellos >= 9 && !this.promocionAplicada
      ? Math.min(this.total, this.precioBebidaElegible) : 0;
  }

  get totalEstimado(): number {
    return Math.max(0, Math.round((this.total - this.descuentoPromocion - this.descuentoSellos) * 100) / 100);
  }

  async aplicarCupon(): Promise<void> {
    if (this.consultandoPromocion || this.enviando) return;
    const codigo = this.codigoPromocion.trim().toUpperCase();
    this.avisoPromocion = '';
    if (!codigo) { this.promocionAplicada = null; return; }
    if (this.canjearSellos) {
      this.avisoPromocion = 'No puedes combinar cupones con el canje de sellos.';
      return;
    }
    this.consultandoPromocion = true;
    try {
      const p = await this.api.get<{codigo:string; porcentaje:number}>(`/promociones/validar/${encodeURIComponent(codigo)}`);
      this.promocionAplicada = {codigo:p.codigo, porcentaje:p.porcentaje};
      this.codigoPromocion = p.codigo;
      this.avisoPromocion = `Cupón ${p.codigo} aplicado: ${p.porcentaje}% de descuento.`;
    } catch (error) {
      this.promocionAplicada = null;
      this.avisoPromocion = this.api.error(error);
    } finally {
      this.consultandoPromocion = false;
      this.cdr.markForCheck();
    }
  }

  quitarCupon(): void {
    this.promocionAplicada = null;
    this.codigoPromocion = '';
    this.avisoPromocion = '';
  }

  alternarCanje(): void {
    if (this.canjearSellos && this.promocionAplicada) this.quitarCupon();
    this.cdr.markForCheck();
  }


  get destinoPanel(): string {
    const rol = this.auth.usuario()?.rol;
    if (rol === 'cliente') return '/pedidos';
    if (rol === 'cocina') return '/cocina';
    return '/gestion';
  }

  // Todos los cambios usan una lista NUEVA para actualizar Angular
  // incluso cuando la aplicación utiliza detección de cambios zoneless.
  private asignarCarrito(nuevasLineas: LineaCarrito[]): void {
    this.carritoEstado.set(nuevasLineas);
    this.guardarCarrito();
    this.cdr.markForCheck();
  }

  private guardarCarrito(): void {
    try {
      if (typeof sessionStorage === 'undefined') return;
      const guardado: CarritoGuardado[] = this.carrito.map(item => ({
        id: item.producto.id,
        cantidad: item.cantidad
      }));
      sessionStorage.setItem(this.CLAVE_CARRITO, JSON.stringify(guardado));
    } catch {
      // El carrito sigue funcionando si el navegador bloquea el almacenamiento.
    }
  }

  private restaurarCarrito(): void {
    try {
      if (typeof sessionStorage === 'undefined') return;
      const contenido = sessionStorage.getItem(this.CLAVE_CARRITO);
      if (!contenido) return;

      const guardado: unknown = JSON.parse(contenido);
      if (!Array.isArray(guardado)) return;

      const recuperados: LineaCarrito[] = [];
      let unidades = 0;

      for (const fila of guardado) {
        if (!fila || typeof fila !== 'object') continue;
        const id = Number((fila as CarritoGuardado).id);
        const cantidad = Number((fila as CarritoGuardado).cantidad);
        const producto = this.productos.find(p => p.id === id);

        if (!producto || !Number.isInteger(cantidad) || cantidad < 1) continue;
        if (recuperados.some(item => item.producto.id === id)) continue;

        const cantidadSegura = Math.min(
          cantidad,
          this.MAX_UNIDADES_PRODUCTO,
          this.MAX_UNIDADES_PEDIDO - unidades
        );
        if (cantidadSegura <= 0) break;

        recuperados.push({ producto, cantidad: cantidadSegura });
        unidades += cantidadSegura;
      }

      this.asignarCarrito(recuperados);
    } catch {
      // No se detiene la carga de productos ante datos locales defectuosos.
    }
  }

  agregar(producto: ProductoMenu, cantidadSolicitada: number = 1): void {
    const unidades=Number(cantidadSolicitada);
    if(!Number.isInteger(unidades)||unidades<1||unidades>this.MAX_UNIDADES_PRODUCTO){
      this.error='Escribe una cantidad entera entre 1 y 20.';this.cdr.markForCheck();return;
    }
    const actual=this.carrito;
    const existente=actual.find(item=>item.producto.id===producto.id);
    if((existente?.cantidad||0)+unidades>this.MAX_UNIDADES_PRODUCTO||this.cantidad+unidades>this.MAX_UNIDADES_PEDIDO){
      this.error='No puedes superar 20 unidades por producto ni 60 unidades por pedido.';
      this.cdr.markForCheck();return;
    }
    const nuevoCarrito=existente
      ? actual.map(item=>item.producto.id===producto.id?{...item,cantidad:item.cantidad+unidades}:item)
      : [...actual,{producto,cantidad:unidades}];
    this.asignarCarrito(nuevoCarrito);
    this.error='';this.mensaje=`${unidades} × ${producto.nombre} agregados al carrito.`;
    this.cdr.markForCheck();
  }

  establecerCantidad(producto:ProductoMenu, cantidadTexto:string|number, campo?:HTMLInputElement):void {
    const nueva=Number(cantidadTexto);
    const anterior=this.carrito.find(l=>l.producto.id===producto.id);
    if(!anterior)return;
    if(!Number.isInteger(nueva)||nueva<1||nueva>this.MAX_UNIDADES_PRODUCTO||
       this.cantidad-anterior.cantidad+nueva>this.MAX_UNIDADES_PEDIDO){
      this.error='Cantidad inválida: entre 1 y 20 unidades por producto, máximo 60 por pedido.';
      // Reemitir la señal provoca que el campo muestre la cantidad válida anterior.
      if(campo)campo.value=String(anterior.cantidad);
      this.carritoEstado.set([...this.carrito]);this.cdr.markForCheck();return;
    }
    this.asignarCarrito(this.carrito.map(l=>l.producto.id===producto.id?{...l,cantidad:nueva}:l));
    this.error='';this.mensaje='Cantidad actualizada.';this.cdr.markForCheck();
  }

  cambiar(producto: ProductoMenu, diferencia: number): void {
    const actual = this.carrito;
    const linea = actual.find(item => item.producto.id === producto.id);
    if (!linea || !Number.isInteger(diferencia) || diferencia === 0) return;

    const siguiente = linea.cantidad + diferencia;

    if (siguiente > this.MAX_UNIDADES_PRODUCTO) {
      this.error = 'Puedes pedir como máximo 20 unidades del mismo producto.';
      this.cdr.markForCheck();
      return;
    }

    if (this.cantidad + diferencia > this.MAX_UNIDADES_PEDIDO) {
      this.error = 'Puedes pedir como máximo 60 unidades por pedido.';
      this.cdr.markForCheck();
      return;
    }

    const nuevoCarrito = siguiente <= 0
      ? actual.filter(item => item.producto.id !== producto.id)
      : actual.map(item => item.producto.id === producto.id
          ? { ...item, cantidad: siguiente }
          : item);

    this.asignarCarrito(nuevoCarrito);
    this.error = '';
    this.mensaje = '';
    this.cdr.markForCheck();
  }

  // Quita todas las unidades de este producto del carrito sin afectar otros artículos.
  eliminarDelCarrito(producto: ProductoMenu): void {
    const estaba = this.carrito.some(item => item.producto.id === producto.id);
    if (!estaba || this.enviando || this.checkoutAbierto) return;
    this.asignarCarrito(this.carrito.filter(item => item.producto.id !== producto.id));
    // No se puede canjear una bebida si el carrito ya no contiene bebidas elegibles.
    if (this.canjearSellos && this.precioBebidaElegible <= 0) {
      this.canjearSellos = false;
    }
    if (!this.carrito.length) this.quitarCupon();
    this.error = '';
    this.mensaje = `${producto.nombre} eliminado del carrito.`;
    this.cdr.markForCheck();
  }

  private vaciarCarrito(): void {
    this.asignarCarrito([]);
  }

  async abrirCheckout(): Promise<void> {
    if (!this.carrito.length || this.enviando) return;
    if (!this.vistaCarrito) { await this.router.navigateByUrl('/carrito'); return; }
    if (!this.auth.usuario()) {
      await this.router.navigateByUrl('/acceso');
      return;
    }
    if (this.auth.usuario()?.rol !== 'cliente') {
      this.error = 'Debes utilizar una cuenta de cliente para comprar.';
      this.cdr.markForCheck();
      return;
    }
    if (!this.moduloPagosActivo) {
      this.error = 'El módulo de pagos no está habilitado en CAFORIA.';
      this.cdr.markForCheck();
      return;
    }
    this.nombreRecoge = this.auth.usuario()?.nombre || '';
    this.correoContacto = this.auth.usuario()?.correo || '';
    this.telefonoContacto = '';
    this.aceptaCondiciones = false;
    this.notaCocina = '';
    this.minutosRecogida = 30;
    this.metodoPago = 'Mercado Pago';
    this.limpiarTarjetaDemo();
    this.referenciaTransferencia = '';
    this.confirmacion = null;
    this.errorCheckout = '';
    this.canjearSellos = false;
    this.saldoSellos = 0;
    this.avisoSellos = '';
    if (this.auth.usuario()?.rol === 'cliente') {
      try {
        const info = await this.api.get<{sellos:number}>('/sellos/mios');
        this.saldoSellos = Number(info.sellos || 0);
      } catch {
        this.saldoSellos = 0;
        this.avisoSellos = 'No se pudo consultar tu saldo de sellos. Puedes continuar sin canjear y revisar tus sellos en Mi cuenta.';
      }
    }
    this.checkoutAbierto = true;
    if (typeof window !== 'undefined') window.scrollTo(0, 0);
    void this.api.post('/bi/evento',{tipo:'checkout',visitante:this.idSesionAnonimo(),canal:'directo'}).catch(()=>{});
    this.cdr.markForCheck();
  }

  private idSesionAnonimo():string {
    try { return sessionStorage.getItem('caforia_anonimo') || crypto.randomUUID(); }
    catch { return '00000000-0000-4000-8000-000000000000'; }
  }

  seleccionarMetodo(metodo: MetodoDigital): void {
    if (this.enviando || !this.opcionesPago.some(opcion => opcion.id === metodo)) return;
    this.metodoPago = metodo;
    // No mantener información del formulario al seleccionar otro método.
    this.limpiarTarjetaDemo();
    this.errorCheckout = '';
    this.cdr.markForCheck();
  }

  cerrarCheckout(): void {
    if (this.enviando) return;
    this.checkoutAbierto = false;
    this.limpiarTarjetaDemo();
    this.errorCheckout = '';
    if (typeof window !== 'undefined') window.scrollTo(0, 0);
    this.cdr.markForCheck();
  }

  get esTransferencia(): boolean {
    return this.metodoPago === 'Transferencia SPEI';
  }

  async irAMisPedidos(): Promise<void> {
    this.checkoutAbierto = false;
    await this.router.navigateByUrl('/pedidos');
  }

  async realizarPedido(): Promise<void> {
    if (!this.checkoutAbierto || !this.carrito.length || this.enviando || this.confirmacion) return;
    if (!this.auth.usuario() || this.auth.usuario()?.rol !== 'cliente') {
      this.errorCheckout = 'Inicia sesión como cliente para continuar.';
      this.cdr.markForCheck();
      return;
    }
    if (!this.moduloPagosActivo) {
      this.errorCheckout = 'No es posible procesar el pedido en este momento.';
      this.cdr.markForCheck();
      return;
    }
    if (this.nombreRecoge.trim().length < 2 || this.nombreRecoge.trim().length > 70) {
      this.errorCheckout = 'Escribe el nombre de quien recogerá (2 a 70 caracteres).';
      this.cdr.markForCheck();
      return;
    }
    if (this.notaCocina.trim().length > 180) {
      this.errorCheckout = 'Las instrucciones para Cocina no deben superar 180 caracteres.';
      this.cdr.markForCheck();
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(this.correoContacto.trim()) || this.correoContacto.length > 190) {
      this.errorCheckout = 'Escribe un correo electrónico de contacto válido.';
      this.cdr.markForCheck();
      return;
    }
    const telefonoLimpio = this.telefonoContacto.replace(/[^0-9]/g, '');
    if (!/^[0-9]{10}$/.test(telefonoLimpio)) {
      this.errorCheckout = 'Escribe un teléfono de contacto de 10 dígitos.';
      this.cdr.markForCheck();
      return;
    }
    if (this.canjearSellos && (this.saldoSellos < 9 || !this.precioBebidaElegible || this.promocionAplicada)) {
      this.errorCheckout = 'El canje requiere nueve sellos, una bebida elegible y ningún cupón.';
      this.cdr.markForCheck(); return;
    }
    if (this.esTarjetaDemo && !this.tarjetaDemoValida()) {
      this.errorCheckout = 'Para Tarjeta digital usa únicamente la tarjeta ficticia del botón «Rellenar con datos ficticios». No ingreses tarjetas reales.';
      this.cdr.markForCheck();
      return;
    }
    if (!this.aceptaCondiciones) {
      this.errorCheckout = 'Confirma tus datos y acepta las condiciones para realizar el pedido.';
      this.cdr.markForCheck();
      return;
    }
    if (this.esTransferencia && !/^[a-z0-9_-]{6,60}$/i.test(this.referenciaTransferencia.trim())) {
      this.errorCheckout = 'Indica una referencia de transferencia de 6 a 60 caracteres.';
      this.cdr.markForCheck();
      return;
    }
    this.enviando = true;
    this.errorCheckout = '';
    this.cdr.markForCheck();
    let pedidoNuevo: PedidoCreado | null = null;
    try {
      pedidoNuevo = await this.api.post<PedidoCreado>('/pedidos', {
        items: this.carrito.map(item => ({
          producto_id: item.producto.id,
          cantidad: item.cantidad
        })),
        nombre_recoge: this.nombreRecoge.trim(),
        correo_contacto: this.correoContacto.trim().toLowerCase(),
        telefono_contacto: telefonoLimpio,
        acepta_condiciones: this.aceptaCondiciones,
        nota_cocina: this.notaCocina.trim(),
        minutos: this.minutosRecogida,
        codigo_promocion: this.promocionAplicada?.codigo || '',
        canjear_sellos: this.canjearSellos
      });
      const ruta = this.esTransferencia
        ? `/pedidos/${pedidoNuevo.id}/registrar-transferencia`
        : `/pedidos/${pedidoNuevo.id}/confirmar-pago-digital`;
      const datos = this.esTransferencia
        ? { referencia: this.referenciaTransferencia.trim() }
        : { metodo: this.metodoPago };
      const confirmado = await this.api.post<PedidoCreado>(ruta, datos);
      this.confirmacion = confirmado;
      this.limpiarTarjetaDemo();
      this.vaciarCarrito();
      this.quitarCupon();
      this.canjearSellos = false;
      this.error = '';
    } catch (error) {
      const mensaje = this.mensajeError(error, 'No fue posible finalizar el pedido.');
      this.errorCheckout = pedidoNuevo
        ? `Se generó el pedido ${pedidoNuevo.folio || '#' + pedidoNuevo.id}, pero no pudo completarse: ${mensaje}. No vuelvas a cobrarlo; consulta Mis pedidos.`
        : mensaje;
    } finally {
      this.enviando = false;
      this.cdr.markForCheck();
    }
  }

  cerrarSesion(): void {
    this.limpiarTarjetaDemo();
    this.auth.salir();
    this.vaciarCarrito(); // En V13, cerrar sesión también limpia el carrito.
    this.mensaje = 'Sesión cerrada correctamente.';
    this.cdr.markForCheck();
  }
}
