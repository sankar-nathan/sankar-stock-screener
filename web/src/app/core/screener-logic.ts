import { Check, Rules, Stock, Zone } from './models';

export type Strictness = 1 | 0.75 | 0.5;

export interface ScreenState {
  search: string;
  sectors: string[];            // empty = all
  sizes: string[];              // Large / Mid / Small, empty = all
  s1Strict: Strictness;         // share of known checks a stock must pass
  s1Off: string[];              // disabled universal check ids
  s1Values: Record<string, number>;
  s2On: boolean;
  s2Strict: Strictness;
  s2Off: string[];
  s2Values: Record<string, number>;
  s3Flags: string[];            // red flags that remove a stock
  s3MinScore: number;
  zones: Zone[];                // allowed price zones (stage 4)
  s4Trend: boolean;             // require price not far below the 200-day average
  maxDe: number | null;         // optional hard limit on debt-to-equity
  minDividend: number | null;   // optional minimum dividend yield %
}

export function defaultState(rules: Rules): ScreenState {
  return {
    search: '', sectors: [], sizes: [],
    s1Strict: 0.75, s1Off: [], s1Values: {},
    s2On: true, s2Strict: 0.75, s2Off: [], s2Values: {},
    s3Flags: Object.entries(rules.red_flags).filter(([, f]) => f.severity === 'flag').map(([k]) => k),
    s3MinScore: 0,
    zones: ['deep_value', 'buy', 'fair'],
    s4Trend: false, maxDe: null, minDividend: null,
  };
}

export function checkResult(s: Stock, c: Check, override?: number): boolean | null {
  const v = s[c.metric];
  if (typeof v !== 'number' || Number.isNaN(v)) return null;
  const t = override ?? c.value;
  return c.op === 'gte' ? v >= t : v <= t;
}

function passes(s: Stock, checks: Check[], off: string[], values: Record<string, number>, strict: number): boolean {
  let known = 0, ok = 0;
  for (const c of checks) {
    if (off.includes(c.id)) continue;
    const r = checkResult(s, c, values[c.id]);
    if (r === null) continue;
    known++;
    if (r) ok++;
  }
  if (known === 0) return true;          // nothing applicable -> don't punish
  if (known < 2 && checks.length > 2) return false;  // too little data to trust
  return ok / known >= strict - 1e-9;
}

export function universalChecks(s: Stock, rules: Rules): Check[] {
  return s.financial ? rules.universal.financial : rules.universal.default;
}
export function sectorChecks(s: Stock, rules: Rules): Check[] {
  return rules.sector_checks[s.sector]?.checks ?? [];
}

export interface Funnel { base: Stock[]; s1: Stock[]; s2: Stock[]; s3: Stock[]; s4: Stock[]; }

export function runScreen(all: Stock[], st: ScreenState, rules: Rules): Funnel {
  const q = st.search.trim().toLowerCase();
  const base = all.filter((s) =>
    (!st.sectors.length || st.sectors.includes(s.sector)) &&
    (!st.sizes.length || st.sizes.includes(s.cap_size)) &&
    (!q || s.symbol.toLowerCase().includes(q) || (s.name ?? '').toLowerCase().includes(q)) &&
    (st.maxDe == null || (s.financial ? false : s.de != null && s.de <= st.maxDe)) &&
    (st.minDividend == null || (s.div_yield ?? 0) >= st.minDividend));
  const s1 = base.filter((s) => passes(s, universalChecks(s, rules), st.s1Off, st.s1Values, st.s1Strict));
  const s2 = !st.s2On ? s1 : s1.filter((s) => passes(s, sectorChecks(s, rules), st.s2Off, st.s2Values, st.s2Strict));
  const s3 = s2.filter((s) => !s.flags.some((f) => st.s3Flags.includes(f)) && (s.q ?? 0) >= st.s3MinScore && s.verdict !== 'unknown');
  const s4 = s3.filter((s) => st.zones.includes(s.zone) && (!st.s4Trend || s.trend_ok !== false));
  return { base, s1, s2, s3, s4 };
}

export interface Preset { id: string; name: string; hint: string; apply: (st: ScreenState) => ScreenState; }

export const PRESETS: Preset[] = [
  { id: 'beginner', name: 'Beginner buy list', hint: 'Strong large/mid caps in the buy zone with a healthy trend',
    apply: (st) => ({ ...st, sizes: ['Large', 'Mid'], s1Strict: 0.75, s2On: true, s3MinScore: 50, zones: ['deep_value', 'buy'], s4Trend: true }) },
  { id: 'quality', name: 'Quality compounders', hint: 'Passes every quality check, any price',
    apply: (st) => ({ ...st, s1Strict: 1, s2On: true, s2Strict: 1, s3MinScore: 60, zones: ['deep_value', 'buy', 'fair', 'expensive', 'overheated'], s4Trend: false }) },
  { id: 'value', name: 'Good & cheap', hint: 'Decent companies trading below fair value',
    apply: (st) => ({ ...st, s1Strict: 0.5, s3MinScore: 40, zones: ['deep_value', 'buy'], s4Trend: false }) },
  { id: 'debtfree', name: 'Almost debt-free', hint: 'Debt-to-equity at most 0.1',
    apply: (st) => ({ ...st, maxDe: 0.1 }) },
  { id: 'dividend', name: 'Dividend payers', hint: 'Dividend yield of 2.5% or more',
    apply: (st) => ({ ...st, minDividend: 2.5, s1Strict: 0.5 }) },
  { id: 'large', name: 'Large caps only', hint: 'Top 100 companies, steadier for beginners',
    apply: (st) => ({ ...st, sizes: ['Large'] }) },
];
