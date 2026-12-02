import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { API_BASE, ApiService, AuthService } from '../../core/api.service';
import { DialogoService } from '../../core/dialogo.service';
import { CaforiaDialogoComponent } from '../../core/dialogo.component';

interface Ingrediente {
  id: number;
  nombre: string;
  unidad: string;
  costo_unitario: number;
  activo: boolean;
}

interface LineaReceta {
  insumo_id: number;
  cantidad: number;
}

interface Producto {
  id: number;
  nombre: string;
  categoria: string;
  descripcion: string;
  imagen: string;
  precio: number;
  costo: number;
  ganancia_pct: number;
  tipo: 'directo'|'lote';
  rendimiento_lote: number;
  stock_terminado?: number;
  activo: boolean;
  receta: LineaReceta[];
}

interface FormularioProducto {
  nombre: string;
  categoria: string;
  descripcion: string;
  ganancia_pct: number;
  rendimiento_lote: number;
}

@Component({
  selector: 'app-gestion',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, CaforiaDialogoComponent],
  templateUrl: './gestion.html'
})
export class Gestion implements OnInit {
  readonly auth = inject(AuthService);
  private readonly api = inject(ApiService);
  readonly dialogos = inject(DialogoService);
  private readonly cdr = inject(ChangeDetectorRef);
  private readonly router = inject(Router);

  productos: Producto[] = [];
  filtroEstado: 'todos'|'activos'|'inactivos' = 'todos';
  get gruposProductos():{titulo:string;items:Producto[];tipo:'activos'|'inactivos'}[]{
    const grupos: {titulo:string;items:Producto[];tipo:'activos'|'inactivos'}[] = [
      {titulo:'Productos activos',tipo:'activos',items:this.productos.filter(p=>p.activo)},
      {titulo:'Productos inactivos',tipo:'inactivos',items:this.productos.filter(p=>!p.activo)}
    ];
    return grupos.filter(g=>this.filtroEstado==='todos'||g.tipo===this.filtroEstado);
  }

  insumos: Ingrediente[] = [];
  cargando = false;
  guardando = false;
  error = '';
  aviso = '';
  mostrarEditor = false;
  productoId: number | null = null;
  productoOriginal: Producto | null = null;
  formulario: FormularioProducto = this.formularioVacio();
  receta: LineaReceta[] = [];
  imagen: File | null = null;
  busquedaReceta = '';
  get modoRecetas():boolean { return this.router.url.startsWith('/gestion/recetas'); }
  get filtradasRecetas():Producto[]{
    return this.productos.filter(p=>p.nombre.toLowerCase().includes(this.busquedaReceta.trim().toLowerCase()));
  }
  async eliminarReceta(producto:Producto):Promise<void>{
    if(!await this.dialogos.confirmar(`¿Eliminar la receta de «${producto.nombre}»? El producto quedará inactivo y sus ventas históricas se conservarán.`))return;
    this.guardando=true;this.error='';
    try {await this.api.remove(`/productos/${producto.id}/receta`);
      this.mostrarEditor=false;await this.cargarDatos();this.aviso='Receta retirada del catálogo; historial conservado.';
    }catch(e){this.error=this.api.error(e);}finally{this.guardando=false;this.cdr.markForCheck();}
  }
  async eliminarProducto(producto:Producto):Promise<void>{
    if(!await this.dialogos.confirmar(`¿ELIMINAR «${producto.nombre}» definitivamente? Solo se permite cuando NO tiene ventas ni producción asociada. Para conservar operaciones, usa Desactivar.`))return;
    this.guardando=true;this.error='';
    try {await this.api.remove(`/productos/${producto.id}?definitivo=1`);
      this.mostrarEditor=false;await this.cargarDatos();this.aviso='Producto sin historial eliminado.';
    }catch(e){this.error=this.api.error(e);}finally{this.guardando=false;this.cdr.markForCheck();}
  }
  mostrarSelector = false;
  insumoElegido: number | null = null;

  ngOnInit(): void {
    if (this.auth.tieneRol('admin')) {
      void this.cargarDatos();
    }
  }

  readonly categoriasV13 = ['Café', 'Matcha', 'Malteadas', 'Pay de queso', 'Flan napolitano'];

  private formularioVacio(): FormularioProducto {
    return { nombre: '', categoria: 'Café', descripcion: '', ganancia_pct: 80, rendimiento_lote: 10 };
  }

