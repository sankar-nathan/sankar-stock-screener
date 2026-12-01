import { Component, computed, input, signal } from '@angular/core';
import { GLOSSARY } from '../core/glossary';

/** A finance word with a plain-language explanation on hover, focus or tap. */
@Component({
  selector: 'app-term',
  template: `
    <span class="wrap" (mouseenter)="open.set(true)" (mouseleave)="open.set(false)">
      <button type="button" class="t" [attr.aria-expanded]="open()" [attr.aria-describedby]="id"
              (click)="open.set(!open())" (focus)="open.set(true)" (blur)="open.set(false)">
        <ng-content />
      </button>
      @if (open() && entry()) {
        <span class="pop" role="tooltip" [id]="id">
          <b>{{ entry()!.term }}</b>
          <span>{{ entry()!.simple }}</span>
          @if (entry()!.good) { <span class="good">{{ entry()!.good }}</span> }
        </span>
      }
    </span>`,
  styles: [`
    .wrap { position: relative; display: inline-block; }
    .t { all: unset; cursor: help; border-bottom: 1px dotted currentColor; }
    .t:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
    .pop { position: absolute; z-index: 50; left: 0; top: calc(100% + 6px); width: 280px; display: flex; flex-direction: column; gap: 6px;
      background: #1d2947; border: 1px solid var(--line-2); border-radius: 10px; padding: 12px 14px; color: var(--text-2);
      font: 400 13px/1.45 Inter, sans-serif; white-space: normal; text-align: left; box-shadow: 0 10px 30px #0008; text-transform: none; letter-spacing: 0; }
    .pop b { color: var(--text); font-weight: 600; }
    .good { color: var(--up); }
  `],
})
export class Term {
  readonly k = input.required<string>();
  readonly open = signal(false);
  readonly entry = computed(() => GLOSSARY[this.k()]);
  readonly id = 'term-' + Math.random().toString(36).slice(2, 9);
}
