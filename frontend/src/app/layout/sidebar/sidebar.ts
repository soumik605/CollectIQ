import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';

interface NavItem {
  path: string;
  label: string;
}

@Component({
  selector: 'app-sidebar',
  imports: [RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <nav aria-label="Main">
      <ul>
        @for (item of navItems; track item.path) {
          <li>
            <a [routerLink]="item.path" routerLinkActive="active" ariaCurrentWhenActive="page">
              {{ item.label }}
            </a>
          </li>
        }
      </ul>
    </nav>
  `,
  styles: `
    ul {
      margin: 0;
      padding: var(--space-3);
      list-style: none;
    }

    a {
      display: block;
      padding: var(--space-2) var(--space-3);
      border-radius: var(--radius);
      color: var(--color-text);
      text-decoration: none;
    }

    a:hover {
      background: var(--color-surface-hover);
    }

    a.active {
      background: var(--color-primary-soft);
      color: var(--color-primary);
      font-weight: 600;
    }
  `,
})
export class Sidebar {
  protected readonly navItems: readonly NavItem[] = [
    { path: '/collections', label: 'Collections' },
    { path: '/import', label: 'Import collection' },
    { path: '/status', label: 'System status' },
  ];
}
