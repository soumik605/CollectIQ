import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink, RouterLinkActive } from '@angular/router';

import { CollectionListChanges } from '../../core/collections/collection-list-changes';
import { CollectionsService } from '../../core/collections/collections.service';
import { UserService } from '../../core/users/user.service';
import { Icon, type IconName } from '../../shared/ui/icon/icon';

interface NavItem {
  path: string;
  label: string;
  icon: IconName;
}

/** Remembers whether the sidebar is collapsed between visits. */
export const SIDEBAR_COLLAPSED_KEY = 'collectiq.sidebar-collapsed';

/** The app's navigation: main pages, a quick switch between collections, and the user. */
@Component({
  selector: 'app-sidebar',
  imports: [Icon, RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '[class.collapsed]': 'collapsed()' },
  template: `
    <div class="top">
      <a class="brand" routerLink="/" aria-label="CollectIQ home">
        <span class="logo" aria-hidden="true">C</span>
        <span class="label">CollectIQ</span>
      </a>
      <button
        type="button"
        class="icon-button toggle"
        [attr.aria-label]="collapsed() ? 'Expand sidebar' : 'Collapse sidebar'"
        [attr.aria-expanded]="!collapsed()"
        [title]="collapsed() ? 'Expand sidebar' : 'Collapse sidebar'"
        (click)="toggle()"
      >
        <app-icon name="panel" [size]="18" />
      </button>
    </div>

    <nav aria-label="Main">
      <ul class="nav">
        @for (item of navItems; track item.path) {
          <li>
            <a
              class="nav-link"
              [routerLink]="item.path"
              routerLinkActive="active"
              ariaCurrentWhenActive="page"
              [title]="collapsed() ? item.label : ''"
            >
              <app-icon [name]="item.icon" [size]="18" />
              <span class="label">{{ item.label }}</span>
            </a>
          </li>
        }
      </ul>

      @if (!collapsed() && collections().length > 0) {
        <p class="section-title" id="sidebar-collections">Your collections</p>
        <ul class="collections" aria-labelledby="sidebar-collections">
          @for (collection of collections(); track collection.id) {
            <li>
              <a
                class="collection-link"
                [routerLink]="['/collections', collection.id]"
                routerLinkActive="active"
                [title]="collection.name"
              >
                <span class="dot" aria-hidden="true"></span>
                <span class="label">{{ collection.name }}</span>
              </a>
            </li>
          }
        </ul>
      }
    </nav>

    <div class="bottom">
      <a
        class="nav-link"
        routerLink="/status"
        routerLinkActive="active"
        ariaCurrentWhenActive="page"
        [title]="collapsed() ? 'System status' : ''"
      >
        <app-icon name="status" [size]="18" />
        <span class="label">System status</span>
      </a>
      @if (userName(); as name) {
        <div class="user" [title]="collapsed() ? name : ''">
          <span class="avatar" aria-hidden="true">{{ initials() }}</span>
          <span class="label">{{ name }}</span>
        </div>
      }
    </div>
  `,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      gap: var(--space-4);
      position: sticky;
      top: 0;
      width: 15rem;
      height: 100vh;
      padding: var(--space-3);
      border-right: 1px solid var(--color-border);
      background: var(--color-surface);
      overflow: hidden;
      transition: width var(--transition);
    }

    :host(.collapsed) {
      width: 3.75rem;
    }

    .top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: var(--space-2);
      min-height: 2.25rem;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: var(--space-2);
      min-width: 0;
      color: var(--color-text);
      font-weight: 700;
      text-decoration: none;
    }

    .logo {
      display: grid;
      flex: none;
      place-items: center;
      width: 1.75rem;
      height: 1.75rem;
      border-radius: var(--radius);
      background: var(--color-primary);
      color: #fff;
      font-size: 0.9rem;
    }

    // Collapsed: the brand gives way to the toggle, which takes its place.
    :host(.collapsed) .brand {
      display: none;
    }

    :host(.collapsed) .top {
      justify-content: center;
    }

    .label {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    :host(.collapsed) .label {
      display: none;
    }

    nav {
      display: flex;
      flex: 1;
      flex-direction: column;
      min-height: 0;
    }

    ul {
      margin: 0;
      padding: 0;
      list-style: none;
    }

    .nav {
      display: grid;
      gap: 2px;
    }

    .nav-link,
    .collection-link {
      display: flex;
      align-items: center;
      gap: var(--space-3);
      min-width: 0;
      padding: 0.45rem var(--space-2);
      border-radius: var(--radius);
      color: var(--color-text-muted);
      font-size: 0.9rem;
      font-weight: 500;
      text-decoration: none;
      transition:
        background-color var(--transition),
        color var(--transition);

      &:hover {
        background: var(--color-surface-hover);
        color: var(--color-text);
      }
    }

    :host(.collapsed) .nav-link {
      justify-content: center;
    }

    .nav-link.active {
      background: var(--color-primary-soft);
      color: var(--color-primary);
    }

    .section-title {
      margin: var(--space-5) 0 var(--space-1);
      padding: 0 var(--space-2);
      color: var(--color-text-subtle);
      font-size: 0.7rem;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }

    .collections {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
    }

    .collection-link {
      gap: var(--space-2);
      padding-block: 0.35rem;
      font-size: 0.85rem;
      font-weight: 400;
    }

    .collection-link.active {
      color: var(--color-text);
      font-weight: 600;

      .dot {
        background: var(--color-primary);
      }
    }

    .dot {
      flex: none;
      width: 6px;
      height: 6px;
      margin: 0 6px;
      border-radius: 50%;
      background: var(--color-border-strong);
      transition: background-color var(--transition);
    }

    .bottom {
      display: grid;
      gap: var(--space-2);
      padding-top: var(--space-3);
      border-top: 1px solid var(--color-border);
    }

    .user {
      display: flex;
      align-items: center;
      gap: var(--space-2);
      min-width: 0;
      padding: 0 var(--space-1);
      color: var(--color-text-muted);
      font-size: 0.85rem;
    }

    :host(.collapsed) .user {
      justify-content: center;
    }

    .avatar {
      display: grid;
      flex: none;
      place-items: center;
      width: 1.75rem;
      height: 1.75rem;
      border-radius: 50%;
      background: var(--color-surface-hover);
      color: var(--color-text);
      font-size: 0.7rem;
      font-weight: 600;
    }
  `,
})
export class Sidebar {
  private readonly collectionsService = inject(CollectionsService);
  private readonly userService = inject(UserService);
  private readonly listChanges = inject(CollectionListChanges);

  protected readonly navItems: readonly NavItem[] = [
    { path: '/collections', label: 'Collections', icon: 'collections' },
    { path: '/import', label: 'Import collection', icon: 'import' },
  ];

  protected readonly collapsed = signal(readCollapsed());

  // The list and the name are conveniences: if loading them fails, the sidebar leaves them out.
  private readonly collectionList = rxResource({
    params: () => this.listChanges.count(),
    stream: () => this.collectionsService.list(),
  });
  protected readonly collections = computed(() =>
    this.collectionList.hasValue() ? this.collectionList.value() : [],
  );

  private readonly currentUser = rxResource({ stream: () => this.userService.getCurrentUser() });
  protected readonly userName = computed(() =>
    this.currentUser.hasValue() ? this.currentUser.value().display_name : null,
  );
  protected readonly initials = computed(() => initialsOf(this.userName() ?? ''));

  protected toggle(): void {
    const collapsed = !this.collapsed();
    this.collapsed.set(collapsed);
    try {
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(collapsed));
    } catch {
      // Storage can be unavailable, such as in some private windows; the choice then lasts
      // until the page is reloaded.
    }
  }
}

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === 'true';
  } catch {
    return false;
  }
}

/** "Default User" → "DU": the first letters of the first two words. */
export function initialsOf(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('');
}
