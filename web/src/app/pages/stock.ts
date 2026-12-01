import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DataService } from '../core/data.service';
import { EXIT, EXIT_REASON, VERDICT, ZONE, buyGuidance, fmtCr, fmtInr, fmtMetric, fmtNum, fmtPct, signClass } from '../core/labels';
import { Check, StockDetail } from '../core/models';
import { PortfolioService } from '../core/portfolio.service';
import { checkResult, sectorChecks, universalChecks } from '../core/screener-logic';
import { Bars, Level, PriceChart } from '../ui/charts';
import { ScoreRing, ZoneMeter } from '../ui/meters';
import { Term } from '../ui/term';

@Component({
  selector: 'app-stock',
  imports: [RouterLink, Term, PriceChart, Bars, ZoneMeter, ScoreRing],
  templateUrl: './stock.html',
  styleUrl: './stock.scss',
})
export class StockPage {
  readonly symbol = input.required<string>();
  readonly data = inject(DataService);
  readonly pf = inject(PortfolioService);
  readonly V = VERDICT; readonly Z = ZONE; readonly E = EXIT; readonly ER = EXIT_REASON;
  readonly f = { inr: fmtInr, pct: fmtPct, num: fmtNum, cr: fmtCr, cls: signClass, metric: fmtMetric };

  readonly d = signal<StockDetail | null>(null);
  readonly missing = signal(false);
  readonly range = signal<'1y' | '5y'>('1y');
  readonly finView = signal<'revenue_cr' | 'profit_cr' | 'eps' | 'cfo_cr'>('profit_cr');
  readonly showAdd = signal(false);
  readonly added = signal(false);

  constructor() {
    effect(() => {
      const sym = this.symbol();
      this.d.set(null); this.missing.set(false); this.added.set(false);
      document.title = `${sym} · Sankar Stock Screener`;
      this.data.detail(sym).then((x) => { if (this.symbol() === sym) { this.d.set(x); this.missing.set(!x); } });
    });
  }

  readonly s = computed(() => this.d() ?? this.data.bySymbol().get(this.symbol()) ?? null);
  readonly guide = computed(() => { const s = this.s(); return s ? buyGuidance(s) : null; });

  readonly checks = computed(() => {
    const s = this.s(), r = this.data.rules();
    if (!s || !r) return { uni: [], sec: [] as ReturnType<typeof this.mk>[], notInData: [] as string[] };
    return {
      uni: universalChecks(s, r).map((c) => this.mk(c)),
      sec: sectorChecks(s, r).map((c) => this.mk(c)),
      notInData: r.sector_checks[s.sector]?.not_in_data ?? [],
    };
  });
  private mk(c: Check) {
    const s = this.s()!;
    return { ...c, val: fmtMetric(s[c.metric], c.unit), ok: checkResult(s, c),
      rule: `${c.op === 'gte' ? 'at least' : 'at most'} ${fmtMetric(c.value, c.unit)}` };
  }

  readonly flags = computed(() => {
    const s = this.s(), r = this.data.rules();
    if (!s || !r) return [];
    return s.flags.map((id) => ({ id, ...(r.red_flags[id] ?? { severity: 'caution', text: id }) }));
  });

  readonly pillars = computed(() => {
    const s = this.s();
    if (!s) return [];
    return [
      { name: 'Quality', v: s.q, tip: 'Returns on capital, margins and cash conversion' },
      { name: 'Growth', v: s.g, tip: 'Sales and profit growth, and how consistent it is' },
      { name: 'Safety', v: s.s, tip: 'Debt, interest cover and price stability' },
      { name: 'Valuation', v: s.v, tip: 'How cheap the price is versus fair value' },
      { name: 'Momentum', v: s.m, tip: '6-month and 1-year price strength' },
    ];
  });

  readonly chartPoints = computed(() => (this.d()?.prices?.[this.range() === '1y' ? 'daily' : 'weekly']) ?? []);
  readonly levels = computed<Level[]>(() => {
    const s = this.s();
    if (!s) return [];
    return [
      { label: 'Buy below', value: s.buy_below, color: '#3ddc97' },
      { label: 'Fair value', value: s.fair_value, color: '#f5b83d' },
      { label: 'Book profit above', value: s.trim_above, color: '#ff7a6b' },
    ];
  });

  readonly methods = computed(() => {
    const d = this.d();
    if (!d?.fv_methods) return [];
    const names: Record<string, string> = {
      own_history: `Its own usual ${d.valuation_basis === 'pb' ? 'P/B' : 'P/E'} over past years`,
      sector: `Typical ${d.valuation_basis === 'pb' ? 'P/B' : 'P/E'} of its sector today`,
      graham: 'Growth formula (Benjamin Graham, adjusted for Indian bond yields)',
      justified_pb: 'What its return on equity justifies (ROE vs 12% expected return)',
    };
    return Object.entries(d.fv_methods).map(([k, v]) => ({ name: names[k] ?? k, v }));
  });

  readonly fin = computed(() => {
    const d = this.d();
    if (!d?.annual) return [];
    return d.annual.map((a) => ({ label: 'FY' + a.year.slice(2, 4), value: a[this.finView()] }));
  });

  readonly sellRules = computed(() => {
    const s = this.s(), r = this.data.rules();
    if (!s || !r) return [];
    const p = r.exit.personal;
    return [
      { when: `Price rises above ${fmtInr(s.trim_above)} (30% over fair value)`, then: 'Sell about 1/3 to book profit. Keep the rest while the business stays strong.' },
      { when: 'The company gets a red flag here (losses, cash problems, too much debt)', then: 'Exit fully. The reason you bought it has changed.' },
      { when: `Price falls ${p.stop_loss_pct}% below your buy price AND quality weakens`, then: 'Stop-loss: sell and move the money to a stronger company.' },
      { when: `Price falls ${p.trailing_stop_pct}% from its highest point since you bought`, then: 'Review: read the latest results. If the business is fine, holding is OK.' },
      { when: 'Price falls but the business is still strong', then: 'Do NOT panic-sell. This is often a chance to add more (stay within your planned amount).' },
    ];
  });

  addHolding(qty: string, price: string, date: string) {
    const q = parseFloat(qty), p = parseFloat(price);
    if (!(q > 0 && p > 0 && date)) return;
    this.pf.addHolding({ symbol: this.symbol(), qty: q, price: p, date });
    this.showAdd.set(false); this.added.set(true);
  }
  jump(id: string) { document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  today() { return new Date().toISOString().slice(0, 10); }
}
