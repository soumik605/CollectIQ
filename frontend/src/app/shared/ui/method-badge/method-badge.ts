import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

const KNOWN_METHODS = new Set(['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']);

/** An HTTP method label, coloured by method. Unusual methods are shown in a neutral colour. */
@Component({
  selector: 'app-method-badge',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<span class="badge" [attr.data-method]="known()">{{ method() }}</span>`,
  styles: `
    .badge {
      font-family: var(--font-mono);
      font-size: 0.75rem;
      font-weight: 700;
      color: var(--color-text-muted);
    }

    [data-method='GET'] {
      color: #17703a;
    }
    [data-method='POST'] {
      color: #a15c00;
    }
    [data-method='PUT'] {
      color: #2456d6;
    }
    [data-method='PATCH'] {
      color: #7a3fc2;
    }
    [data-method='DELETE'] {
      color: #b42318;
    }
  `,
})
export class MethodBadge {
  readonly method = input.required<string>();

  protected readonly known = computed(() => {
    const method = this.method().toUpperCase();
    return KNOWN_METHODS.has(method) ? method : null;
  });
}
