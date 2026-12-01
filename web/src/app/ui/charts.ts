import { Component, computed, input, signal } from '@angular/core';
import { PricePoint } from '../core/models';
import { fmtInr } from '../core/labels';

export interface Level { label: string; value: number | null; color: string; }

/** Price line + 200-day average + horizontal buy/fair/sell levels, with a hover read-out. */
@Component({
  selector: 'app-price-chart',
  template: `
    @if (geo(); as g) {
      <svg [attr.viewBox]="'0 0 ' + W + ' ' + H" class="chart" role="img" [attr.aria-label]="'Price chart. ' + summary()"
           (mousemove)="move($event)" (mouseleave)="hover.set(null)">
        @for (t of g.yTicks; track t.v) {
          <line [attr.x1]="P" [attr.x2]="W - 70" [attr.y1]="t.y" [attr.y2]="t.y" stroke="#1f2a46" />
          <text [attr.x]="W - 66" [attr.y]="t.y + 4" class="ax">{{ t.label }}</text>
        }
        @for (t of g.xTicks; track t.x; let first = $first) { <text [attr.x]="t.x" [attr.y]="H - 6" class="ax" [attr.text-anchor]="first ? 'start' : 'middle'">{{ t.label }}</text> }
        @for (l of g.levels; track l.label) {
          <line [attr.x1]="P" [attr.x2]="W - 70" [attr.y1]="l.y" [attr.y2]="l.y" [attr.stroke]="l.color" stroke-dasharray="6 5" stroke-width="1.5" />
          <text [attr.x]="P + 6" [attr.y]="l.y - 6" class="lvl" [attr.fill]="l.color">{{ l.label }} {{ l.text }}</text>
        }
        <path [attr.d]="g.dma" fill="none" stroke="#b79cff" stroke-width="1.5" opacity=".8" />
        <path [attr.d]="g.area" fill="url(#pg)" opacity=".35" />
        <path [attr.d]="g.line" fill="none" stroke="#7fb4ff" stroke-width="2.2" />
        <defs><linearGradient id="pg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#7fb4ff" /><stop offset="1" stop-color="#7fb4ff" stop-opacity="0" /></linearGradient></defs>
        @if (hover(); as h) {
          <line [attr.x1]="h.x" [attr.x2]="h.x" [attr.y1]="P" [attr.y2]="H - 24" stroke="#e6eaf2" opacity=".35" />
          <circle [attr.cx]="h.x" [attr.cy]="h.y" r="4" fill="#7fb4ff" />
          <g [attr.transform]="'translate(' + (h.x > W / 2 ? h.x - 170 : h.x + 10) + ',' + (P + 4) + ')'">
            <rect width="160" height="44" rx="8" fill="#1d2947" stroke="#2e3b60" />
            <text x="10" y="18" class="tip">{{ h.date }}</text>
            <text x="10" y="35" class="tip b">{{ h.price }}</text>
          </g>
        }
      </svg>
      <div class="legend small muted">
        <span><i style="background:#7fb4ff"></i>Price</span><span><i style="background:#b79cff"></i>200-day average</span>
        @for (l of levels(); track l.label) { @if (l.value) { <span><i [style.background]="l.color"></i>{{ l.label }}</span> } }
      </div>
    } @else { <p class="muted small">No price history available.</p> }`,
  styles: [`
    .chart { width: 100%; height: auto; display: block; }
    .ax { fill: #9aa6bf; font: 11px Inter, sans-serif; }
    .lvl { font: 600 11px Inter, sans-serif; }
    .tip { fill: #c9d1e3; font: 11px Inter, sans-serif; } .tip.b { fill: #e6eaf2; font: 600 13px 'JetBrains Mono', monospace; }
    .legend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 6px; }
    .legend i { display: inline-block; width: 12px; height: 3px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
  `],
})
export class PriceChart {
  readonly points = input<PricePoint[]>([]);
  readonly levels = input<Level[]>([]);
  readonly W = 860; readonly H = 280; readonly P = 14;
  readonly hover = signal<{ x: number; y: number; date: string; price: string } | null>(null);

