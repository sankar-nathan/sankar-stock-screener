import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { DataService } from '../core/data.service';
import { EXIT, VERDICT, ZONE, ZONE_ORDER, fmtCr, fmtInr, fmtMetric, fmtNum, fmtPct, signClass } from '../core/labels';
import { Check, Stock } from '../core/models';
import { PRESETS, ScreenState, Strictness, checkResult, defaultState, runScreen } from '../core/screener-logic';
import { Term } from '../ui/term';

type SortKey = 'score' | 'symbol' | 'mcap_cr' | 'price' | 'ret_1y' | 'pe' | 'mos' | 'roe' | 'q';

@Component({
  selector: 'app-screener',
  imports: [RouterLink, Term, NgTemplateOutlet],
  templateUrl: './screener.html',
  styleUrl: './screener.scss',
})
export class Screener {
  readonly data = inject(DataService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);

  readonly V = VERDICT; readonly Z = ZONE; readonly E = EXIT;
  readonly f = { inr: fmtInr, pct: fmtPct, num: fmtNum, cr: fmtCr, cls: signClass, metric: fmtMetric };
  readonly presets = PRESETS;
  readonly zoneOrder = ZONE_ORDER;
  readonly sizes = ['Large', 'Mid', 'Small'];
  readonly strictOpts: { v: Strictness; label: string; hint: string }[] = [
    { v: 1, label: 'Strict', hint: 'must pass every check' },
    { v: 0.75, label: 'Balanced', hint: 'pass 3 out of 4' },
    { v: 0.5, label: 'Relaxed', hint: 'pass half' },
  ];
  readonly stages = [
    { n: 1, label: 'Quality' }, { n: 2, label: 'Sector' }, { n: 3, label: 'Red flags' }, { n: 4, label: 'Price' },
  ];

  readonly tab = signal(1);
  readonly view = signal<0 | 1 | 2 | 3 | 4>(4);   // which funnel step's results to list (0 = starting list)
  readonly st = signal<ScreenState | null>(null);
  readonly sort = signal<{ key: SortKey; dir: 1 | -1 }>({ key: 'score', dir: -1 });
  readonly page = signal(0);
  readonly pageSize = 50;
  readonly sectorView = signal<string>('Banks');
  readonly activePreset = signal<string | null>(null);
  readonly showSectors = signal(false);

  constructor() {
    // initialise once data has loaded, from ?s= (shared link), ?preset= or ?sector=
    effect(() => {
      const rules = this.data.rules();
      if (!rules || untracked(this.st)) return;
      const qp = this.route.snapshot.queryParamMap;
      let st = defaultState(rules);
      const shared = qp.get('s');
      if (shared) {
        try { st = { ...st, ...JSON.parse(decodeURIComponent(escape(atob(shared)))) }; } catch { /* ignore bad link */ }
      }
      const preset = PRESETS.find((p) => p.id === qp.get('preset'));
      if (preset) { st = preset.apply(st); this.activePreset.set(preset.id); }
      const sector = qp.get('sector');
      if (sector) { st = { ...st, sectors: [sector], zones: [...ZONE_ORDER] }; this.sectorView.set(sector); }
      this.st.set(st);
    });
  }

  readonly funnel = computed(() => {
    const st = this.st(), rules = this.data.rules();
    return st && rules ? runScreen(this.data.stocks(), st, rules) : null;
  });

  readonly rows = computed<Stock[]>(() => {
    const fn = this.funnel();
    if (!fn) return [];
    const list = [fn.base, fn.s1, fn.s2, fn.s3, fn.s4][this.view()];
    const { key, dir } = this.sort();
    return [...list].sort((a, b) => {
      const x = a[key] as number | string | null, y = b[key] as number | string | null;
      if (x == null) return 1;
      if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * dir;
    });
  });
  readonly pageRows = computed(() => this.rows().slice(this.page() * this.pageSize, (this.page() + 1) * this.pageSize));
  readonly pages = computed(() => Math.max(1, Math.ceil(this.rows().length / this.pageSize)));

