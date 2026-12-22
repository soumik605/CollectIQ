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
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter, map, startWith } from 'rxjs';

import { toApiError } from '../../core/api/api-error';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { MethodBadge } from '../../shared/ui/method-badge/method-badge';
import {
  ancestorIds,
  buildTree,
  type CollectionTree,
  folderOptions,
  foldersWithMethods,
  methodsIn,
  type SortOrder,
  type TreeRow,
  visibleRows,
} from './collection-tree';

/** Height of one tree row in pixels; the virtual scroll viewport needs it. */
export const TREE_ROW_HEIGHT = 32;

@Component({
  selector: 'app-collection-page',
  imports: [
    DatePipe,
    ErrorMessage,
    LoadingIndicator,
    MethodBadge,
    RouterLink,
    RouterOutlet,
    ScrollingModule,
  ],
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

  protected readonly rowHeight = TREE_ROW_HEIGHT;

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

  /** The request open in the panel on the right, from the current URL. */
  protected readonly selectedRequestId = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      startWith(null),
      map(() => this.currentRequestId()),
    ),
    { initialValue: null },
  );

  protected readonly selectedMethods = signal<ReadonlySet<string>>(new Set());
  protected readonly folderId = signal<string | null>(null);
  protected readonly sort = signal<SortOrder>('collection');

  /** Open folders. Reset when the collection loads: top-level folders and the open request. */
  protected readonly expanded = linkedSignal<CollectionTree | null, ReadonlySet<string>>({
    source: this.tree,
    computation: (tree) => (tree ? untracked(() => this.initialExpansion(tree)) : new Set()),
  });

  protected readonly rows = computed(() => {
    const tree = this.tree();
    if (!tree) return [];
    return visibleRows(tree, this.expanded(), {
      methods: this.selectedMethods(),
      folderId: this.folderId(),
      sort: this.sort(),
    });
  });

  protected readonly filtering = computed(
    () => this.selectedMethods().size > 0 || this.folderId() !== null,
  );

  constructor() {
    effect(() => {
      if (this.collection.hasValue()) {
        this.title.setTitle(`${this.collection.value().name} · CollectIQ`);
      }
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

  protected toggleMethod(method: string): void {
    const methods = new Set(this.selectedMethods());
    if (!methods.delete(method)) methods.add(method);
    this.selectedMethods.set(methods);

    // Open every folder holding a match, so the matches are visible straight away.
    const tree = this.tree();
    if (tree && methods.size > 0) {
      this.expanded.update(
        (expanded) => new Set([...expanded, ...foldersWithMethods(tree, methods)]),
      );
    }
  }

  protected selectFolder(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    this.folderId.set(value === '' ? null : value);
  }

  protected selectSort(event: Event): void {
    this.sort.set((event.target as HTMLSelectElement).value as SortOrder);
  }

  protected clearFilters(): void {
    this.selectedMethods.set(new Set());
    this.folderId.set(null);
  }

  protected trackRow(_index: number, row: TreeRow): string {
    return row.node.item.id;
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
