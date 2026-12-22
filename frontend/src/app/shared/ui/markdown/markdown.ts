import {
  ChangeDetectionStrategy,
  Component,
  computed,
  input,
  ViewEncapsulation,
} from '@angular/core';
import { marked } from 'marked';

/**
 * Markdown, such as a chat answer, shown as HTML.
 *
 * Angular sanitizes the HTML bound to `innerHTML`, so scripts, event handlers and unsafe links
 * in the text are removed.
 */
@Component({
  selector: 'app-markdown',
  changeDetection: ChangeDetectionStrategy.OnPush,
  // The generated HTML is not part of this template, so its styles cannot be scoped.
  encapsulation: ViewEncapsulation.None,
  template: `<div class="markdown" [innerHTML]="html()"></div>`,
  styles: `
    app-markdown {
      display: block;
      min-width: 0;
    }

    .markdown {
      overflow-wrap: anywhere;

      > :first-child {
        margin-top: 0;
      }

      > :last-child {
        margin-bottom: 0;
      }

      p,
      ul,
      ol,
      pre,
      table,
      blockquote {
        margin: 0 0 var(--space-3);
      }

      ul,
      ol {
        padding-left: var(--space-5);
      }

      li + li {
        margin-top: var(--space-1);
      }

      h1,
      h2,
      h3,
      h4 {
        margin: var(--space-4) 0 var(--space-2);
        font-size: 0.95rem;
        font-weight: 650;
      }

      code {
        padding: 0.05rem 0.3rem;
        border-radius: 4px;
        background: var(--color-surface-hover);
        font-family: var(--font-mono);
        font-size: 0.82rem;
      }

      pre {
        padding: var(--space-3);
        overflow-x: auto;
        border: 1px solid var(--color-border);
        border-radius: var(--radius);
        background: var(--color-bg);

        code {
          padding: 0;
          background: none;
          white-space: pre;
        }
      }

      table {
        border-collapse: collapse;
        font-size: 0.85rem;
      }

      th,
      td {
        padding: var(--space-1) var(--space-2);
        border: 1px solid var(--color-border);
        text-align: left;
      }

      blockquote {
        padding-left: var(--space-3);
        border-left: 3px solid var(--color-border-strong);
        color: var(--color-text-muted);
      }
    }
  `,
})
export class Markdown {
  readonly text = input.required<string>();

  protected readonly html = computed(() => marked.parse(this.text(), { async: false }));
}
