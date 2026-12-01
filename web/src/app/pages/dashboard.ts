import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DataService } from '../core/data.service';
import { EXIT, VERDICT, ZONE, fmtCr, fmtInr, fmtNum, fmtPct, signClass } from '../core/labels';
import { PRESETS } from '../core/screener-logic';
import { Spark } from '../ui/charts';
import { Term } from '../ui/term';

@Component({
  selector: 'app-dashboard',
  imports: [RouterLink, Spark, Term],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
})
export class Dashboard {
  readonly data = inject(DataService);
  readonly V = VERDICT; readonly Z = ZONE; readonly E = EXIT;
  readonly f = { inr: fmtInr, pct: fmtPct, num: fmtNum, cr: fmtCr, cls: signClass };
  readonly presets = PRESETS;

  readonly picks = computed(() => this.data.stocks().filter((s) => s.beginner_pick).slice(0, 10));
  readonly sellAlerts = computed(() =>
    this.data.stocks().filter((s) => s.exit === 'sell' || s.exit === 'trim')
      .filter((s) => s.cap_size !== 'Small')
      .sort((a, b) => (b.mcap_cr ?? 0) - (a.mcap_cr ?? 0)).slice(0, 8));

  readonly mood = computed(() => {
    const m = this.data.meta()?.market;
    if (!m) return null;
    const r = m.large_cap_median_ratio;
    const pos = r == null ? 50 : Math.min(Math.max(((r - 0.6) / (1.5 - 0.6)) * 100, 2), 98);
    const zone = m.large_cap_zone ? ZONE[m.large_cap_zone] : null;
    const advice = !r ? '' : r < 0.9 ? 'Large companies look cheap overall: a good period for long-term buying.'
      : r <= 1.1 ? 'Market is fairly priced: invest steadily in parts rather than all at once.'
      : 'Market looks expensive: be patient, buy only real bargains, and keep some cash ready.';
    return { ...m, pos, zone, advice };
  });

  readonly tiles = computed(() =>
    this.data.sectors().map((s) => {
      const r = s.ret_1m ?? 0;
      const bg = r >= 4 ? '#3ddc97' : r >= 1.5 ? '#86e8bd' : r >= 0 ? '#c6efd9' : r > -2 ? '#ffc2b8' : '#ff9a8d';
      return { ...s, bg, big: s.mcap_cr > this.totalMcap() * 0.1 };
    }));
  private totalMcap = computed(() => this.data.sectors().reduce((a, s) => a + s.mcap_cr, 0));

  spark(series: [string, number][]) { return series.map((x) => x[1]); }
}
