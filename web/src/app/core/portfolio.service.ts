import { Injectable, signal } from '@angular/core';
import { Exit, Holding, Rules, Stock, StockDetail, WatchItem } from './models';

const KEY_H = 'sankar-screener.holdings.v1';
const KEY_W = 'sankar-screener.watchlist.v1';

export interface PersonalSignal { action: Exit; title: string; reasons: string[]; }

/** Your stocks and watchlist, kept only in this browser (localStorage). Nothing is uploaded. */
@Injectable({ providedIn: 'root' })
export class PortfolioService {
  readonly holdings = signal<Holding[]>(this.read(KEY_H));
  readonly watchlist = signal<WatchItem[]>(this.read(KEY_W));

  addHolding(h: Holding) { this.holdings.update((l) => [...l, h]); this.save(); }
  removeHolding(i: number) { this.holdings.update((l) => l.filter((_, k) => k !== i)); this.save(); }

  isWatched(sym: string) { return this.watchlist().some((w) => w.symbol === sym); }
  toggleWatch(sym: string, alert: number | null = null) {
    this.watchlist.update((l) => (l.some((w) => w.symbol === sym) ? l.filter((w) => w.symbol !== sym)
      : [...l, { symbol: sym, alert, added: new Date().toISOString().slice(0, 10) }]));
    this.save();
  }
  setAlert(sym: string, alert: number | null) {
    this.watchlist.update((l) => l.map((w) => (w.symbol === sym ? { ...w, alert } : w)));
    this.save();
  }

  exportJson(): string { return JSON.stringify({ holdings: this.holdings(), watchlist: this.watchlist() }, null, 2); }
  importJson(text: string) {
    const d = JSON.parse(text);
    if (Array.isArray(d.holdings)) this.holdings.set(d.holdings);
    if (Array.isArray(d.watchlist)) this.watchlist.set(d.watchlist);
    this.save();
  }

  /** "When should I sell?" for a stock you own, combining your buy price with the stock's health. */
  signal(h: Holding, s: Stock, d: StockDetail | null, rules: Rules): PersonalSignal {
    const p = rules.exit.personal;
    const gain = (s.price / h.price - 1) * 100;
    const reasons: string[] = [];
    const daily = d?.prices?.daily ?? [];
    const peak = Math.max(h.price, ...daily.filter((x) => x[0] >= h.date).map((x) => x[1]));
    const fromPeak = (s.price / peak - 1) * 100;
    const weakened = s.verdict === 'weak' || s.verdict === 'avoid' || s.exit_reasons.includes('fundamentals_weakening');

    if (s.exit === 'sell') {
      return { action: 'sell', title: 'Consider selling: the business shows serious red flags.', reasons: ['The company no longer passes our safety checks. Prices can keep falling when this happens.'] };
    }
    if (gain <= -p.stop_loss_pct && weakened) {
      return { action: 'sell', title: `Stop-loss: down ${Math.abs(gain).toFixed(0)}% and the business has weakened.`,
        reasons: ['Cutting a loss early protects your capital for better opportunities.'] };
    }
    if (gain >= p.target_gain_pct && (s.exit === 'trim' || (s.ratio ?? 0) > rules.exit.overvalued_ratio)) {
      return { action: 'trim', title: `Up ${gain.toFixed(0)}% and now overvalued: book about 1/3 profit.`,
        reasons: ['Selling a part locks in gains while you keep some exposure if it rises further.'] };
    }
    if (s.exit === 'trim') reasons.push('Price is more than 30% above fair value. Consider booking some profit.');
    if (gain <= -p.stop_loss_pct) reasons.push(`Down ${Math.abs(gain).toFixed(0)}% from your buy price. If the business is still strong (it is, for now), holding is fine. Don't panic-sell.`);
    if (fromPeak <= -p.trailing_stop_pct) reasons.push(`Fell ${Math.abs(fromPeak).toFixed(0)}% from its highest price since you bought. Check whether anything changed in the business.`);
    if (s.exit_reasons.includes('fundamentals_weakening')) reasons.push('Recent results show falling sales or profit, or rising debt.');
    if (s.exit_reasons.includes('trend_break')) reasons.push('Price is well below its 200-day average (a downtrend).');
    if (reasons.length) return { action: s.exit === 'trim' ? 'trim' : 'review', title: s.exit === 'trim' ? 'Book some profit' : 'Review this stock', reasons };
    return { action: 'hold', title: 'Hold: the business is fine and the price is reasonable.', reasons: ['Keep holding. Re-check after each quarterly result.'] };
  }

  private read<T>(k: string): T[] {
    try { return JSON.parse(localStorage.getItem(k) ?? '[]'); } catch { return []; }
  }
  private save() {
    try {
      localStorage.setItem(KEY_H, JSON.stringify(this.holdings()));
      localStorage.setItem(KEY_W, JSON.stringify(this.watchlist()));
    } catch { /* private mode: keep in memory only */ }
  }
}
