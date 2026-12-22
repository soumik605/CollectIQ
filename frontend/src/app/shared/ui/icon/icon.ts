import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/** Line icons on a 24×24 grid, drawn with a 1.75px stroke. Each is one or more SVG paths. */
const ICONS = {
  archive: ['M3 4h18v4H3z', 'M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8', 'M10 12h4'],
  chat: ['M21 12a8 8 0 0 1-11.6 7.1L4 21l1.9-5.4A8 8 0 1 1 21 12Z'],
  'chevron-right': ['m9 6 6 6-6 6'],
  close: ['M18 6 6 18', 'M6 6l12 12'],
  collapse: ['m7 20 5-5 5 5', 'm7 4 5 5 5-5'],
  collections: ['M12 3 3 8l9 5 9-5-9-5Z', 'm3 13 9 5 9-5'],
  expand: ['m7 15 5 5 5-5', 'm7 9 5-5 5 5'],
  filter: ['M4 6h16', 'M7 12h10', 'M10 18h4'],
  import: ['M12 15V3', 'm7 8 5-5 5 5', 'M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4'],
  info: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z', 'M12 11v5', 'M12 8h.01'],
  panel: ['M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z', 'M9 3v18'],
  play: ['M7 4v16l13-8Z'],
  pointer: ['M5 4l6.5 16 2.4-6.6L20.5 11Z'],
  send: ['M21 3 10 14', 'M21 3l-6.5 18-4.5-7-7-4.5Z'],
  search: ['M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z', 'm20 20-4-4'],
  status: ['M3 12h4l3-8 4 16 3-8h4'],
  trash: ['M4 7h16', 'M9 7V4h6v3', 'M6 7l1 13h10l1-13'],
} as const satisfies Record<string, readonly string[]>;

export type IconName = keyof typeof ICONS;

/** A decorative icon: it inherits the text colour and is hidden from screen readers. */
@Component({
  selector: 'app-icon',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <svg
      viewBox="0 0 24 24"
      [attr.width]="size()"
      [attr.height]="size()"
      fill="none"
      stroke="currentColor"
      stroke-width="1.75"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      @for (path of paths(); track $index) {
        <path [attr.d]="path" />
      }
    </svg>
  `,
  styles: `
    :host {
      display: inline-flex;
      flex: none;
    }
  `,
})
export class Icon {
  readonly name = input.required<IconName>();
  /** Width and height in pixels. */
  readonly size = input(16);

  protected readonly paths = computed(() => ICONS[this.name()]);
}
