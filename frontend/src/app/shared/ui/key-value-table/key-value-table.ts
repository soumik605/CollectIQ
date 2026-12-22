import { ChangeDetectionStrategy, Component, input } from '@angular/core';

import { SecretValue } from '../secret-value/secret-value';

/** One row: a header, query parameter, form field, variable and so on. */
export interface KeyValueRow {
  key: string | null;
  value: string;
  description: string | null;
  /** Shown only when the collection says so; null means it does not say. */
  required: boolean | null;
  disabled: boolean;
  /** Mask the value until the user asks to see it. */
  secret?: boolean;
  /** A short extra note, such as "file" or "overridden". */
  note?: string;
}

/** A table of keys and values, with their descriptions and required/optional markers. */
@Component({
  selector: 'app-key-value-table',
  imports: [SecretValue],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <table>
      <thead>
        <tr>
          <th scope="col">{{ keyLabel() }}</th>
          <th scope="col">Value</th>
          <th scope="col">Description</th>
        </tr>
      </thead>
      <tbody>
        @for (row of rows(); track $index) {
          <tr [class.disabled]="row.disabled">
            <td class="key">
              <code>{{ row.key ?? '(no key)' }}</code>
              @if (row.required === true) {
                <span class="tag required">Required</span>
              } @else if (row.required === false) {
                <span class="tag">Optional</span>
              }
              @if (row.disabled) {
                <span class="tag" title="Unchecked in Postman, so it is not sent">Disabled</span>
              }
              @if (row.note) {
                <span class="tag">{{ row.note }}</span>
              }
            </td>
            <td class="value">
              <code><app-secret-value [value]="row.value" [secret]="row.secret ?? false" /></code>
            </td>
            <td class="description">{{ row.description }}</td>
          </tr>
        }
      </tbody>
    </table>
  `,
  styles: `
    :host {
      display: block;
      overflow-x: auto;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.875rem;
    }

    th {
      padding: var(--space-1) var(--space-2);
      border-bottom: 1px solid var(--color-border);
      color: var(--color-text-muted);
      font-size: 0.75rem;
      font-weight: 600;
      text-align: left;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }

    td {
      padding: var(--space-2);
      border-bottom: 1px solid var(--color-border);
      vertical-align: top;
    }

    tr:last-child td {
      border-bottom: none;
    }

    code {
      font-family: var(--font-mono);
      font-size: 0.8rem;
    }

    .key {
      width: 30%;
      overflow-wrap: anywhere;
    }

    .value {
      width: 35%;
    }

    .description {
      color: var(--color-text-muted);
      white-space: pre-line;
    }

    .tag {
      display: inline-block;
      margin-left: var(--space-1);
      padding: 0 0.35rem;
      border-radius: 999px;
      background: var(--color-bg);
      color: var(--color-text-muted);
      font-size: 0.7rem;
      white-space: nowrap;
    }

    .required {
      background: var(--color-danger-bg);
      color: var(--color-danger);
    }

    .disabled .key code,
    .disabled .value {
      color: var(--color-text-muted);
      text-decoration: line-through;
    }
  `,
})
export class KeyValueTable {
  readonly rows = input.required<readonly KeyValueRow[]>();
  readonly keyLabel = input('Key');
}
