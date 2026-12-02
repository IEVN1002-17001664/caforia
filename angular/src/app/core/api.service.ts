import { Injectable, inject, signal } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

// URL absoluta EXCLUSIVAMENTE para archivos de /uploads/ (imagenes del backend).
// Las solicitudes de la API usan /api con el mismo origen de Angular; en desarrollo,
// proxy.conf.json las dirige a Flask sin CORS y sin ambiguedad IPv4/IPv6.
export const API_BASE = 'http://127.0.0.1:5000';
const API_PATH = '/api';
export interface Usuario { id: number; nombre: string; correo: string; rol: string; activo: boolean; }

@Injectable({ providedIn: 'root' })
export class AuthService {
  usuario = signal<Usuario | null>(this.readUser());
  token = signal<string>(localStorage.getItem('caforia_token') || '');
  private readUser(): Usuario | null {
    try { return JSON.parse(localStorage.getItem('caforia_usuario') || 'null'); }
    catch { return null; }
  }
  guardar(usuario: Usuario, token: string): void {
    localStorage.setItem('caforia_token', token);
    localStorage.setItem('caforia_usuario', JSON.stringify(usuario));
    this.usuario.set(usuario);
    this.token.set(token);
  }
  salir(): void {
    localStorage.removeItem('caforia_token');
    localStorage.removeItem('caforia_usuario');
    this.token.set(''); this.usuario.set(null);
  }
  esPersonal(): boolean { return !!this.usuario() && this.usuario()!.rol !== 'cliente'; }
  tieneRol(...roles: string[]): boolean { return !!this.usuario() && roles.includes(this.usuario()!.rol); }
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private auth = inject(AuthService);
  private headers(): HttpHeaders {
    return new HttpHeaders(this.auth.token() ? { Authorization: `Bearer ${this.auth.token()}` } : {});
  }
  get<T = any>(url: string): Promise<T> {
    return firstValueFrom(this.http.get<T>(`${API_PATH}${url}`, { headers: this.headers() }));
  }
  post<T = any>(url: string, payload: unknown = {}): Promise<T> {
    return firstValueFrom(this.http.post<T>(`${API_PATH}${url}`, payload, { headers: this.headers() }));
  }
  put<T = any>(url: string, payload: unknown): Promise<T> {
    return firstValueFrom(this.http.put<T>(`${API_PATH}${url}`, payload, { headers: this.headers() }));
  }
  patch<T = any>(url: string, payload: unknown = {}): Promise<T> {
    return firstValueFrom(this.http.patch<T>(`${API_PATH}${url}`, payload, { headers: this.headers() }));
  }
  remove<T = any>(url: string): Promise<T> {
    return firstValueFrom(this.http.delete<T>(`${API_PATH}${url}`, { headers: this.headers() }));
  }
  upload<T = any>(url: string, form: FormData, method: 'POST'|'PUT' = 'POST'): Promise<T> {
    return firstValueFrom(this.http.request<T>(method, `${API_PATH}${url}`,
      { body: form, headers: this.headers() }));
  }
  imagen(src: string): string {
    if (!src) return '/imagenes/hero.jpg';
    return src.startsWith('/uploads/') ? API_BASE + src : src;
  }
  error(err: any): string {
    if (err?.status === 0) return 'No se pudo consultar la API. Abre http://localhost:4200/api/health y confirma que Angular arrancó con --proxy-config proxy.conf.json';
    return err?.error?.error || err?.message || 'Ocurrió un error.';
  }
}
