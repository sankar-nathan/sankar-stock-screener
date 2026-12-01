import { Component, computed, input } from '@angular/core';

/** Where today's price sits between "deep value" and "overheated". */
@Component({
  selector: 'app-zone-meter',
  template: `
    <div class="meter" role="img" [attr.aria-label]="'Price is ' + pctText() + ' fair value'">
      @for (z of zones; track z.id) {
        <div class="seg" [style.background]="z.bg" [class.on]="z.id === active()">
          <span class="n">{{ z.label }}</span><span class="r">{{ z.range }}</span>
        </div>
      }
      @if (pos() !== null) {
        <div class="marker" [style.left.%]="pos()"><span class="tag mono" [style.left]="(pos() ?? 50) < 8 ? '0' : (pos() ?? 50) > 92 ? '100%' : '50%'" [style.transform]="(pos() ?? 50) < 8 ? 'none' : (pos() ?? 50) > 92 ? 'translateX(-100%)' : 'translateX(-50%)'">{{ pctText() }}</span></div>
      }
    </div>`,
  styles: [`
    .meter { position: relative; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 3px; padding-top: 30px; }
    .seg { border-radius: 8px; padding: 9px 4px; text-align: center; color: #0b1020; opacity: .45; display: flex; flex-direction: column; }
    .seg.on { opacity: 1; outline: 2px solid #fff; }
    .n { font-weight: 700; font-size: 12px; } .r { font-size: 10.5px; }
    .marker { position: absolute; top: 0; bottom: 0; width: 2px; background: #fff; transform: translateX(-1px); }
    .tag { position: absolute; top: 0; left: 50%; transform: translateX(-50%); background: #fff; color: #0b1020; border-radius: 6px; padding: 1px 7px; font-size: 11px; white-space: nowrap; }
    @media (max-width: 560px) { .r { display: none; } .n { font-size: 10px; } }
  `],
})
export class ZoneMeter {
  readonly ratio = input<number | null>(null);
  readonly active = input<string>('');
  readonly zones = [
    { id: 'deep_value', label: 'Deep value', range: '< −30%', bg: '#3ddc97', lo: 0.5, hi: 0.7 },
    { id: 'buy', label: 'Buy zone', range: '−30…−10%', bg: '#86e8bd', lo: 0.7, hi: 0.9 },
    { id: 'fair', label: 'Fair', range: '±10%', bg: '#f5b83d', lo: 0.9, hi: 1.1 },
    { id: 'expensive', label: 'Expensive', range: '+10…+30%', bg: '#ff9a8d', lo: 1.1, hi: 1.3 },
    { id: 'overheated', label: 'Overheated', range: '> +30%', bg: '#ff7a6b', lo: 1.3, hi: 1.6 },
  ];
  readonly pos = computed(() => {
    const r = this.ratio();
    if (r == null) return null;
    const i = this.zones.findIndex((z) => r <= z.hi) === -1 ? 4 : this.zones.findIndex((z) => r <= z.hi);
    const z = this.zones[i];
    const within = Math.min(Math.max((r - z.lo) / (z.hi - z.lo), 0.04), 0.96);
    return ((i + within) / 5) * 100;
  });
  readonly pctText = computed(() => {
    const r = this.ratio();
    if (r == null) return '';
    const p = (r - 1) * 100;
    return Math.abs(p) < 0.5 ? 'at' : `${Math.abs(p).toFixed(0)}% ${p < 0 ? 'below' : 'above'}`;
  });
}

/** Round 0–100 score. */
@Component({
  selector: 'app-score-ring',
  template: `
    <svg [attr.width]="size()" [attr.height]="size()" viewBox="0 0 120 120" role="img" [attr.aria-label]="'Score ' + (value() ?? 'not available') + ' out of 100'">
      <circle cx="60" cy="60" r="50" fill="none" stroke="#243050" stroke-width="11" />
      <circle cx="60" cy="60" r="50" fill="none" [attr.stroke]="color()" stroke-width="11" stroke-linecap="round"
              [attr.stroke-dasharray]="dash()" transform="rotate(-90 60 60)" />
      <text x="60" y="68" text-anchor="middle" fill="#e6eaf2" font-family="JetBrains Mono, monospace" font-size="28">{{ value() == null ? '—' : value()!.toFixed(0) }}</text>
    </svg>`,
})
export class ScoreRing {
  readonly value = input<number | null>(null);
  readonly size = input(110);
  readonly dash = computed(() => `${((this.value() ?? 0) / 100) * 314} 314`);
  readonly color = computed(() => { const v = this.value() ?? 0; return v >= 70 ? '#3ddc97' : v >= 45 ? '#f5b83d' : '#ff7a6b'; });
}
