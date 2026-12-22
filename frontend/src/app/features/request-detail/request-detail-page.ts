import {
  ChangeDetectionStrategy,
  Component,
  computed,
  forwardRef,
  inject,
  input,
  signal,
} from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';

import { toApiError } from '../../core/api/api-error';
import type { RequestDetail } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { KeyValueTable } from '../../shared/ui/key-value-table/key-value-table';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { MethodBadge } from '../../shared/ui/method-badge/method-badge';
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

type TabId = 'params' | 'headers' | 'body' | 'auth' | 'scripts' | 'examples' | 'variables';

interface Tab {
  id: TabId;
  label: string;
  /** A count or short hint next to the label; null shows nothing. */
  hint: string | null;
}

const NO_VARIABLES = new Map<string, never>();

/** Everything about the selected request, read from the stored collection. */
@Component({
  selector: 'app-request-detail-page',
  imports: [
    ErrorMessage,
    KeyValueTable,
    LoadingIndicator,
    MethodBadge,
    RequestAuthView,
    RequestBodyView,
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
