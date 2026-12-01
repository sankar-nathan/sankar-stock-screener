import { Component, computed, effect, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DataService } from '../core/data.service';
import { EXIT, VERDICT, ZONE, fmtInr, fmtNum, fmtPct, signClass } from '../core/labels';
import { StockDetail } from '../core/models';
import { PortfolioService } from '../core/portfolio.service';
import { Term } from '../ui/term';

@Component({
  selector: 'app-my-stocks',
  imports: [RouterLink, Term],
  templateUrl: './my-stocks.html',
  styleUrl: './my-stocks.scss',
})
export class MyStocks {
  readonly data = inject(DataService);
  readonly pf = inject(PortfolioService);
  readonly V = VERDICT; readonly Z = ZONE; readonly E = EXIT;
  readonly f = { inr: fmtInr, pct: fmtPct, num: fmtNum, cls: signClass };
  private details = signal<Record<string, StockDetail | null>>({});
  readonly msg = signal('');

  constructor() {
    // fetch price history of owned stocks (needed for the trailing-stop rule)
    effect(() => {
      for (const h of this.pf.holdings()) {
        if (!(h.symbol in this.details())) {
          this.data.detail(h.symbol).then((d) => this.details.update((m) => ({ ...m, [h.symbol]: d })));
        }
      }
    });
  }

  readonly rows = computed(() => {
    const rules = this.data.rules();
    const map = this.data.bySymbol();
    return this.pf.holdings().map((h, i) => {
      const s = map.get(h.symbol) ?? null;
      const value = s ? s.price * h.qty : null;
      const cost = h.price * h.qty;
      const gain = s ? (s.price / h.price - 1) * 100 : null;
      const days = Math.floor((Date.now() - new Date(h.date).getTime()) / 86400000);
      const sig = s && rules ? this.pf.signal(h, s, this.details()[h.symbol] ?? null, rules) : null;
      return { i, h, s, value, cost, gain, days, sig };
    });
  });

  readonly totals = computed(() => {
    const r = this.rows();
    const cost = r.reduce((a, x) => a + x.cost, 0);
    const value = r.reduce((a, x) => a + (x.value ?? x.cost), 0);
    return { cost, value, gain: cost ? (value / cost - 1) * 100 : 0, actions: r.filter((x) => x.sig && x.sig.action !== 'hold').length };
  });

  readonly watch = computed(() => {
    const map = this.data.bySymbol();
    return this.pf.watchlist().map((w) => {
      const s = map.get(w.symbol) ?? null;
      const hit = !!(s && w.alert && s.price <= w.alert);
      const inZone = !!(s && (s.zone === 'buy' || s.zone === 'deep_value'));
      return { w, s, hit, inZone };
    });
  });

  setAlert(sym: string, raw: string) { const v = parseFloat(raw); this.pf.setAlert(sym, Number.isFinite(v) && v > 0 ? v : null); }

  download() {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([this.pf.exportJson()], { type: 'application/json' }));
    a.download = 'sankar-screener-my-stocks.json';
    a.click();
  }
  async upload(ev: Event) {
    const file = (ev.target as HTMLInputElement).files?.[0];
    if (!file) return;
    try { this.pf.importJson(await file.text()); this.msg.set('Imported ✓'); }
    catch { this.msg.set('That file could not be read.'); }
  }
}
