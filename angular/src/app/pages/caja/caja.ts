import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ApiService, AuthService } from '../../core/api.service';

interface Linea { nombre: string; cantidad: number; precio: number; }
interface Operacion {
  id: number; folio: string; cliente: string; nombre_recoge: string;
  metodo_pago: string; referencia_pago: string; total: number;
  estado: string; estado_pago: string; creado_en: string; pagado_en: string | null;
  lineas: Linea[];
}

@Component({
  selector: 'app-caja', standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './caja.html', styleUrl: './caja.css'
})
export class Caja implements OnInit {
  private api = inject(ApiService);
  private router = inject(Router);
  private cdr = inject(ChangeDetectorRef);
  auth = inject(AuthService);
  operaciones: Operacion[] = [];
  cargando = false;
  procesando = false;
  error = '';
  mensaje = '';

  ngOnInit(): void { void this.actualizar(); }

  get pendientes(): Operacion[] {
    return this.operaciones.filter(o => o.metodo_pago === 'Transferencia SPEI' && o.estado_pago === 'pendiente');
  }

  get registradas(): Operacion[] {
    return this.operaciones.filter(o => o.estado_pago === 'pagado');
  }

  get totalRegistrado(): number {
    return this.registradas.reduce((acc, o) => acc + Number(o.total || 0), 0);
  }

  async actualizar(): Promise<void> {
    if (this.cargando) return;
    this.cargando = true;
    this.error = '';
    try {
      const datos = await this.api.get<Operacion[]>('/caja/operaciones');
      if (!Array.isArray(datos)) throw new Error('Respuesta de Caja inválida.');
      this.operaciones = datos;
    } catch (e) {
      this.error = this.errorDe(e);
    } finally {
      this.cargando = false;
      this.cdr.markForCheck();
    }
  }

  async resolver(o: Operacion, accion: 'aprobar' | 'rechazar'): Promise<void> {
    if (this.procesando) return;
    this.procesando = true;
    this.error = '';
    this.mensaje = '';
    try {
      await this.api.post(`/caja/transferencias/${o.id}/${accion}`, {});
      this.mensaje = accion === 'aprobar'
        ? `Transferencia ${o.folio} confirmada; se envió a Cocina.`
        : `Transferencia ${o.folio} rechazada.`;
      await this.actualizar();
    } catch (e) {
      this.error = this.errorDe(e);
    } finally {
      this.procesando = false;
      this.cdr.markForCheck();
    }
  }

  cerrarSesion(): void {
    this.auth.salir();
    void this.router.navigateByUrl('/acceso');
  }

  private errorDe(e: unknown): string {
    return e && typeof e === 'object' && 'status' in e ? this.api.error(e) : 'No se pudo completar la operación.';
  }
}
