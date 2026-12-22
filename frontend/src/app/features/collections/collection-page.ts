import { ScrollingModule } from '@angular/cdk/scrolling';
import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  linkedSignal,
  signal,
  untracked,
} from '@angular/core';
import { rxResource, toSignal } from '@angular/core/rxjs-interop';
import { Title } from '@angular/platform-browser';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter, map, startWith } from 'rxjs';

import { toApiError } from '../../core/api/api-error';
import { CollectionChanges } from '../../core/collections/collection-changes';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { Icon } from '../../shared/ui/icon/icon';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { MethodBadge } from '../../shared/ui/method-badge/method-badge';
import {
  ancestorIds,
  buildTree,
  type CollectionTree,
  folderOptions,
  foldersWithMatches,
  methodsIn,
  type SortOrder,
  type TreeRow,
  versionOptions,
  visibleRows,
} from './collection-tree';

/** Height of one tree row in pixels; the virtual scroll viewport needs it. */
export const TREE_ROW_HEIGHT = 32;

/** The version select's "All versions" value; version labels cannot start with "*". */
const ALL_VERSIONS = '*';

@Component({
  selector: 'app-collection-page',
  imports: [
    DatePipe,
    ErrorMessage,
    Icon,
    LoadingIndicator,
    MethodBadge,
    RouterLink,
    RouterLinkActive,
    RouterOutlet,
    ScrollingModule,
  ],
  // Views in the outlet report archived or re-versioned requests here.
  providers: [CollectionChanges],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './collection-page.html',
  styleUrl: './collection-page.scss',
})
export class CollectionPage {
  /** From the route. */
  readonly collectionId = input.required<string>();

