import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DialogoService } from './dialogo.service';

@Component({
  selector:'app-caforia-dialogo',standalone:true,imports:[FormsModule],
  template:`
    @if (dialogos.actual(); as d) {
      <div class="caf-dialogo-fondo" role="presentation" (keydown.escape)="dialogos.responder(false)">
        <section class="caf-dialogo" role="dialog" aria-modal="true" aria-labelledby="caf-dialogo-titulo" aria-describedby="caf-dialogo-mensaje">
          <p class="caf-dialogo-marca">CAFORIA · CONFIRMACIÓN</p>
          <h2 id="caf-dialogo-titulo">{{d.titulo}}</h2>
          <p id="caf-dialogo-mensaje">{{d.mensaje}}</p>
          @if (d.tipo === 'entrada') {
            <label for="caf-dialogo-valor">Respuesta</label>
            <input id="caf-dialogo-valor" type="text" maxlength="500" [ngModel]="dialogos.valor()" (ngModelChange)="dialogos.valor.set($event)" (keydown.enter)="dialogos.responder(true)" autocomplete="off" autofocus />
          }
          <div class="caf-dialogo-acciones">
            <button class="caf-dialogo-cancelar" type="button" (click)="dialogos.responder(false)">Cancelar</button>
            <button class="caf-dialogo-aceptar" type="button" (click)="dialogos.responder(true)">Aceptar</button>
          </div>
        </section>
      </div>
    }
  `,
  styles:[`
    .caf-dialogo-fondo{position:fixed;inset:0;z-index:99999;display:flex;justify-content:center;align-items:center;padding:20px;background:rgba(28,18,12,.56);backdrop-filter:blur(2px)}
    .caf-dialogo{background:#fffdf9;color:#35241a;border:1px solid #e8d0b9;border-radius:22px;box-shadow:0 22px 70px #160c0673;max-width:480px;width:100%;padding:28px;font-family:inherit}
    .caf-dialogo-marca{font-size:11px;font-weight:800;letter-spacing:1.7px;color:#a8754b;margin:0 0 9px}
    .caf-dialogo h2{font-size:24px;font-weight:850;line-height:1.2;margin:0 0 14px}
    .caf-dialogo p:not(.caf-dialogo-marca){font-size:14px;line-height:1.7;color:#6f5b4a;white-space:pre-line;margin:0 0 18px}
    .caf-dialogo label{display:block;margin:12px 0 7px;font-size:12px;font-weight:800}
    .caf-dialogo input{display:block;width:100%;border:1px solid #dcc7b2;border-radius:12px;background:white;padding:12px;color:#35241a;outline-offset:2px}
    .caf-dialogo-acciones{display:flex;justify-content:flex-end;gap:11px;margin-top:24px}
    .caf-dialogo button{border-radius:11px;font-size:13px;font-weight:800;padding:12px 22px;cursor:pointer}
    .caf-dialogo-cancelar{background:white;border:1px solid #ddc5ad;color:#503728}
    .caf-dialogo-aceptar{background:#39281e;color:white;border:1px solid #39281e}
    .caf-dialogo button:focus-visible,.caf-dialogo input:focus-visible{outline:3px solid #c59a6e;outline-offset:2px}
    @media(max-width:420px){.caf-dialogo{padding:21px}.caf-dialogo-acciones{flex-direction:column-reverse}.caf-dialogo button{width:100%}}
  `]
})
export class CaforiaDialogoComponent { readonly dialogos=inject(DialogoService); }
