export type Verdict = 'strong' | 'average' | 'weak' | 'avoid' | 'unknown';
export type Zone = 'deep_value' | 'buy' | 'fair' | 'expensive' | 'overheated' | 'not_valued';
export type Exit = 'hold' | 'review' | 'trim' | 'sell';

export interface Stock {
  symbol: string; name: string; sector: string; industry: string | null;
  mcap_cr: number | null; cap_size: 'Large' | 'Mid' | 'Small'; price: number; chg_1d: number | null;
  ret_1m: number | null; ret_6m: number | null; ret_1y: number | null; pct_vs_200dma: number | null;
  drawdown_52w: number | null; avg_value_cr: number | null; volatility: number | null; risk: string | null;
  pe: number | null; pb: number | null; div_yield: number | null; roe: number | null; roce: number | null;
  roa: number | null; op_margin: number | null; sales_cagr: number | null; eps_cagr: number | null;
  bv_cagr: number | null; de: number | null; int_cover: number | null; current_ratio: number | null;
  cfo_to_pat: number | null; net_debt_ebitda: number | null; equity_to_assets: number | null;
  profit_consistency: number | null; insider_pct: number | null; financial: boolean; cyclical: boolean;
  q: number | null; g: number | null; s: number | null; v: number | null; m: number | null; score: number | null;
  verdict: Verdict; passed: number; total: number; checks: Record<string, boolean | null>; flags: string[];
  fair_value: number | null; ratio: number | null; mos: number | null; zone: Zone; fv_confidence: string | null;
  buy_below: number | null; trim_above: number | null; trend_ok: boolean | null;
  exit: Exit; exit_reasons: string[]; beginner_pick: boolean; fund_age_days: number | null;
  [key: string]: unknown;
}

export interface AnnualRow { year: string; revenue_cr: number | null; profit_cr: number | null; eps: number | null;
  equity_cr: number | null; debt_cr: number | null; cfo_cr: number | null; }

export type PricePoint = [string, number, number | null]; // date, close, 200-day avg

export interface StockDetail extends Stock {
  annual: AnnualRow[]; pe_hist: { date: string; pe: number }[]; pb_hist: { date: string; pb: number }[];
  about: string; website: string | null; profit_up_years: string | null; years_of_data: number;
  eps_ttm: number | null; bvps: number | null; isin: string | null; valuation_basis: 'pe' | 'pb';
  net_margin: number | null; ev_ebitda: number | null; inst_pct: number | null; high_52w: number | null;
  low_52w: number | null; dma200: number | null; dma50: number | null; deep_value_below: number | null;
  fv_methods: Record<string, number>; zone_reason: string | null; last_date: string;
  prices?: { daily: PricePoint[]; weekly: PricePoint[] };
}

export interface Check { id: string; metric: string; op: 'gte' | 'lte'; value: number; unit: string;
  question: string; why: string; stage?: number; }

export interface Rules {
  version: number;
  sectors: Record<string, { financial: boolean; cyclical: boolean; valuation: 'pe' | 'pb' }>;
  universal: { default: Check[]; financial: Check[] };
  sector_checks: Record<string, { checks: Check[]; not_in_data?: string[] }>;
  red_flags: Record<string, { severity: 'flag' | 'caution'; text: string; nonfin_only?: boolean }>;
  scoring: { weights: Record<string, number> };
  valuation: { zones: { id: Zone; max_ratio: number; label: string; advice: string }[]; trend_ok_vs_200dma: number };
  exit: { overvalued_ratio: number; trend_break_vs_200dma: number;
    personal: { stop_loss_pct: number; trailing_stop_pct: number; target_gain_pct: number } };
}

export interface IndexCard { key: string; name: string; value: number; chg_1d: number; ret_1y: number | null; series: [string, number][]; }

export interface Meta {
  generated_at: string; price_date: string; demo: boolean; sources: string[];
  counts: { listed: number; eligible: number; analysed: number; with_fundamentals: number; excluded?: number };
  market: { large_cap_median_ratio: number | null; large_cap_zone: Zone | null; pct_above_200dma: number;
    advances: number; declines: number; verdicts: Record<string, number>; zones: Record<string, number>; exits: Record<string, number> };
  indices?: IndexCard[];
}

export interface SectorSummary { sector: string; count: number; mcap_cr: number; ret_1m: number | null; ret_1y: number | null;
  chg_1d: number | null; pe_median: number | null; pb_median: number | null; strong: number; buy_zone: number; median_ratio: number | null; }

export interface Excluded { symbol: string; name: string; reason: string; }

export interface Holding { symbol: string; qty: number; price: number; date: string; }
export interface WatchItem { symbol: string; alert: number | null; added: string; }
