
import { Component, inject } from '@angular/core';

import {
  Router,
  RouterLink
} from '@angular/router';

import { AuthService } from '../../core/api.service';


@Component({
  selector: 'app-panel',
  standalone: true,
  imports: [RouterLink],
  template: `
    <div class="min-h-screen bg-[#faf6ef] text-[#31231b]">

      <header class="bg-white border-b border-[#e8d9c9]">
        <nav class="max-w-6xl mx-auto px-5 py-5
                    flex justify-between items-center gap-4">

          <a routerLink="/"
             class="text-xl font-extrabold tracking-wide">
            CAFORIA ☕
          </a>

          <button
            type="button"
            class="px-4 py-2 rounded-xl border
                   border-[#e8d9c9] text-sm"
            (click)="cerrarSesion()">
            Cerrar sesión
          </button>

        </nav>
      </header>

      <main class="max-w-6xl mx-auto px-5 py-12">

        <p class="text-xs font-bold tracking-[0.2em]
                  uppercase text-[#b98958] mb-3">
          CAFORIA · Sistema de gestión
        </p>

        <h1 class="text-3xl font-extrabold mb-3">
          {{ titulo }}
        </h1>

        <p class="text-[#897a70] mb-8">
          Bienvenido, {{ auth.usuario()?.nombre }}.
        </p>

        <div class="bg-white border border-[#e8d9c9]
                    rounded-2xl shadow-sm p-7">

          <span class="inline-flex px-3 py-1 rounded-full
                       text-xs font-bold bg-[#f5e9dc]
                       text-[#8b5a37] mb-5">
            Rol: {{ auth.usuario()?.rol }}
          </span>

          @if (ruta === '/cocina') {

            <h2 class="text-xl font-bold mb-3">
              Área de cocina
            </h2>

            <p class="text-sm text-[#78685b] leading-7">
              Acceso de personal autorizado comprobado.
              Aquí integraremos las órdenes pagadas,
              los estados de preparación, el lector QR
              y los reportes a almacén de CAFORIA V13.
            </p>

          } @else if (ruta === '/gestion') {

            <h2 class="text-xl font-bold mb-3">
              Panel de administración
            </h2>

            <p class="text-sm text-[#78685b] leading-7">
              Acceso administrativo comprobado.
              Aquí incorporaremos productos, recetas,
              fotografías, inventario, proveedores,
              compras, usuarios y corte de caja.
            </p>

          } @else {

            <h2 class="text-xl font-bold mb-3">
              Mis pedidos
            </h2>

            <p class="text-sm text-[#78685b] leading-7">
              Acceso de cliente comprobado.
              Aquí mostraremos los pedidos por recoger,
              los códigos QR y el historial de entregados.
            </p>

          }

          <div class="mt-7 flex flex-wrap gap-3">

            <a routerLink="/"
               class="inline-flex items-center rounded-xl
                      bg-[#39281e] text-white px-5 py-3
                      text-sm font-semibold">
              Volver al menú
            </a>

            @if (auth.usuario()?.rol === 'admin'
              && ruta !== '/cocina') {

              <a routerLink="/cocina"
                 class="inline-flex items-center rounded-xl
                        border border-[#e8d9c9]
                        px-5 py-3 text-sm font-semibold">
                Ir a cocina
              </a>

            }

            @if (auth.usuario()?.rol === 'admin'
              && ruta !== '/gestion') {

              <a routerLink="/gestion"
                 class="inline-flex items-center rounded-xl
                        border border-[#e8d9c9]
                        px-5 py-3 text-sm font-semibold">
                Administración
              </a>

            }

          </div>

        </div>

      </main>

    </div>
  `
})
export class Panel {
  auth = inject(AuthService);

  private router = inject(Router);

  get ruta(): string {
    return this.router.url.split('?')[0];
  }

  get titulo(): string {
    switch (this.ruta) {
      case '/cocina':
        return 'Pedidos y cocina';

      case '/gestion':
        return 'Administración';

      default:
        return 'Mis pedidos';
    }
  }

  cerrarSesion(): void {
    this.auth.salir();
    void this.router.navigateByUrl('/');
  }
}