  async cargarDatos(): Promise<void> {
    this.cargando = true;
    this.error = '';
    try {
      const [productos, insumos] = await Promise.all([
        this.api.get<Producto[]>('/productos?todos=1'),
        this.api.get<Ingrediente[]>('/insumos')
      ]);
      this.productos = productos;
      this.insumos = insumos;
    } catch (error) {
      this.error = this.api.error(error);
    } finally {
      this.cargando = false;
      this.cdr.markForCheck();
    }
  }

  nuevoProducto(): void {
    this.productoId = null;
    this.productoOriginal = null;
    this.formulario = this.formularioVacio();
    this.receta = [];
    this.imagen = null;
    this.insumoElegido = null;
    this.mostrarSelector = false;
    this.mostrarEditor = true;
    this.error = '';
    this.aviso = '';
  }

  editarProducto(producto: Producto): void {
    this.productoId = producto.id;
    this.productoOriginal = producto;
    this.formulario = {
      nombre: producto.nombre,
      categoria: producto.categoria,
      descripcion: producto.descripcion || '',
      ganancia_pct: Number(producto.ganancia_pct),
      rendimiento_lote: Number(producto.rendimiento_lote || 10)
    };
    this.receta = (producto.receta || []).map(linea => ({
      insumo_id: linea.insumo_id,
      cantidad: Number(linea.cantidad) * (producto.tipo==='lote' ? Number(producto.rendimiento_lote || 10) : 1)
    }));
    this.imagen = null;
    this.mostrarSelector = false;
    this.insumoElegido = null;
    this.error = '';
    this.aviso = '';
    this.mostrarEditor = true;
  }

  cancelarEdicion(): void {
    this.mostrarEditor = false;
    this.imagen = null;
    this.error = '';
  }

  seleccionarImagen(evento: Event): void {
    const input = evento.target as HTMLInputElement;
    const archivo = input.files?.[0] || null;
    if (!archivo) {
      this.imagen = null;
      return;
    }
    const tipos = ['image/png', 'image/jpeg', 'image/webp'];
    if (!tipos.includes(archivo.type) || archivo.size > 5 * 1024 * 1024) {
      this.error = 'Selecciona una imagen PNG, JPG o WEBP de máximo 5 MB.';
      this.imagen = null;
      input.value = '';
      return;
    }
    this.imagen = archivo;
    this.error = '';
  }

  imagenProducto(ruta: string): string {
    if (!ruta) return '/imagenes/logo.png';
    if (ruta.startsWith('/uploads/')) return `${API_BASE}${ruta}`;
    return ruta;
  }

  nombreInsumo(id: number): string {
    return this.insumos.find(insumo => insumo.id === id)?.nombre || 'Insumo';
  }

  unidadInsumo(id: number): string {
    return this.insumos.find(insumo => insumo.id === id)?.unidad || '';
  }

  get opcionesDisponibles(): Ingrediente[] {
    return this.insumos.filter(insumo =>
      insumo.activo && !this.receta.some(linea => linea.insumo_id === insumo.id)
    );
  }

  agregarIngrediente(): void {
    if (this.insumoElegido === null) return;
    if (this.receta.some(linea => linea.insumo_id === this.insumoElegido)) return;
    this.receta.push({ insumo_id: this.insumoElegido, cantidad: 1 });
    this.insumoElegido = null;
    this.mostrarSelector = false;
  }

  eliminarIngrediente(id: number): void {
    this.receta = this.receta.filter(linea => linea.insumo_id !== id);
  }

  get costoEstimado(): number {
    return this.receta.reduce((acumulado, linea) => {
      const insumo = this.insumos.find(item => item.id === linea.insumo_id);
      return acumulado + (insumo?.costo_unitario || 0) * (Number(linea.cantidad) || 0);
    }, 0) / (this.esCategoriaPorLote ? Number(this.formulario.rendimiento_lote || 10) : 1);
  }

  get precioEstimado(): number {
    return Math.round(
      (this.costoEstimado * (1 + Number(this.formulario.ganancia_pct) / 100) + Number.EPSILON) * 100
    ) / 100;
  }

  get utilidadEstimada(): number {
    return this.precioEstimado - this.costoEstimado;
  }

  get margenSobreVenta(): number {
    return this.precioEstimado > 0
      ? this.utilidadEstimada / this.precioEstimado * 100
      : 0;
  }

  get activos(): number {
    return this.productos.filter(p => p.activo).length;
  }

  get inactivos(): number {
    return this.productos.filter(p => !p.activo).length;
  }

  get esCategoriaPorLote(): boolean {
    return ['Pay de queso', 'Flan napolitano'].includes(this.formulario.categoria);
  }

