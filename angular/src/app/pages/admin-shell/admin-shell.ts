import { Component, inject } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/api.service';

interface Apartado { id: string; nombre: string; icono: string; roles: string[]; externo?: string; }

@Component({
  selector: 'app-admin-shell',
  standalone: true,
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  templateUrl: './admin-shell.html',
  styleUrl: './admin-shell.css'
})
export class AdminShell {
  readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  menuAbierto = false;

  // Apartados del administrador extraídos de CAFORIA V13.
  readonly apartados: Apartado[] = [
    { id: 'dashboard', nombre: 'Dashboard', icono: '◈', roles: ['admin','caja'] },
    { id: 'dashboard-avanzado', nombre: 'Analytics y evaluación', icono: '▥', roles: ['admin','caja'] },
    { id: 'ordenes', nombre: 'Pedidos', icono: '▤', roles: ['admin','caja'] },
    { id: 'sellos', nombre: 'Sellos y recompensas', icono: '♡', roles: ['admin','caja'] },
    { id: 'productos', nombre: 'Productos', icono: '☕', roles: ['admin'] },
    { id: 'recetas', nombre: 'Recetas', icono: '☷', roles: ['admin'] },
    { id: 'avisos', nombre: 'Avisos de Cocina', icono: '▣', roles: ['admin','almacen'] },
    { id: 'inventario', nombre: 'Inventario', icono: '▤', roles: ['admin','almacen'] },
    { id: 'proveedores', nombre: 'Proveedores', icono: '◫', roles: ['admin','almacen','compras'] },
    { id: 'compras', nombre: 'Compras', icono: '▧', roles: ['admin','almacen','compras'] },
    { id: 'produccion', nombre: 'Producción', icono: '♨', roles: ['admin','almacen'] },
    { id: 'clientes', nombre: 'Clientes', icono: '♡', roles: ['admin','caja'] },
    { id: 'promociones', nombre: 'Promociones', icono: '✦', roles: ['admin'] },
    { id: 'reportes', nombre: 'Reportes', icono: '▥', roles: ['admin','caja'] },
    { id: 'corte', nombre: 'Corte de caja', icono: '◉', roles: ['admin','caja'] },
    { id: 'usuarios', nombre: 'Usuarios y roles', icono: '⚙', roles: ['admin'] },
  ];

  get tituloSeccion(): string {
    const id=this.router.url.split('/')[2]||'dashboard';
    return this.apartados.find(a=>a.id===id)?.nombre || 'Administración';
  }

  get opciones(): Apartado[] {
    const rol = this.auth.usuario()?.rol || '';
    return this.apartados.filter(a => a.roles.includes(rol));
  }

  cerrarSesion(): void {
    this.auth.salir();
    void this.router.navigateByUrl('/acceso');
  }
}
