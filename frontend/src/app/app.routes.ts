import type { Routes } from '@angular/router';

import { Shell } from './layout/shell/shell';

export const routes: Routes = [
  {
    path: '',
    component: Shell,
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'collections' },
      {
        path: 'collections',
        title: 'Collections · CollectIQ',
        loadComponent: () =>
          import('./features/collections/collections-page').then(
            (module) => module.CollectionsPage,
          ),
      },
      {
        path: 'collections/:collectionId',
        title: 'Collection · CollectIQ',
        loadComponent: () =>
          import('./features/collections/collection-page').then((module) => module.CollectionPage),
        children: [
          {
            path: 'requests/:requestId',
            loadComponent: () =>
              import('./features/collections/request-overview-panel').then(
                (module) => module.RequestOverviewPanel,
              ),
          },
        ],
      },
      {
        path: 'import',
        title: 'Import collection · CollectIQ',
        loadComponent: () =>
          import('./features/import/import-page').then((module) => module.ImportPage),
      },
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
