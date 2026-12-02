import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';

interface Objetivo {id:number;nombre:string;indicador:string;meta:number;progreso_manual:number;fecha_limite:string;logrado:boolean;}
interface Dashboard {
  periodo:{desde:string;hasta:string};
  kpis:{ventas:number;pedidos_pagados:number;bebidas_gratis_canjeadas:number;pedidos_registrados:number;pedidos_cancelados:number;tasa_cancelacion_pct:number;ticket_promedio:number;costo_estimado:number;gastos:number;utilidad_estimada:number;
    clientes_unicos:number;clientes_nuevos:number;clientes_recurrentes_historicos:number;clientes_periodo_anterior:number;clientes_que_regresaron:number;retencion_entre_periodos_pct:number|null;visitantes_unicos_registrados:number;
    inicios_checkout_registrados:number;conversion_aproximada_pct:number|null;resenas:number;calificacion_media:number|null;
    participacion_mercado_pct:number|null;};
  tendencia:{fecha:string;ventas:number;pedidos:number}[];
  productos_populares:{nombre:string;unidades:number}[];
  distribucion:{canal:string;sucursales:number;ventas_en_linea:number;geografia_cliente:string|null;demografia_cliente:string|null};
  marketing:{campanas:{nombre:string;canal:string;presupuesto:number;gastado:number;roi:number|null}[];
    visitas_por_canal:Record<string,number>;roi:number|null;nota_roi:string};
  feedback:{id:number;estrellas:number;comentario:string;pedido_id:number;creado_en:string}[];
  competencia:{id:number;negocio:string;producto:string;precio:number;fuente:string}[];
  dafo:{id:number;categoria:string;descripcion:string}[];
  dafo_auto?:{categoria:string;descripcion:string;evidencia:string;origen:string}[];
  objetivos:Objetivo[]; mercado:{mes:string;total_estimado:number;fuente:string;notas:string}|null;
  advertencias:string[];
}

