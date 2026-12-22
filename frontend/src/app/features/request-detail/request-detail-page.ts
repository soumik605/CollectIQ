import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  forwardRef,
  inject,
  input,
  linkedSignal,
  signal,
} from '@angular/core';
import { rxResource, takeUntilDestroyed } from '@angular/core/rxjs-interop';
import type { Observable } from 'rxjs';

import { type ApiError, toApiError } from '../../core/api/api-error';
import { CollectionChanges } from '../../core/collections/collection-changes';
import type { RequestDetail } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { Icon } from '../../shared/ui/icon/icon';
import { KeyValueTable } from '../../shared/ui/key-value-table/key-value-table';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { MethodBadge } from '../../shared/ui/method-badge/method-badge';
import { RequestChat } from '../request-chat/request-chat';
import { scopeLabel, variablesByName } from '../../shared/ui/variable-text/placeholders';
import { VARIABLE_SOURCE, VariableText } from '../../shared/ui/variable-text/variable-text';
import { type ViewMode, ViewSwitch } from '../../shared/ui/view-switch/view-switch';
import {
  bodyHint,
  headersAsText,
  keyValueRows,
  placeholdersUsed,
  prettyJson,
  scopedVariableRows,
  usedVariableRows,
  variableRows,
} from './request-detail';
import { RequestAuthView } from './request-auth-view';
import { RequestBodyView } from './request-body-view';
import { RequestVersionEditor } from './request-version-editor';

type TabId = 'params' | 'headers' | 'body' | 'auth' | 'scripts' | 'examples' | 'variables';

interface Tab {
  id: TabId;
  label: string;
  /** A count or short hint next to the label; null shows nothing. */
  hint: string | null;
}

const NO_VARIABLES = new Map<string, never>();

/** Descriptions longer than this, or with several lines, start shortened. */
const SHORT_DESCRIPTION_LENGTH = 160;

/** Everything about the selected request, read from the stored collection. */
@Component({
  selector: 'app-request-detail-page',
  imports: [
    DatePipe,
    ErrorMessage,
    Icon,
    KeyValueTable,
    LoadingIndicator,
    MethodBadge,
    RequestAuthView,
    RequestBodyView,
    RequestChat,
    RequestVersionEditor,
    VariableText,
    ViewSwitch,
  ],
  // Placeholders anywhere in this view look up their variables here.
  providers: [{ provide: VARIABLE_SOURCE, useExisting: forwardRef(() => RequestDetailPage) }],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './request-detail-page.html',
  styleUrls: ['./request-detail-page.scss', './request-detail-panels.scss'],
})
export class RequestDetailPage {
  /** From the route; the collection ID is inherited from the parent route. */
  readonly collectionId = input.required<string>();
  readonly requestId = input.required<string>();

  private readonly collectionsService = inject(CollectionsService);
  private readonly changes = inject(CollectionChanges, { optional: true });
  private readonly destroyRef = inject(DestroyRef);

  protected readonly request = rxResource({
    params: () => ({ collectionId: this.collectionId(), requestId: this.requestId() }),
    stream: ({ params }) =>
      this.collectionsService.getRequest(params.collectionId, params.requestId),
  });

  protected readonly error = computed(() => {
    const error = this.request.error();
    return error ? toApiError(error) : undefined;
  });

  private readonly detail = computed<RequestDetail | undefined>(() =>
    this.request.hasValue() ? this.request.value() : undefined,
  );

  /** The variable each placeholder resolves to; read by `app-variable-text`. */
  readonly variablesByName = computed(() => {
    const detail = this.detail();
    return detail ? variablesByName(detail.variables) : NO_VARIABLES;
  });

  /** The version panel and a long description start closed for each request. */
  protected readonly versionOpen = linkedSignal({
    source: this.requestId,
    computation: () => false,
  });
  protected readonly descriptionOpen = linkedSignal({
    source: this.requestId,
    computation: () => false,
  });
  protected readonly descriptionIsLong = computed(() => {
    const description = this.detail()?.description ?? '';
    return description.length > SHORT_DESCRIPTION_LENGTH || description.trim().includes('\n');
  });

  /** The chat panel stays open when another request is selected; each has its own chat. */
  protected readonly chatOpen = signal(false);

  /** Stays on the same tab when another request is selected, to compare requests. */
  protected readonly tab = signal<TabId>('params');
  protected readonly headersMode = signal<ViewMode>('structured');