  readonly passRates = computed(() => {
    const fn = this.funnel(), rules = this.data.rules(), st = this.st();
    if (!fn || !rules || !st) return {} as Record<string, string>;
    const out: Record<string, string> = {};
    const all: Check[] = [...rules.universal.default, ...rules.universal.financial,
      ...Object.values(rules.sector_checks).flatMap((s) => s.checks)];
    for (const c of all) {
      const vals = st.s1Values[c.id] ?? st.s2Values[c.id];
      let k = 0, n = 0;
      for (const s of fn.base) { const r = checkResult(s, c, vals); if (r !== null) { n++; if (r) k++; } }
      out[c.id] = n ? `${Math.round((k / n) * 100)}% pass` : 'no data';
    }
    return out;
  });

  readonly sectorRules = computed(() => this.data.rules()?.sector_checks[this.sectorView()] ?? null);
  readonly flagList = computed(() => Object.entries(this.data.rules()?.red_flags ?? {}).map(([id, f]) => ({ id, ...f })));

  // ------------------------------------------------------------------ state helpers
  patch(p: Partial<ScreenState>) {
    this.st.update((s) => (s ? { ...s, ...p } : s));
    this.page.set(0);
    this.activePreset.set(null);
    this.syncUrl();
  }
  toggleIn<K extends 'sectors' | 'sizes' | 's1Off' | 's2Off' | 's3Flags' | 'zones'>(key: K, val: string) {
    const s = this.st();
    if (!s) return;
    const list = s[key] as string[];
    this.patch({ [key]: list.includes(val) ? list.filter((x) => x !== val) : [...list, val] } as Partial<ScreenState>);
  }
  setValue(stage: 1 | 2, id: string, raw: string) {
    const v = parseFloat(raw);
    const s = this.st();
    if (!s || Number.isNaN(v)) return;
    if (stage === 1) this.patch({ s1Values: { ...s.s1Values, [id]: v } });
    else this.patch({ s2Values: { ...s.s2Values, [id]: v } });
  }
  value(stage: 1 | 2, c: Check): number {
    const s = this.st()!;
    return (stage === 1 ? s.s1Values[c.id] : s.s2Values[c.id]) ?? c.value;
  }
  applyPreset(id: string) {
    const rules = this.data.rules();
    const p = PRESETS.find((x) => x.id === id);
    if (!rules || !p) return;
    this.st.set(p.apply(defaultState(rules)));
    this.activePreset.set(id);
    this.page.set(0); this.view.set(4);
    this.syncUrl();
  }
  reset() { const r = this.data.rules(); if (r) { this.st.set(defaultState(r)); this.activePreset.set(null); this.syncUrl(); } }
  setSort(key: SortKey) {
    const s = this.sort();
    this.sort.set({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : key === 'symbol' ? 1 : -1 });
  }
  arrow(key: SortKey) { const s = this.sort(); return s.key === key ? (s.dir === 1 ? ' ▲' : ' ▼') : ''; }

  private syncUrl() {
    const s = this.st();
    if (!s) return;
    const enc = btoa(unescape(encodeURIComponent(JSON.stringify(s))));
    this.router.navigate([], { queryParams: { s: enc }, replaceUrl: true });
  }

  async share() {
    try { await navigator.clipboard.writeText(location.href); this.copied.set(true); setTimeout(() => this.copied.set(false), 2000); } catch { /* ignore */ }
  }
  readonly copied = signal(false);

  exportCsv() {
    const cols: (keyof Stock)[] = ['symbol', 'name', 'sector', 'cap_size', 'price', 'mcap_cr', 'score', 'verdict', 'zone',
      'fair_value', 'buy_below', 'exit', 'pe', 'pb', 'roe', 'roce', 'de', 'sales_cagr', 'eps_cagr', 'ret_1y'];
    const esc = (v: unknown) => (v == null ? '' : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
    const csv = [cols.join(','), ...this.rows().map((r) => cols.map((c) => esc(r[c])).join(','))].join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    a.download = `sankar-screener-screen-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }
}