@Component({
  selector:'app-dashboard-avanzado', standalone:true, imports:[CommonModule,FormsModule,RouterLink],
  templateUrl:'./dashboard-avanzado.html', styleUrl:'./dashboard-avanzado.css'
})
export class DashboardAvanzado implements OnInit {
  private api = inject(ApiService); private cdr = inject(ChangeDetectorRef);
  datos:Dashboard|null=null; cargando=false;guardando=false;error='';exito='';
  desde=this.primerDia();hasta=this.hoy();
  competidor={negocio:'',producto:'',precio:0,fuente:''};
  objetivo={nombre:'',indicador:'ventas',meta:1,fecha_limite:this.hoy()};
  dafo={categoria:'fortaleza',descripcion:''};
  mercado={mes:this.hoy().substring(0,7),total_estimado:0,fuente:'',notas:''};
  private hoy():string {const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;}
  private primerDia():string {const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-01`;}
  ngOnInit():void {void this.cargar();}
  get totalMax():number{return Math.max(1,...(this.datos?.tendencia.map(x=>x.ventas)||[1]));}
  get fuenteMercado():string {return this.datos?.mercado?.fuente || 'No hay fuente registrada para el periodo';}
  get canales():{nombre:string;visitas:number}[]{return Object.entries(this.datos?.marketing.visitas_por_canal||{}).map(([nombre,visitas])=>({nombre,visitas}));}
  // Visualizaciones alimentadas EXCLUSIVAMENTE por /api/bi/resumen (MySQL).
  vistaTendencia:'ventas'|'pedidos'='ventas';
  resaltarFecha:string|null=null;
  get serieGrafico():{fecha:string;valor:number;x:number;y:number}[]{
    const origen=this.datos?.tendencia||[];
    if(!origen.length)return [];
    const limite=84;
    const ordenados=[...origen].sort((a,b)=>a.fecha.localeCompare(b.fecha));
    let base:{fecha:string;ventas:number;pedidos:number}[]=[];
    const inicio=new Date(`${this.desde}T12:00:00`), fin=new Date(`${this.hasta}T12:00:00`);
    const dias=Math.round((fin.getTime()-inicio.getTime())/86400000)+1;
    if(dias>0&&dias<=limite){
      const mapa=new Map(ordenados.map(v=>[v.fecha,v]));
      for(let i=0;i<dias;i++){
        const d=new Date(inicio);d.setDate(d.getDate()+i);
        const f=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
        base.push(mapa.get(f)||{fecha:f,ventas:0,pedidos:0});
      }
    }else if(dias>limite&&dias<=367){
      // Agrupación por semanas para no distorsionar el eje temporal de periodos largos.
      const mapa=new Map(ordenados.map(v=>[v.fecha,v]));
      const semanas=Math.ceil(dias/7);
      for(let semana=0;semana<semanas;semana++){
        const primera=new Date(inicio);primera.setDate(primera.getDate()+semana*7);
        const etiqueta=`${primera.getFullYear()}-${String(primera.getMonth()+1).padStart(2,'0')}-${String(primera.getDate()).padStart(2,'0')}`;
        let ventas=0,pedidos=0;
        for(let n=0;n<7 && semana*7+n<dias;n++){
          const actual=new Date(primera);actual.setDate(actual.getDate()+n);
          const fecha=`${actual.getFullYear()}-${String(actual.getMonth()+1).padStart(2,'0')}-${String(actual.getDate()).padStart(2,'0')}`;
          const fila=mapa.get(fecha);
          ventas+=Number(fila?.ventas||0);pedidos+=Number(fila?.pedidos||0);
        }
        base.push({fecha:etiqueta,ventas,pedidos});
      }
    }else{
      base=ordenados;
    }
    const max=Math.max(1,...base.map(t=>Number(t[this.vistaTendencia]||0)));
    return base.map((v,i)=>({
      fecha:v.fecha,
      valor:Number(v[this.vistaTendencia]||0),
      x:48+i*724/Math.max(1,base.length-1),
      y:210-Number(v[this.vistaTendencia]||0)*166/max
    }));
  }
  get puntosGrafico():string{return this.serieGrafico.map(p=>`${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');}
  get areaGrafico():string{
    const serie=this.serieGrafico;
    return serie.length?`48,210 ${this.puntosGrafico} 772,210`:'';
  }
  get escalaGrafico():number{
    return Math.max(0,...this.serieGrafico.map(p=>p.valor));
  }
  get fechaInicioGrafico():string{return this.serieGrafico[0]?.fecha||'';}
  get fechaFinGrafico():string{return this.serieGrafico[this.serieGrafico.length-1]?.fecha||'';}
  get puntoDestacado():{fecha:string;valor:number}|null{
    const s=this.serieGrafico;
    const p=s.find(p=>p.fecha===this.resaltarFecha)||s[s.length-1];
    return p?{fecha:p.fecha,valor:p.valor}:null;
  }
  get rankingMax():number{return Math.max(1,...(this.datos?.productos_populares||[]).map(x=>x.unidades));}
  get ranking():{nombre:string;unidades:number;porcentaje:number}[]{
    return (this.datos?.productos_populares||[]).map(p=>({...p,porcentaje:100*p.unidades/this.rankingMax}));
  }
  get visitasTotales():number{return this.canales.reduce((a,c)=>a+Number(c.visitas||0),0);}
  get canalesGrafico():{nombre:string;visitas:number;porcentaje:number}[]{
    const total=Math.max(1,this.visitasTotales);
    return [...this.canales].sort((a,b)=>b.visitas-a.visitas).map(c=>({...c,porcentaje:100*c.visitas/total}));
  }
  get tasaRetencion():number{return Math.min(100,Math.max(0,Number(this.datos?.kpis.retencion_entre_periodos_pct||0)));}
  get tasaConversion():number{return Math.min(100,Math.max(0,Number(this.datos?.kpis.conversion_aproximada_pct||0)));}
  async cargar():Promise<void>{
    this.cargando=true;this.error='';this.resaltarFecha=null;
    try{ this.datos=await this.api.get<Dashboard>(`/bi/resumen?desde=${this.desde}&hasta=${this.hasta}`); }
    catch(e){this.error=this.api.error(e);}
    finally{this.cargando=false;this.cdr.markForCheck();}
  }
  private async guardar<T>(url:string,payload:T,limpiar:()=>void,exito:string):Promise<void>{
    if(this.guardando)return;this.guardando=true;this.error='';this.exito='';
    try{await this.api.post(url,payload);limpiar();await this.cargar();this.exito=exito;}
    catch(e){this.error=this.api.error(e);}
    finally{this.guardando=false;this.cdr.markForCheck();}
  }
  registrarCompetidor():void{void this.guardar('/bi/competencia',this.competidor,()=>this.competidor={negocio:'',producto:'',precio:0,fuente:''},'Referencia competitiva guardada en MySQL.');}
  registrarObjetivo():void{void this.guardar('/bi/objetivos',this.objetivo,()=>this.objetivo={nombre:'',indicador:'ventas',meta:1,fecha_limite:this.hoy()},'Objetivo guardado en MySQL.');}
  registrarDafo():void{void this.guardar('/bi/dafo',this.dafo,()=>this.dafo={categoria:'fortaleza',descripcion:''},'Elemento DAFO guardado en MySQL.');}
  registrarMercado():void{void this.guardar('/bi/mercado',this.mercado,()=>{},'Fuente de mercado guardada en MySQL.');}
  async marcarObjetivo(obj:Objetivo):Promise<void>{
    if(this.guardando)return;this.guardando=true;this.error='';
    try{await this.api.patch(`/bi/objetivos/${obj.id}`,{logrado:!obj.logrado});await this.cargar();}
    catch(e){this.error=this.api.error(e);}
    finally{this.guardando=false;this.cdr.markForCheck();}
  }
}
