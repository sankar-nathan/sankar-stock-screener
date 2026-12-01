import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./pages/dashboard').then((m) => m.Dashboard), title: 'Sankar Stock Screener — Indian stock screener for beginners' },
  { path: 'screener', loadComponent: () => import('./pages/screener').then((m) => m.Screener), title: 'Screener · Sankar Stock Screener' },
  { path: 'stock/:symbol', loadComponent: () => import('./pages/stock').then((m) => m.StockPage), title: 'Stock · Sankar Stock Screener' },
  { path: 'my-stocks', loadComponent: () => import('./pages/my-stocks').then((m) => m.MyStocks), title: 'My stocks · Sankar Stock Screener' },
  { path: 'learn', loadComponent: () => import('./pages/learn').then((m) => m.Learn), title: 'Learn · Sankar Stock Screener' },
  { path: '**', redirectTo: '' },
];