  async guardarProducto(): Promise<void> {
    if (this.guardando) return;
    this.error = '';
    this.aviso = '';
    if (this.formulario.nombre.trim().length < 2 || this.formulario.nombre.trim().length > 90 || !this.categoriasV13.includes(this.formulario.categoria)) {
      this.error = 'Escribe un nombre de 2 a 90 caracteres y selecciona una categoría de CAFORIA V13.';
      return;
    }
    if (this.productos.some(p => p.id !== this.productoId && p.nombre.trim().toLowerCase() === this.formulario.nombre.trim().toLowerCase())) {
      this.error = 'Ya existe un producto con ese nombre.';
      return;
    }
    if (this.productoOriginal && (['Pay de queso', 'Flan napolitano'].includes(this.productoOriginal.categoria) !== this.esCategoriaPorLote)) {
      this.error = 'No puedes cambiar entre bebida por unidad y postre por lote. Crea otra ficha.';
      return;
    }
    if (this.productoId === null && !this.imagen) {
      this.error = 'Selecciona la fotografía del producto nuevo.';
      return;
    }
    if (this.receta.some(linea => !Number.isFinite(Number(linea.cantidad)) || !(Number(linea.cantidad) > 0))) {
      this.error = 'Los ingredientes deben tener cantidades válidas y mayores a cero.';
      return;
    }
    if (this.productoOriginal?.activo && !this.receta.length) {
      this.error = 'Desactiva primero el producto antes de vaciar su receta.';
      return;
    }
    const ganancia = Number(this.formulario.ganancia_pct);
    if (!Number.isFinite(ganancia) || ganancia < 0 || ganancia > 2000) {
      this.error = 'El porcentaje de ganancia debe estar entre 0 y 2000.';
      return;
    }

    if(this.esCategoriaPorLote && (!Number.isInteger(Number(this.formulario.rendimiento_lote)) || Number(this.formulario.rendimiento_lote) < 1 || Number(this.formulario.rendimiento_lote) > 1000)) {
      this.error='El rendimiento del lote debe tener entre 1 y 1000 porciones.';return;
    }
    const form = new FormData();
    form.append('rendimiento_lote',String(this.formulario.rendimiento_lote));
    form.append('receta_por_lote',this.esCategoriaPorLote ? 'true' : 'false');
    form.append('nombre', this.formulario.nombre.trim());
    form.append('categoria', this.formulario.categoria.trim());
    form.append('descripcion', this.formulario.descripcion.trim());
    form.append('ganancia_pct', String(ganancia));
    form.append('receta', JSON.stringify(this.receta));
    if (this.imagen) form.append('imagen', this.imagen);

    this.guardando = true;
    try {
      const editar = this.productoId !== null;
      const ruta = editar ? `/productos/${this.productoId}` : '/productos';
      await this.api.upload(ruta, form, editar ? 'PUT' : 'POST');
      this.mostrarEditor = false;
      this.imagen = null;
      await this.cargarDatos();
      this.aviso = editar
        ? 'Producto y receta actualizados correctamente.'
        : (this.receta.length
            ? 'Producto y receta guardados. El producto está disponible en el menú.'
            : 'Producto creado sin receta, por seguridad permanece inactivo hasta completarla.');
    } catch (error) {
      this.error = this.api.error(error);
    } finally {
      this.guardando = false;
      this.cdr.markForCheck();
    }
  }

  async activarProducto(producto: Producto): Promise<void> {
    if (producto.activo || this.guardando) return;
    if (!producto.receta?.length) {
      this.error = `Primero completa la receta de «${producto.nombre}».`;
      return;
    }
    if (!await this.dialogos.confirmar(`¿Publicar «${producto.nombre}» en el menú de CAFORIA?`)) return;
    this.guardando = true;
    this.error = '';
    this.aviso = '';
    try {
      const form = new FormData();
      form.append('activo', 'true');
      await this.api.upload(`/productos/${producto.id}`, form, 'PUT');
      await this.cargarDatos();
      this.aviso = 'Producto activado. Ahora está disponible en el menú.';
    } catch (error) {
      this.error = this.api.error(error);
    } finally {
      this.guardando = false;
      this.cdr.markForCheck();
    }
  }

  async desactivarProducto(producto: Producto): Promise<void> {
    if (!await this.dialogos.confirmar(`¿Ocultar «${producto.nombre}» del menú? Se conservarán sus pedidos anteriores.`)) {
      return;
    }
    this.error = '';
    try {
      await this.api.remove(`/productos/${producto.id}`);
      await this.cargarDatos();
      this.aviso = 'Producto desactivado sin borrar su historial.';
    } catch (error) {
      this.error = this.api.error(error);
    } finally {
      this.cdr.markForCheck();
    }
  }
}
