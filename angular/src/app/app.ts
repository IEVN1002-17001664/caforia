import { Component, inject } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/api.service';
import { EventosService } from './core/eventos.service';

@Component({
  selector: 'app-root', standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html', styleUrl: './app.css'
})
export class App {
  auth = inject(AuthService);
  private readonly eventos = inject(EventosService);
  private router = inject(Router);
  salir() { this.auth.salir(); this.router.navigateByUrl('/'); }
}
