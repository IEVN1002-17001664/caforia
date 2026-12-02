import { inject } from '@angular/core';
import { CanActivateFn, Router, Routes } from '@angular/router';
import { ApiService, AuthService, Usuario } from './core/api.service';

import { Inicio } from './pages/cliente/inicio/inicio';
import { Acceso } from './pages/acceso/acceso';
import { Cocina } from './pages/cocina/cocina';
import { Almacen } from './pages/almacen/almacen';
import { Caja } from './pages/caja/caja';
import { Gestion } from './pages/gestion/gestion';
import { MisPedidos } from './pages/cliente/mis-pedidos/mis-pedidos';
import { Sellos } from './pages/cliente/sellos/sellos';
import { MiCuenta } from './pages/cliente/mi-cuenta/mi-cuenta';
import { AdminShell } from './pages/admin-shell/admin-shell';
import { AdminOperaciones } from './pages/admin-operaciones/admin-operaciones';
import { DashboardAvanzado } from './pages/dashboard-avanzado/dashboard-avanzado';

const validarRol: CanActivateFn = async route => {
  const auth = inject(AuthService);
  const api = inject(ApiService);
  const router = inject(Router);
  if (!auth.token()) return router.createUrlTree(['/acceso']);
  try {
    const usuario = await api.get<Usuario>('/auth/yo');
    if (!usuario.activo) { auth.salir(); return router.createUrlTree(['/acceso']); }
    auth.guardar(usuario, auth.token());
    const roles = route.data['roles'] as string[] | undefined;
    if (roles && !roles.includes(usuario.rol)) return router.createUrlTree(['/']);
    return true;
  } catch {
    auth.salir();
    return router.createUrlTree(['/acceso']);
  }
};

const adminRoles = ['admin','almacen','compras','caja'];

export const routes: Routes = [
  {path:'', component:Inicio, title:'CAFORIA | Inicio'},
  {path:'carrito', component:Inicio, title:'CAFORIA | Mi carrito'},
  {path:'acceso', component:Acceso, title:'CAFORIA | Mi cuenta'},
  {path:'pedidos', component:MisPedidos, canActivate:[validarRol], data:{roles:['cliente']}, title:'CAFORIA | Mis pedidos'},
  {path:'sellos', component:Sellos, canActivate:[validarRol], data:{roles:['cliente']}, title:'CAFORIA | Mis sellos'},
  {path:'cuenta', component:MiCuenta, canActivate:[validarRol], data:{roles:['cliente']}, title:'CAFORIA | Mi cuenta'},
  {path:'cocina', component:Cocina, canActivate:[validarRol], data:{roles:['admin','cocina','caja']}, title:'CAFORIA | Cocina'},
  {path:'almacen', component:Almacen, canActivate:[validarRol], data:{roles:['admin','almacen']}, title:'CAFORIA | Almacén'},
  {path:'caja', component:Caja, canActivate:[validarRol], data:{roles:['admin','caja']}, title:'CAFORIA | Caja digital'},
  {path:'produccion', component:AdminOperaciones, canActivate:[validarRol], data:{roles:['admin','almacen','cocina'],vista:'produccion'}, title:'CAFORIA | Producción'},
  {
    path:'gestion', component:AdminShell, canActivate:[validarRol], data:{roles:adminRoles},
    children:[
      {path:'', pathMatch:'full', redirectTo:() => {
        const rol = inject(AuthService).usuario()?.rol;
        return rol === 'almacen' ? '/almacen' : rol === 'compras' ? '/gestion/compras' : '/gestion/dashboard';
      }},
      {path:'dashboard-avanzado',component:DashboardAvanzado,canActivate:[validarRol],data:{roles:['admin','caja']},title:'CAFORIA | Dashboard avanzado'},
      {path:'dashboard',component:AdminOperaciones,canActivate:[validarRol],data:{roles:adminRoles,vista:'dashboard'},title:'CAFORIA | Dashboard'},
      {path:'ordenes',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','caja'],vista:'ordenes'},title:'CAFORIA | Pedidos'},
      {path:'pos',pathMatch:'full',redirectTo:'ordenes'},
      {path:'productos',component:Gestion,canActivate:[validarRol],data:{roles:['admin']},title:'CAFORIA | Productos'},
      {path:'recetas',component:Gestion,canActivate:[validarRol],data:{roles:['admin']},title:'CAFORIA | Recetas'},
      {path:'avisos',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','almacen'],vista:'avisos'},title:'CAFORIA | Avisos de Cocina'},
      {path:'inventario',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','almacen'],vista:'inventario'},title:'CAFORIA | Inventario'},
      {path:'proveedores',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','almacen','compras'],vista:'proveedores'},title:'CAFORIA | Proveedores'},
      {path:'compras',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','almacen','compras'],vista:'compras'},title:'CAFORIA | Compras'},
      {path:'produccion',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','almacen'],vista:'produccion'},title:'CAFORIA | Producción'},
      {path:'sellos',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','caja'],vista:'sellos'},title:'CAFORIA | Sellos y recompensas'},
      {path:'clientes',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','caja'],vista:'clientes'},title:'CAFORIA | Clientes y sellos'},
      {path:'promociones',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin'],vista:'promociones'},title:'CAFORIA | Promociones'},
      {path:'reportes',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','caja'],vista:'reportes'},title:'CAFORIA | Reportes'},
      {path:'corte',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin','caja'],vista:'corte'},title:'CAFORIA | Corte de caja'},
      {path:'usuarios',component:AdminOperaciones,canActivate:[validarRol],data:{roles:['admin'],vista:'usuarios'},title:'CAFORIA | Usuarios y roles'},
      {path:'**',redirectTo:'dashboard'}
    ]
  },
  {path:'**',redirectTo:''}
];
