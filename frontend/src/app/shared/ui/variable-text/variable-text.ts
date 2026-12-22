import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  InjectionToken,
  input,
  type Signal,
} from '@angular/core';

import type { ScopedVariable } from '../../../core/collections/collection.models';
import { describePlaceholder, isDynamicVariable, splitPlaceholders } from './placeholders';

/** Where `app-variable-text` looks up the variables its placeholders refer to. */
export interface VariableSource {
  readonly variablesByName: Signal<ReadonlyMap<string, ScopedVariable>>;
}

export const VARIABLE_SOURCE = new InjectionToken<VariableSource>('VARIABLE_SOURCE');

/**
 * Text with its `{{variable}}` placeholders highlighted. Each placeholder's tooltip says where its
 * value comes from, using the nearest `VARIABLE_SOURCE` provider.
 */
@Component({
  selector: 'app-variable-text',
  changeDetection: ChangeDetectionStrategy.OnPush,
  // One line with no spaces between parts: the text is shown with its whitespace preserved.
  template: `@for (part of parts(); track $index) {
    <span [class]="part.kind" [attr.title]="part.title">{{ part.text }}</span>
  }`,
  styles: `
    :host {
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }

    .placeholder {
      border-radius: 3px;
      padding: 0 0.15em;
      background: var(--color-primary-soft);
      color: var(--color-primary);
      cursor: help;
    }

    .undefined {
      background: var(--color-warning-bg);
      color: var(--color-warning);
    }
  `,
})
export class VariableText {
  readonly text = input.required<string>();

  private readonly source = inject(VARIABLE_SOURCE, { optional: true });

  protected readonly parts = computed(() => {
    const variables = this.source?.variablesByName();
    return splitPlaceholders(this.text()).map((part) => {
      if (part.variable === null) return { text: part.text, kind: '', title: null };
      const variable = variables?.get(part.variable);
      const known = variable !== undefined || isDynamicVariable(part.variable);
      return {
        text: part.text,
        kind: known ? 'placeholder' : 'placeholder undefined',
        title: describePlaceholder(part.variable, variable),
      };
    });
  });
}
