import { Injectable, computed, signal } from '@angular/core';
import { Meta, Rules, SectorSummary, Stock, StockDetail } from './models';

/** Loads the JSON files produced by the daily Python pipeline (served next to the site in /data). */
@Injectable({ providedIn: 'root' })
export class DataService {
  readonly stocks = signal<Stock[]>([]);
  readonly meta = signal<Meta | null>(null);
  readonly rules = signal<Rules | null>(null);
  readonly sectors = signal<SectorSummary[]>([]);
  readonly loading = signal(true);
  readonly error = signal<string | null>(null);

  readonly bySymbol = computed(() => new Map(this.stocks().map((s) => [s.symbol, s])));
  readonly sectorNames = computed(() => [...new Set(this.stocks().map((s) => s.sector))].sort());

  private details = new Map<string, Promise<StockDetail | null>>();
  private started = false;

  load(): void {
    if (this.started) return;
    this.started = true;
    Promise.all([
      this.get<Stock[]>('data/stocks.json'),
      this.get<Meta>('data/meta.json'),
      this.get<Rules>('data/rules.json'),
      this.get<SectorSummary[]>('data/sectors.json'),
    ])
      .then(([stocks, meta, rules, sectors]) => {
        this.stocks.set(stocks);
        this.meta.set(meta);
        this.rules.set(rules);
        this.sectors.set(sectors);
      })
      .catch((e) => this.error.set(String(e?.message ?? e)))
      .finally(() => this.loading.set(false));
  }

  detail(symbol: string): Promise<StockDetail | null> {
    if (!this.details.has(symbol)) {
      const file = symbol.replace(/[^A-Za-z0-9]/g, '_');
      this.details.set(symbol, this.get<StockDetail>(`data/stocks/${file}.json`).catch(() => null));
    }
    return this.details.get(symbol)!;
  }

  search(q: string, limit = 8): Stock[] {
    const t = q.trim().toLowerCase();
    if (!t) return [];
    const starts: Stock[] = [];
    const contains: Stock[] = [];
    for (const s of this.stocks()) {
      const sym = s.symbol.toLowerCase();
      const name = (s.name ?? '').toLowerCase();
      if (sym.startsWith(t) || name.startsWith(t)) starts.push(s);
      else if (sym.includes(t) || name.includes(t)) contains.push(s);
      if (starts.length >= limit) break;
    }
    return [...starts, ...contains].slice(0, limit);
  }

  private async get<T>(url: string): Promise<T> {
    const r = await fetch(url, { cache: 'no-cache' });
    if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
    return r.json() as Promise<T>;
  }
}