  private readonly collectionsService = inject(CollectionsService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  private readonly changes = inject(CollectionChanges);

  protected readonly rowHeight = TREE_ROW_HEIGHT;
  protected readonly allVersions = ALL_VERSIONS;

  protected readonly collection = rxResource({
    params: () => this.collectionId(),
    stream: ({ params }) => this.collectionsService.get(params),
  });
  protected readonly items = rxResource({
    params: () => this.collectionId(),
    stream: ({ params }) => this.collectionsService.getItems(params),
  });
  protected readonly error = computed(() => {
    const error = this.collection.error() ?? this.items.error();
    return error ? toApiError(error) : undefined;
  });

  protected readonly tree = computed(() =>
    this.items.hasValue() ? buildTree(this.items.value()) : null,
  );
  protected readonly methods = computed(() =>
    this.items.hasValue() ? methodsIn(this.items.value()) : [],
  );
  protected readonly folders = computed(() => {
    const tree = this.tree();
    return tree ? folderOptions(tree) : [];
  });
  protected readonly versions = computed(() =>
    this.items.hasValue() ? versionOptions(this.items.value()) : [],
  );
  /** Versions are shown once any request has a known one. */
  protected readonly hasVersions = computed(() =>
    this.versions().some((option) => option.label !== 'Unknown version'),
  );

  /** Whether the panel on the right shows a route, such as a request or the archived list. */
  protected readonly outletActive = signal(false);

  /** The request open in the panel on the right, from the current URL. */
  protected readonly selectedRequestId = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      startWith(null),
      map(() => this.currentRequestId()),
    ),
    { initialValue: null },
  );

  /** Text to find in request names and paths. */
  protected readonly text = signal('');
  protected readonly selectedMethods = signal<ReadonlySet<string>>(new Set());
  protected readonly selectedVersion = signal<string | null>(null);
  protected readonly folderId = signal<string | null>(null);
  protected readonly sort = signal<SortOrder>('collection');

  /** The filters panel and the collection's details stay out of the way until asked for. */
  protected readonly filtersOpen = signal(false);
  protected readonly aboutOpen = signal(false);

  /**
   * Open folders. When a collection loads: its top-level folders and those above the open
   * request. When the same collection reloads after a change, the open folders stay open.
   */
  protected readonly expanded = linkedSignal<CollectionTree | null, ReadonlySet<string>>({
    source: this.tree,
    computation: (tree, previous) => {
      if (!tree) return new Set();
      if (previous?.source) return previous.value;
      return untracked(() => this.initialExpansion(tree));
    },
  });

  protected readonly rows = computed(() => {
    const tree = this.tree();
    if (!tree) return [];
    return visibleRows(tree, this.expanded(), {
      methods: this.selectedMethods(),
      version: this.selectedVersion(),
      text: this.text(),
      folderId: this.folderId(),
      sort: this.sort(),
    });
  });

  /** Filters set in the filters panel; the text filter is visible on its own. */
  protected readonly activeFilterCount = computed(
    () =>
      this.selectedMethods().size +
      (this.selectedVersion() === null ? 0 : 1) +
      (this.folderId() === null ? 0 : 1),
  );

  protected readonly filtering = computed(
    () => this.activeFilterCount() > 0 || this.text().trim() !== '',
  );

  protected readonly anyExpanded = computed(() => this.expanded().size > 0);

  constructor() {
    effect(() => {
      if (this.collection.hasValue()) {
        this.title.setTitle(`${this.collection.value().name} · CollectIQ`);
      }
    });
    // Reloading keeps the current values on screen until the new ones arrive.
    effect(() => {
      if (this.changes.count() === 0) return;
      untracked(() => {
        this.collection.reload();
        this.items.reload();
      });
    });
  }

  protected toggleFolder(folderId: string): void {
    this.expanded.update((expanded) => {
      const next = new Set(expanded);
      if (!next.delete(folderId)) next.add(folderId);
      return next;
    });
  }

  protected expandAll(): void {
    const tree = this.tree();
    if (!tree) return;
    const ids = [...tree.byId.values()]
      .filter((node) => node.item.kind === 'folder')
      .map((node) => node.item.id);
    this.expanded.set(new Set(ids));
  }

  protected collapseAll(): void {
    this.expanded.set(new Set());
  }

  protected toggleAll(): void {
    if (this.anyExpanded()) this.collapseAll();
    else this.expandAll();
  }

  protected onTextInput(event: Event): void {
    this.text.set((event.target as HTMLInputElement).value);
    this.openMatchingFolders();
  }

  protected toggleMethod(method: string): void {
    const methods = new Set(this.selectedMethods());
    if (!methods.delete(method)) methods.add(method);
    this.selectedMethods.set(methods);
    this.openMatchingFolders();
  }

  protected selectVersion(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    this.selectedVersion.set(value === ALL_VERSIONS ? null : value);
    this.openMatchingFolders();
  }

  protected selectFolder(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    this.folderId.set(value === '' ? null : value);
  }

  protected selectSort(event: Event): void {
    this.sort.set((event.target as HTMLSelectElement).value as SortOrder);
  }

  protected clearFilters(): void {
    this.text.set('');
    this.selectedMethods.set(new Set());
    this.selectedVersion.set(null);
    this.folderId.set(null);
  }

  protected trackRow(_index: number, row: TreeRow): string {
    return row.node.item.id;
  }

  /** Open every folder holding a match, so the matches are visible straight away. */
  private openMatchingFolders(): void {
    const tree = this.tree();
    if (!tree) return;
    const filter = {
      methods: this.selectedMethods(),
      version: this.selectedVersion(),
      text: this.text(),
    };
    this.expanded.update((expanded) => new Set([...expanded, ...foldersWithMatches(tree, filter)]));
  }

  private currentRequestId(): string | null {
    // Child routes inherit their parents' parameters, so the deepest route has them all.
    let route = this.router.routerState.snapshot.root;
    while (route.firstChild) route = route.firstChild;
    return route.paramMap.get('requestId');
  }

  private initialExpansion(tree: CollectionTree): Set<string> {
    const topLevelFolders = tree.roots
      .filter((node) => node.item.kind === 'folder')
      .map((node) => node.item.id);
    const selected = this.selectedRequestId();
    return new Set([...topLevelFolders, ...(selected ? ancestorIds(tree, selected) : [])]);
  }
}
