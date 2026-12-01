import { Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { DecimalPipe } from '@angular/common';
import { DataService } from './core/data.service';
import { Stock } from './core/models';
import { VERDICT, ZONE } from './core/labels';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, DecimalPipe],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  readonly data = inject(DataService);
  private router = inject(Router);
  readonly q = signal('');
  readonly active = signal(0);
  readonly results = computed<Stock[]>(() => this.data.search(this.q()));
  readonly missing = computed(() => (this.results().length < 8 ? this.data.searchExcluded(this.q()) : []));
  readonly V = VERDICT; readonly Z = ZONE;
  readonly updated = computed(() => {
    const m = this.data.meta();
    return m ? new Date(m.generated_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  });

  constructor() { this.data.load(); }

  key(e: KeyboardEvent) {
    const n = this.results().length;
    if (e.key === 'ArrowDown') { this.active.set((this.active() + 1) % Math.max(n, 1)); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { this.active.set((this.active() - 1 + n) % Math.max(n, 1)); e.preventDefault(); }
    else if (e.key === 'Enter' && n) { this.go(this.results()[this.active()].symbol); }
    else if (e.key === 'Escape') { this.q.set(''); }
  }
  go(sym: string) {
    this.q.set(''); this.active.set(0);
    this.router.navigate(['/stock', sym]);
  }
}
