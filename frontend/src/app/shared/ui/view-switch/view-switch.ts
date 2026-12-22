import { ChangeDetectionStrategy, Component, model } from '@angular/core';

export type ViewMode = 'structured' | 'raw';

/** Switches a panel between a structured view (tables, formatted JSON) and the raw text. */
@Component({
  selector: 'app-view-switch',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="switch" role="group" aria-label="View">
      <button
        type="button"
        [attr.aria-pressed]="mode() === 'structured'"
        (click)="mode.set('structured')"
      >
        Structured
      </button>
      <button type="button" [attr.aria-pressed]="mode() === 'raw'" (click)="mode.set('raw')">
        Raw
      </button>
    </div>
  `,
  styles: `
    .switch {
      display: inline-flex;
    }

    button {
      padding: 0.1rem var(--space-3);
      font-size: 0.8rem;

      &:first-child {
        border-radius: var(--radius) 0 0 var(--radius);
      }

      &:last-child {
        margin-left: -1px;
        border-radius: 0 var(--radius) var(--radius) 0;
      }

      &[aria-pressed='true'] {
        border-color: var(--color-primary);
        background: var(--color-primary-soft);
        color: var(--color-primary);
        position: relative;
      }
    }
  `,
})
export class ViewSwitch {
  readonly mode = model<ViewMode>('structured');
}
