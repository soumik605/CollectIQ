import type { Routes } from '@angular/router';

import { Shell } from './layout/shell/shell';

export const routes: Routes = [
  {
    path: '',
    component: Shell,
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'status' },
      {
        path: 'status',
        title: 'System status · CollectIQ',
        loadComponent: () =>
          import('./features/status/status-page').then((module) => module.StatusPage),
      },
    ],
  },
  { path: '**', redirectTo: '' },
];
