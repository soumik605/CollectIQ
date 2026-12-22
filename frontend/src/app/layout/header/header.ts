import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { UserService } from '../../core/users/user.service';

@Component({
  selector: 'app-header',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="header">
      <a class="brand" routerLink="/">CollectIQ</a>
      @if (currentUser.hasValue()) {
        <span class="user">{{ currentUser.value().display_name }}</span>
      }
    </header>
  `,
  styles: `
    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      height: 100%;
      padding: 0 var(--space-4);
    }

    .brand {
      font-size: 1.1rem;
      font-weight: 700;
      color: var(--color-text);
      text-decoration: none;
    }

    .user {
      color: var(--color-text-muted);
    }
  `,
})
export class Header {
  private readonly userService = inject(UserService);

  // The name is a nicety: if loading it fails, the header simply leaves it out.
  protected readonly currentUser = rxResource({ stream: () => this.userService.getCurrentUser() });
}
