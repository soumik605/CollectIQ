import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { Header } from '../header/header';
import { Sidebar } from '../sidebar/sidebar';

/** The app frame: header on top, navigation on the left, the current page in the content area. */
@Component({
  selector: 'app-shell',
  imports: [Header, Sidebar, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <app-header class="header" />
    <app-sidebar class="sidebar" />
    <main class="content">
      <router-outlet />
    </main>
  `,
  styles: `
    :host {
      display: grid;
      grid-template-areas:
        'header header'
        'sidebar content';
      grid-template-rows: 3.5rem 1fr;
      grid-template-columns: 15rem 1fr;
      min-height: 100vh;
    }

    .header {
      grid-area: header;
      border-bottom: 1px solid var(--color-border);
      background: var(--color-surface);
    }

    .sidebar {
      grid-area: sidebar;
      border-right: 1px solid var(--color-border);
      background: var(--color-surface);
    }

    .content {
      grid-area: content;
      padding: var(--space-6);
      overflow: auto;
    }
  `,
})
export class Shell {}
