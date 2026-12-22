import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import type { ResolvedAuth } from '../../core/collections/collection.models';
import { KeyValueTable } from '../../shared/ui/key-value-table/key-value-table';
import { authParameterRows, authSource, authTypeLabel } from './request-detail';

/** The auth the request is sent with, and where in the collection it is set. */
@Component({
  selector: 'app-request-auth-view',
  imports: [KeyValueTable],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @let auth = resolved().auth;
    <p class="source" [class.inherited]="inherited()">
      @if (auth) {
        <strong>{{ typeLabel() }}</strong> ·
      }
      {{ source() }}
    </p>
    @if (auth?.type === 'noauth') {
      <p class="empty">The request is sent without auth.</p>
    } @else if (auth && auth.parameters.length > 0) {
      <app-key-value-table [rows]="rows()" keyLabel="Setting" />
    } @else if (auth) {
      <p class="empty">No settings are filled in for this auth type.</p>
    }
  `,
  styleUrl: './request-detail-panels.scss',
})
export class RequestAuthView {
  readonly resolved = input.required<ResolvedAuth>();

  protected readonly typeLabel = computed(() => {
    const auth = this.resolved().auth;
    return auth ? authTypeLabel(auth.type) : '';
  });
  protected readonly source = computed(() => authSource(this.resolved()));
  protected readonly inherited = computed(() => {
    const level = this.resolved().scope?.level;
    return level === 'folder' || level === 'collection';
  });
  protected readonly rows = computed(() =>
    authParameterRows(this.resolved().auth?.parameters ?? []),
  );
}
