import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { Sidebar } from '../sidebar/sidebar';

/** The app frame: navigation on the left, the current page beside it. */
@Component({
  selector: 'app-shell',
  imports: [Sidebar, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <app-sidebar />
    <main class="content">
      <router-outlet />
    </main>
  `,
  styles: `
    :host {
      display: grid;
      grid-template-columns: auto minmax(0, 1fr);
      min-height: 100vh;
    }

    .content {
      min-width: 0;
      padding: var(--space-6);
    }
  `,
})
export class Shell {}
