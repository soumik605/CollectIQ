import { ChangeDetectionStrategy, Component, computed, input, signal } from '@angular/core';

import type { RequestBody } from '../../core/collections/collection.models';
import { KeyValueTable } from '../../shared/ui/key-value-table/key-value-table';
import { displayValue } from '../../shared/ui/variable-text/placeholders';
import { VariableText } from '../../shared/ui/variable-text/variable-text';
import { type ViewMode, ViewSwitch } from '../../shared/ui/view-switch/view-switch';
import { bodyAsText, bodyFieldRows, bodyModeLabel, prettyJson } from './request-detail';

/** The request body: a structured view for each body mode, and the raw text. */
@Component({
  selector: 'app-request-body-view',
  imports: [KeyValueTable, VariableText, ViewSwitch],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @let request = body();
    @if (request === null || request.mode === null) {
      <p class="empty">This request has no body.</p>
    } @else {
      <div class="toolbar">
        <span class="mode">{{ modeLabel() }}</span>
        <app-view-switch [(mode)]="mode" />
      </div>
      @if (request.disabled) {
        <p class="note">The body is disabled in Postman, so it is not sent.</p>
      }

      @if (mode() === 'raw') {
        <pre><app-variable-text [text]="rawText()" /></pre>
      } @else {
        @switch (request.mode) {
          @case ('raw') {
            @if (formattedJson(); as json) {
              <pre><app-variable-text [text]="json" /></pre>
            } @else {
              <pre><app-variable-text [text]="request.raw ?? ''" /></pre>
              @if (request.language === 'json') {
                <p class="note">
                  Shown as written: it is not valid JSON until its placeholders are filled in.
                </p>
              }
            }
          }
          @case ('graphql') {
            <h4>Query</h4>
            <pre><app-variable-text [text]="graphqlQuery()" /></pre>
            @if (graphqlVariables()) {
              <h4>Variables</h4>
              <pre><app-variable-text [text]="graphqlVariables()" /></pre>
            }
          }
          @case ('file') {
            <p>
              Sends the file <code>{{ request.file_src ?? '(no file chosen)' }}</code> as the body.
            </p>
          }
          @default {
            @if (request.fields.length === 0) {
              <p class="empty">The form has no fields.</p>
            } @else {
              <app-key-value-table [rows]="fieldRows()" keyLabel="Field" />
            }
          }
        }
      }
    }
  `,
  styleUrl: './request-detail-panels.scss',
})
export class RequestBodyView {
  readonly body = input.required<RequestBody | null>();

  protected readonly mode = signal<ViewMode>('structured');
  protected readonly modeLabel = computed(() => bodyModeLabel(this.body()));
  protected readonly rawText = computed(() => {
    const body = this.body();
    return body ? bodyAsText(body) : '';
  });
  protected readonly formattedJson = computed(() => {
    const raw = this.body()?.raw;
    return raw ? prettyJson(raw) : null;
  });
  protected readonly fieldRows = computed(() => bodyFieldRows(this.body()?.fields ?? []));
  protected readonly graphqlQuery = computed(() => displayValue(this.body()?.graphql?.query));
  protected readonly graphqlVariables = computed(() => {
    const variables = displayValue(this.body()?.graphql?.variables);
    return prettyJson(variables) ?? variables;
  });
}
