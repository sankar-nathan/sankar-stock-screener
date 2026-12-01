import { Component, computed, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { GLOSSARY } from '../core/glossary';

@Component({
  selector: 'app-learn',
  imports: [RouterLink],
  template: `
  <div class="page">
    <header><h1>Stock investing for beginners</h1>
      <p class="muted">The whole method behind Sankar Stock Screener in 7 steps, then every term explained in plain words.</p></header>

    <section class="steps">
      @for (s of steps; track s.t; let i = $index) {
        <article class="card step"><span class="n">{{ i + 1 }}</span><div><h3>{{ s.t }}</h3><p class="small">{{ s.d }}</p></div></article>
      }
    </section>

    <section class="card">
      <h2>Rules of thumb that protect beginners</h2>
      <ul class="rules">
        <li>Invest only money you won't need for at least 3–5 years.</li>
        <li>Own 8–15 stocks across 4+ sectors; no single stock above 10% of your money.</li>
        <li>Buy in parts (3–6 instalments). Nobody can time the exact bottom.</li>
        <li>Prefer large and mid-size companies until you have 2–3 years of experience.</li>
        <li>Write down <i>why</i> you bought. Sell when that reason is no longer true, not when the price wobbles.</li>
        <li>An index fund (Nifty 50) is a perfectly good choice for most of your money; stock picking is for the rest.</li>
      </ul>
    </section>

    <section class="card">
      <div class="gh"><h2>Glossary</h2>
        <label class="sr-only" for="gq">Search glossary</label>
        <input id="gq" class="input" type="search" placeholder="Search a term, e.g. ROE" (input)="q.set($any($event.target).value)"></div>
      <dl class="gloss">
        @for (t of terms(); track t.term) {
          <div class="g"><dt>{{ t.term }}</dt><dd>{{ t.simple }} @if (t.good) { <span class="good">{{ t.good }}</span> }</dd></div>
        }
      </dl>
    </section>
    <a class="btn primary" routerLink="/screener" [queryParams]="{ preset: 'beginner' }">Try it: show me good stocks at a good price →</a>
  </div>`,
  styles: [`
    .steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }
    .step { display: flex; gap: 14px; }
    .n { flex: none; width: 34px; height: 34px; border-radius: 50%; background: var(--accent); color: var(--accent-ink); display: flex; align-items: center; justify-content: center; font: 700 15px var(--head); }
    .step p { color: var(--text-2); margin-top: 4px; }
    .rules { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; color: var(--text-2); }
    .gh { display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
    .gh .input { max-width: 300px; }
    .gloss { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 10px; }
    .g { background: var(--panel-2); border-radius: 10px; padding: 12px 14px; }
    dt { font-weight: 600; } dd { margin: 4px 0 0; color: var(--text-2); font-size: 13px; }
    .good { display: block; color: var(--up); margin-top: 4px; }
  `],
})
export class Learn {
  readonly q = signal('');
  readonly all = Object.values(GLOSSARY).sort((a, b) => a.term.localeCompare(b.term));
  readonly terms = computed(() => {
    const t = this.q().toLowerCase();
    return t ? this.all.filter((x) => (x.term + ' ' + x.simple).toLowerCase().includes(t)) : this.all;
  });
  readonly steps = [
    { t: 'A share = a small piece of a business', d: 'When you buy one share of a company you own a tiny part of it. Over the long run, the share price follows the company’s profits.' },
    { t: 'Pick good businesses first (Gate 1–2)', d: 'Good companies earn high returns on their money (ROE/ROCE), grow sales and profit, keep debt low, and turn profit into real cash. Each sector has its own extra checks.' },
    { t: 'Throw out anything with red flags (Gate 3)', d: 'Losses, negative cash flow, very high debt: one serious warning is enough to skip a stock, however cheap it looks.' },
    { t: 'Then check the price (Gate 4)', d: 'Even a great company is a bad investment at a crazy price. We estimate a fair value and show if today’s price is in the buy zone, fair, or expensive.' },
    { t: 'Buy in parts', d: 'Split your money into 3 purchases over 2–3 months. If the price falls after your first buy, your next buys are cheaper.' },
    { t: 'Know your sell rules before you buy', d: 'Sell some when the price runs far above fair value; exit when the business breaks; don’t sell a strong business just because the price dipped.' },
    { t: 'Review every quarter, not every day', d: 'Companies report results every 3 months. That is when the facts change. Daily price moves are mostly noise.' },
  ];
}