  readonly geo = computed(() => {
    const pts = this.points();
    if (pts.length < 5) return null;
    const { W, H, P } = this;
    const closes = pts.map((p) => p[1]);
    const lv = this.levels().filter((l) => l.value != null) as (Level & { value: number })[];
    let lo = Math.min(...closes), hi = Math.max(...closes);
    // include level lines only if they are within reach, so the price line keeps its detail
    for (const l of lv) if (l.value > lo * 0.6 && l.value < hi * 1.6) { lo = Math.min(lo, l.value); hi = Math.max(hi, l.value); }
    const pad = (hi - lo) * 0.08 || hi * 0.05; lo -= pad; hi += pad;
    const x = (i: number) => P + (i / (pts.length - 1)) * (W - 70 - P);
    const y = (v: number) => P + (1 - (v - lo) / (hi - lo)) * (H - 24 - P);
    const line = pts.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join('');
    const area = `${line}L${x(pts.length - 1)},${H - 24}L${P},${H - 24}Z`;
    const dmaPts = pts.map((p, i) => [i, p[2]] as const).filter(([, v]) => v != null) as [number, number][];
    const dma = dmaPts.map(([i, v], k) => `${k ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
    const yTicks = Array.from({ length: 5 }, (_, k) => lo + ((hi - lo) * k) / 4).map((v) => ({ v, y: y(v), label: fmtInr(v) }));
    const step = Math.max(1, Math.floor(pts.length / 6));
    const xTicks = pts.filter((_, i) => i % step === 0).map((p) => ({ x: x(pts.indexOf(p)),
      label: new Date(p[0]).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' }) }));
    const levels = lv.filter((l) => l.value >= lo && l.value <= hi).map((l) => ({ ...l, y: y(l.value), text: fmtInr(l.value) }));
    return { line, area, dma, yTicks, xTicks, levels, x, y };
  });

  readonly summary = computed(() => {
    const p = this.points();
    return p.length ? `From ${fmtInr(p[0][1])} on ${p[0][0]} to ${fmtInr(p[p.length - 1][1])} on ${p[p.length - 1][0]}.` : '';
  });

  move(e: MouseEvent) {
    const g = this.geo();
    const svg = e.currentTarget as SVGSVGElement;
    if (!g) return;
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * this.W;
    const pts = this.points();
    const i = Math.round(((px - this.P) / (this.W - 70 - this.P)) * (pts.length - 1));
    if (i < 0 || i >= pts.length) return;
    this.hover.set({ x: g.x(i), y: g.y(pts[i][1]), date: new Date(pts[i][0]).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }), price: fmtInr(pts[i][1]) });
  }
}

/** Tiny trend line for cards. */
@Component({
  selector: 'app-spark',
  template: `<svg viewBox="0 0 120 32" width="100%" height="32" aria-hidden="true" preserveAspectRatio="none"><path [attr.d]="d()" fill="none" [attr.stroke]="color()" stroke-width="1.8" /></svg>`,
})
export class Spark {
  readonly values = input<number[]>([]);
  readonly color = input('#7fb4ff');
  readonly d = computed(() => {
    const v = this.values();
    if (v.length < 2) return '';
    const lo = Math.min(...v), hi = Math.max(...v) || 1;
    return v.map((n, i) => `${i ? 'L' : 'M'}${((i / (v.length - 1)) * 120).toFixed(1)},${(30 - ((n - lo) / (hi - lo || 1)) * 28).toFixed(1)}`).join('');
  });
}

/** Simple labelled bars (annual sales / profit). Negative values drawn in red. */
@Component({
  selector: 'app-bars',
  template: `
    <div class="bars" role="img" [attr.aria-label]="label()">
      @for (b of bars(); track b.label) {
        <div class="col">
          <span class="val mono">{{ b.text }}</span>
          <div class="track"><div class="b" [style.height.%]="b.h" [class.neg]="b.neg"></div></div>
          <span class="lab">{{ b.label }}</span>
        </div>
      }
    </div>`,
  styles: [`
    .bars { display: flex; gap: 10px; align-items: stretch; height: 170px; }
    .col { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 0; }
    .track { flex: 1; width: 100%; display: flex; align-items: flex-end; }
    .b { width: 100%; background: var(--info); border-radius: 5px 5px 0 0; min-height: 2px; }
    .b.neg { background: var(--down); }
    .val { font-size: 11px; color: var(--text-2); } .lab { font-size: 11px; color: var(--muted); }
  `],
})
export class Bars {
  readonly data = input<{ label: string; value: number | null }[]>([]);
  readonly label = input('Bar chart');
  readonly bars = computed(() => {
    const d = this.data().filter((x) => x.value != null) as { label: string; value: number }[];
    const max = Math.max(...d.map((x) => Math.abs(x.value)), 1);
    return d.map((x) => ({ label: x.label, h: (Math.abs(x.value) / max) * 100, neg: x.value < 0,
      text: Math.abs(x.value) >= 1000 ? (x.value / 1000).toFixed(1) + 'k' : x.value.toFixed(0) }));
  });
}
