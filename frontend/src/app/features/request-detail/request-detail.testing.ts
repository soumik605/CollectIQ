/** A request detail shaped like the backend's response, for specs. */

import type { RequestDetail, Scope } from '../../core/collections/collection.models';

const collection: Scope = { level: 'collection', name: 'Shop API' };
const orders: Scope = { level: 'folder', name: 'Orders' };

export const restoreOrder: RequestDetail = {
  id: 'r-restore',
  collection_id: 'c-1',
  postman_id: null,
  folders: ['Orders', 'Archive'],
  name: 'Restore order',
  description: 'Undo a cancellation.',
  method: 'POST',
  url: {
    raw: '{{baseUrl}}/orders/:orderId/restore?notify={{notify}}',
    host: '{{baseUrl}}',
    path: '/orders/:orderId/restore',
    query: [
      {
        key: 'notify',
        value: '{{notify}}',
        disabled: false,
        description: '(Optional) Email the customer',
        required: false,
      },
    ],
    variables: [
      {
        key: 'orderId',
        value: '42',
        type: null,
        disabled: false,
        description: 'Order ID',
        required: null,
      },
    ],
  },
  headers: [
    {
      key: 'Content-Type',
      value: 'application/json',
      disabled: false,
      description: null,
      required: null,
    },
    { key: 'X-Trace', value: 'on', disabled: true, description: null, required: null },
  ],
  body: {
    mode: 'raw',
    raw: '{"reason":"mistake"}',
    language: 'json',
    fields: [],
    file_src: null,
    graphql: null,
    disabled: false,
  },
  auth: {
    auth: {
      type: 'basic',
      parameters: [
        { key: 'username', value: 'admin', type: 'string' },
        { key: 'password', value: 's3cret-value', type: 'string' },
      ],
    },
    scope: orders,
  },
  scripts: [
    {
      listen: 'prerequest',
      source: "pm.variables.set('startedAt', Date.now());",
      disabled: false,
      scope: collection,
    },
    {
      listen: 'prerequest',
      source: "pm.request.headers.add('X-Area: orders');",
      disabled: false,
      scope: orders,
    },
    {
      listen: 'test',
      source: 'pm.test("ok", () => pm.response.to.have.status(200));',
      disabled: false,
      scope: { level: 'request', name: 'Restore order' },
    },
  ],
  examples: [{ name: 'Restored', status: 'OK', code: 200, headers: [], body: '{"id":42}' }],
  version: {
    value: 'v2',
    assigned: false,
    detected: 'v2',
    source: 'url',
    evidence: 'v2',
  },
  archived_at: null,
  variables: [
    {
      key: 'baseUrl',
      value: 'https://api.shop.test',
      type: 'string',
      disabled: false,
      description: null,
      required: null,
      scope: collection,
      overridden: true,
    },
    {
      key: 'baseUrl',
      value: 'https://orders.shop.test',
      type: null,
      disabled: false,
      description: null,
      required: null,
      scope: orders,
      overridden: false,
    },
  ],
};
