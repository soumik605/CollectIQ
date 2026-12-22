import { describe, expect, it } from 'vitest';

import type { ScopedVariable } from '../../../core/collections/collection.models';
import {
  describePlaceholder,
  isOnlyPlaceholders,
  looksSecret,
  placeholderNames,
  splitPlaceholders,
  variablesByName,
} from './placeholders';

function variable(
  key: string,
  value: unknown,
  extra: Partial<ScopedVariable> = {},
): ScopedVariable {
  return {
    key,
    value,
    type: null,
    disabled: false,
    description: null,
    required: null,
    scope: { level: 'collection', name: 'Shop API' },
    overridden: false,
    ...extra,
  };
}

describe('splitPlaceholders', () => {
  it('separates placeholders from plain text, in order', () => {
    expect(splitPlaceholders('{{baseUrl}}/orders/{{ id }}?x=1')).toEqual([
      { text: '{{baseUrl}}', variable: 'baseUrl' },
      { text: '/orders/', variable: null },
      { text: '{{ id }}', variable: 'id' },
      { text: '?x=1', variable: null },
    ]);
  });

  it('leaves text without placeholders whole', () => {
    expect(splitPlaceholders('plain')).toEqual([{ text: 'plain', variable: null }]);
    expect(splitPlaceholders('')).toEqual([]);
  });
});

describe('placeholderNames', () => {
  it('lists each name once, in order of first use', () => {
    expect(placeholderNames(['{{b}} {{a}}', '{{b}}{{$guid}}'])).toEqual(['b', 'a', '$guid']);
  });
});

describe('looksSecret', () => {
  it.each(['password', 'token', 'X-API-Key', 'client_secret', 'Authorization'])(
    'treats %s as secret',
    (key) => {
      expect(looksSecret(key)).toBe(true);
    },
  );

  it.each(['username', 'Content-Type', 'limit'])('does not treat %s as secret', (key) => {
    expect(looksSecret(key)).toBe(false);
  });
});

describe('isOnlyPlaceholders', () => {
  it('is true only for values made of placeholders', () => {
    expect(isOnlyPlaceholders('{{token}}')).toBe(true);
    expect(isOnlyPlaceholders('Bearer {{token}}')).toBe(false);
    expect(isOnlyPlaceholders('')).toBe(false);
  });
});

describe('variablesByName', () => {
  it('uses the nearest enabled definition', () => {
    const byName = variablesByName([
      variable('baseUrl', 'collection'),
      variable('baseUrl', 'folder', { scope: { level: 'folder', name: 'Orders' } }),
      variable('baseUrl', 'off', { disabled: true }),
    ]);

    expect(byName.get('baseUrl')?.value).toBe('folder');
  });
});

describe('describePlaceholder', () => {
  it('says where a value comes from', () => {
    expect(describePlaceholder('baseUrl', variable('baseUrl', 'https://api.test'))).toBe(
      '{{baseUrl}} = “https://api.test”, from the collection “Shop API”',
    );
  });

  it('hides secret values', () => {
    expect(describePlaceholder('apiKey', variable('apiKey', 'abc123'))).not.toContain('abc123');
  });

  it('explains undefined and dynamic variables', () => {
    expect(describePlaceholder('token', undefined)).toContain('not defined in this collection');
    expect(describePlaceholder('$guid', undefined)).toContain('Postman generates');
  });
});
