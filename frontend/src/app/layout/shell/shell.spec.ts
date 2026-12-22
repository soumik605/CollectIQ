import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { describe, expect, it } from 'vitest';

import { CollectionsService } from '../../core/collections/collections.service';
import { UserService } from '../../core/users/user.service';
import { Shell } from './shell';

describe('Shell', () => {
  it('renders the sidebar with the current user, the navigation and a content area', async () => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: CollectionsService, useValue: { list: () => of([]) } },
        {
          provide: UserService,
          useValue: {
            getCurrentUser: () =>
              of({ id: '1', email: 'default@collectiq.local', display_name: 'Default User' }),
          },
        },
      ],
    });
    const fixture = TestBed.createComponent(Shell);
    await fixture.whenStable();
    const shell = fixture.nativeElement as HTMLElement;
    const sidebar = shell.querySelector('app-sidebar');

    expect(sidebar?.textContent).toContain('Default User');
    expect(sidebar?.querySelector('nav')?.textContent).toContain('Collections');
    expect(sidebar?.textContent).toContain('System status');
    expect(shell.querySelector('main')).not.toBeNull();
  });
});