  protected readonly queryRows = computed(() => keyValueRows(this.detail()?.url?.query ?? []));
  protected readonly pathRows = computed(() => variableRows(this.detail()?.url?.variables ?? []));
  protected readonly headerRows = computed(() =>
    keyValueRows(this.detail()?.headers ?? [], { mask: true }),
  );
  protected readonly headersText = computed(() => headersAsText(this.detail()?.headers ?? []));
  protected readonly scriptGroups = computed(() => {
    const scripts = this.detail()?.scripts ?? [];
    return [
      {
        title: 'Pre-request scripts',
        scripts: scripts.filter((script) => script.listen === 'prerequest'),
      },
      {
        title: 'Post-response scripts (tests)',
        scripts: scripts.filter((script) => script.listen === 'test'),
      },
    ];
  });
  protected readonly examples = computed(() =>
    (this.detail()?.examples ?? []).map((example) => ({
      ...example,
      headerRows: keyValueRows(example.headers),
      shownBody: example.body ? (prettyJson(example.body) ?? example.body) : null,
    })),
  );
  protected readonly placeholders = computed(() => {
    const detail = this.detail();
    return detail ? placeholdersUsed(detail) : [];
  });
  protected readonly usedRows = computed(() =>
    usedVariableRows(this.placeholders(), this.variablesByName()),
  );
  protected readonly scopedRows = computed(() =>
    scopedVariableRows(this.detail()?.variables ?? []),
  );

  protected readonly tabs = computed<Tab[]>(() => {
    const detail = this.detail();
    const count = (n: number) => (n > 0 ? String(n) : null);
    const authLevel = detail?.auth.scope?.level;
    return [
      {
        id: 'params',
        label: 'Params',
        hint: count(this.queryRows().length + this.pathRows().length),
      },
      { id: 'headers', label: 'Headers', hint: count(this.headerRows().length) },
      { id: 'body', label: 'Body', hint: bodyHint(detail?.body ?? null) },
      {
        id: 'auth',
        label: 'Auth',
        hint: authLevel === 'folder' || authLevel === 'collection' ? 'inherited' : null,
      },
      { id: 'scripts', label: 'Scripts', hint: count(detail?.scripts.length ?? 0) },
      { id: 'examples', label: 'Examples', hint: count(detail?.examples.length ?? 0) },
      { id: 'variables', label: 'Variables', hint: count(this.placeholders().length) },
    ];
  });

  protected readonly scopeLabel = scopeLabel;

  /** A change to the request is being saved. */
  protected readonly saving = signal(false);
  protected readonly saveError = signal<ApiError | null>(null);

  protected archive(): void {
    this.save(this.collectionsService.archiveRequest(this.collectionId(), this.requestId()));
  }

  protected restore(): void {
    this.save(this.collectionsService.restoreRequest(this.collectionId(), this.requestId()));
  }

  protected assignVersion(version: string | null): void {
    this.save(
      this.collectionsService.assignVersion(this.collectionId(), this.requestId(), version),
    );
  }

  protected resetVersion(): void {
    this.save(this.collectionsService.resetVersion(this.collectionId(), this.requestId()));
  }

  /** Sends a change, then shows the updated request and tells the collection page. */
  private save(change: Observable<RequestDetail>): void {
    this.saving.set(true);
    this.saveError.set(null);
    change.pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (detail) => {
        this.saving.set(false);
        this.request.set(detail);
        this.changes?.notify();
      },
      error: (error: unknown) => {
        this.saving.set(false);
        this.saveError.set(toApiError(error));
      },
    });
  }

  /** Arrow keys, Home and End move between tabs, as in the WAI-ARIA tabs pattern. */
  protected onTabKeydown(event: KeyboardEvent): void {
    const ids = this.tabs().map((tab) => tab.id);
    const current = ids.indexOf(this.tab());
    let next: number;
    switch (event.key) {
      case 'ArrowRight':
        next = (current + 1) % ids.length;
        break;
      case 'ArrowLeft':
        next = (current - 1 + ids.length) % ids.length;
        break;
      case 'Home':
        next = 0;
        break;
      case 'End':
        next = ids.length - 1;
        break;
      default:
        return;
    }
    event.preventDefault();
    this.tab.set(ids[next]);
    const tabList = (event.currentTarget as HTMLElement).parentElement;
    tabList?.querySelector<HTMLElement>(`#tab-${ids[next]}`)?.focus();
  }
}
