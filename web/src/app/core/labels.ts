import { Exit, Stock, Verdict, Zone } from './models';

export type Tone = 'good' | 'warn' | 'bad' | 'info' | 'none';

export const VERDICT: Record<Verdict, { label: string; tone: Tone; short: string }> = {
  strong: { label: 'Strong company', tone: 'good', short: 'Passes most quality checks with no red flags.' },
  average: { label: 'Average company', tone: 'warn', short: 'Passes about half the checks. OK, but not the best.' },
  weak: { label: 'Weak company', tone: 'bad', short: 'Fails most quality checks. Beginners should skip it.' },
  avoid: { label: 'Avoid: red flags', tone: 'bad', short: 'Has a serious warning sign in its numbers.' },
  unknown: { label: 'Not enough data', tone: 'none', short: 'Too few years of data to judge.' },
};

export const ZONE: Record<Zone, { label: string; tone: Tone; short: string }> = {
  deep_value: { label: 'Deep value', tone: 'good', short: 'Price is 30%+ below fair value.' },
  buy: { label: 'Buy zone', tone: 'good', short: 'Price is 10–30% below fair value.' },
  fair: { label: 'Fair price', tone: 'warn', short: 'Price is close to fair value (±10%).' },
  expensive: { label: 'Expensive', tone: 'bad', short: 'Price is 10–30% above fair value.' },
  overheated: { label: 'Overheated', tone: 'bad', short: 'Price is 30%+ above fair value.' },
  not_valued: { label: "Can't value", tone: 'none', short: 'Loss-making or not enough data to estimate fair value.' },
};

export const EXIT: Record<Exit, { label: string; tone: Tone; short: string }> = {
  hold: { label: 'Hold', tone: 'good', short: 'Nothing says sell. Keep holding.' },
  review: { label: 'Review', tone: 'warn', short: 'Something changed. Re-check the business before adding more.' },
  trim: { label: 'Book some profit', tone: 'warn', short: 'Price is far above fair value. Selling a part is sensible.' },
  sell: { label: 'Consider selling', tone: 'bad', short: 'The business shows serious red flags.' },
};

export const EXIT_REASON: Record<string, string> = {
  overvalued: 'Price is more than 30% above fair value',
  quality_broken: 'Serious red flags in the business numbers',
  fundamentals_weakening: 'Business is weakening (falling sales or profit, or rising debt)',
  trend_break: 'Price is more than 15% below its 200-day average, so the trend has broken',
};

export const ZONE_ORDER: Zone[] = ['deep_value', 'buy', 'fair', 'expensive', 'overheated', 'not_valued'];
export const VERDICT_ORDER: Verdict[] = ['strong', 'average', 'weak', 'avoid', 'unknown'];

export interface Guidance { title: string; tone: Tone; steps: string[]; }

/** "Is it the right time to buy?" in plain words. */
export function buyGuidance(s: Stock): Guidance {
  const inr = (v: number | null) => (v == null ? '—' : '₹' + fmtNum(v, v < 100 ? 1 : 0));
  if (s.verdict === 'avoid' || s.verdict === 'weak')
    return { title: 'Skip it. The company is not good enough, at any price.', tone: 'bad',
      steps: ['A cheap price cannot fix a weak business.', 'Use the screener to find a stronger company in the same sector.'] };
  if (s.verdict === 'unknown')
    return { title: 'Not enough data. Study it before buying.', tone: 'none',
      steps: ['Read the last 2 annual reports, or choose a company with a longer track record.'] };
  if (s.zone === 'not_valued')
    return { title: 'Fair value cannot be estimated. Beginners should skip.', tone: 'none',
      steps: ['The company is loss-making or has too little data, so we cannot tell if the price is fair.'] };
  const caution = s.verdict === 'average' ? 'Average quality: keep this position small (under 5% of your money).' : 'Keep any one stock under 5–10% of your total investments.';
  const buyBelow = `Buy-zone price: below ${inr(s.buy_below)}.`;
  if ((s.zone === 'deep_value' || s.zone === 'buy') && s.fv_confidence === 'low')
    return { title: 'Looks cheap, but our fair-value estimate is unreliable here.', tone: 'warn',
      steps: ['Verify the profit and book value on Screener.in first.', 'If the numbers match and you still like the business, buy only a small first part.', caution] };
  if (s.zone === 'deep_value' || s.zone === 'buy') {
    if (s.trend_ok === false)
      return { title: 'Cheap, but the price is still falling. Start small.', tone: 'warn',
        steps: ['Buy only the first 1/3 now.', 'Add the rest once the price holds above its 200-day average.', buyBelow, caution] };
    return { title: 'Good time to start buying, in parts.', tone: 'good',
      steps: ['Buy in 3 parts: 1/3 now, 1/3 after ~1 month, 1/3 after ~2 months.', buyBelow, caution] };
  }
  if (s.zone === 'fair')
    return { title: 'Fair price. OK to buy slowly, but there is no discount.', tone: 'warn',
      steps: ['Spread purchases over 4–6 months (like a SIP).', `You get a better deal ${buyBelow.toLowerCase().replace('buy-zone price: ', '')}`, caution] };
  return { title: 'Too expensive right now. Wait.', tone: 'bad',
    steps: ['Add it to your watchlist with an alert price.', `It becomes attractive ${buyBelow.toLowerCase().replace('buy-zone price: ', '')}`,
      'Good companies often get cheaper during market corrections.'] };
}

// ------------------------------------------------------------------ formatting
export function fmtNum(v: number | null | undefined, d = 1): string {
  if (v == null || Number.isNaN(v)) return '—';
  return v.toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
}
export function fmtPct(v: number | null | undefined, d = 1, sign = false): string {
  if (v == null || Number.isNaN(v)) return '—';
  return (sign && v > 0 ? '+' : '') + fmtNum(v, d) + '%';
}
export function fmtInr(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  return '₹' + fmtNum(v, v < 100 ? 2 : v < 1000 ? 1 : 0);
}
export function fmtCr(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  if (v >= 100000) return '₹' + fmtNum(v / 100000, 2) + ' L Cr';
  return '₹' + fmtNum(v, 0) + ' Cr';
}
export function fmtMetric(v: unknown, unit: string): string {
  if (typeof v !== 'number') return '—';
  if (unit === '%') return fmtPct(v);
  if (unit === 'x') return fmtNum(v, v >= 10 ? 0 : 2) + '×';
  if (unit === '₹ Cr') return fmtCr(v);
  return fmtNum(v);
}
export function signClass(v: number | null | undefined): string {
  return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '';
}
