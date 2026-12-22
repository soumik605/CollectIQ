import { describe, expect, it } from 'vitest';

import type { CollectionItem } from '../../core/collections/collection.models';
import {
  ancestorIds,
  buildTree,
  folderOptions,
  foldersWithMatches,
  methodsIn,
  type TreeView,
  UNKNOWN_VERSION,
  versionOptions,
  visibleRows,
} from './collection-tree';

function folder(id: string, parent: string | null, position: number): CollectionItem {
  return {
    id,
    parent_id: parent,
    kind: 'folder',
    position,
    name: id,
    method: null,
    path: null,
    version: null,
  };
}

function request(
  id: string,
  parent: string | null,
  position: number,
  method: string,
  version: string | null = null,
): CollectionItem {
  return {
    id,
    parent_id: parent,
    kind: 'request',
    position,
    name: id,
    method,
    path: `/${id}`,
    version,
  };
}

// Shuffled on purpose: the API returns items in no particular order.
const items: CollectionItem[] = [
  request('Cancel order', 'Orders', 2, 'DELETE'),
  folder('Admin', null, 2),
  request('List orders', 'Orders', 0, 'GET', 'v2'),
  folder('Orders', null, 0),
  request('Health check', null, 1, 'GET'),
  folder('Archive', 'Orders', 1),
  request('Restore order', 'Archive', 0, 'POST', 'v2'),
  folder('Empty', 'Archive', 1),
  request('Import products', 'Admin', 0, 'PUT', 'v1'),
  request('Add product', 'Admin', 1, 'POST', 'v1'),
];

const everything: TreeView = {
  methods: new Set(),
  version: null,
  text: '',
  folderId: null,
  sort: 'collection',
};
const allFolders = new Set(['Orders', 'Archive', 'Empty', 'Admin']);

function render(view: TreeView = everything, expanded: ReadonlySet<string> = allFolders) {
  return visibleRows(buildTree(items), expanded, view).map(
    (row) => `${'  '.repeat(row.depth)}${row.node.item.name}`,
  );
}

describe('buildTree and visibleRows', () => {
  it('rebuild the hierarchy in collection order', () => {
    expect(render()).toEqual([
      'Orders',
      '  List orders',
      '  Archive',
      '    Restore order',
      '    Empty',
      '  Cancel order',
      'Health check',
      'Admin',
      '  Import products',
      '  Add product',
    ]);
  });

  it('hide the children of collapsed folders', () => {
    expect(render(everything, new Set(['Orders']))).toEqual([
      'Orders',
      '  List orders',
      '  Archive',
      '  Cancel order',
      'Health check',
      'Admin',
    ]);
  });

  it('count the requests anywhere inside each folder', () => {
    const tree = buildTree(items);

    expect(tree.byId.get('Orders')?.requestCount).toBe(3);
    expect(tree.byId.get('Empty')?.requestCount).toBe(0);
  });

  it('sort requests by name within each folder, keeping folders first', () => {
    expect(render({ ...everything, sort: 'name' })).toEqual([
      'Orders',
      '  Archive',
      '    Empty',
      '    Restore order',
      '  Cancel order',
      '  List orders',
      'Admin',
      '  Add product',
      '  Import products',
      'Health check',
    ]);
  });

  it('sort requests by method, common methods first', () => {
    const rows = render({ ...everything, sort: 'method' });

    expect(rows.slice(0, 6)).toEqual([
      'Orders',
      '  Archive',
      '    Empty',
      '    Restore order',
      '  List orders',
      '  Cancel order',
    ]);
    expect(rows.slice(-4)).toEqual(['Admin', '  Add product', '  Import products', 'Health check']);
  });

  it('show only matching requests and the folders that contain them', () => {
    const view = { ...everything, methods: new Set(['POST']) };
    const rows = visibleRows(buildTree(items), allFolders, view);

    expect(rows.map((row) => row.node.item.name)).toEqual([
      'Orders',
      'Archive',
      'Restore order',
      'Admin',
      'Add product',
    ]);
    expect(rows[0]?.requestCount).toBe(1); // only the matching request is counted
  });

  it('filter by version, keeping the folder hierarchy', () => {
    expect(render({ ...everything, version: 'v2' })).toEqual([
      'Orders',
      '  List orders',
      '  Archive',
      '    Restore order',
    ]);
    expect(render({ ...everything, version: UNKNOWN_VERSION })).toEqual([
      'Orders',
      '  Cancel order',
      'Health check',
    ]);
  });

  it('combine the method and version filters', () => {
    expect(render({ ...everything, methods: new Set(['POST']), version: 'v1' })).toEqual([
      'Admin',
      '  Add product',
    ]);
  });

  it('match text in request names and paths, ignoring case and surrounding spaces', () => {
    expect(render({ ...everything, text: ' ORDER ' })).toEqual([
      'Orders',
      '  List orders',
      '  Archive',
      '    Restore order',
      '  Cancel order',
    ]);
    // Paths match too: every request's path is "/" plus its name.
    expect(render({ ...everything, text: '/health' })).toEqual(['Health check']);
    expect(render({ ...everything, text: 'nothing like this' })).toEqual([]);
  });

  it('show only the contents of the chosen folder', () => {
    expect(render({ ...everything, folderId: 'Archive' })).toEqual(['Restore order', 'Empty']);
  });

  it('handle a very deep tree without recursion', () => {
    const deep: CollectionItem[] = Array.from({ length: 5000 }, (_, level) =>
      folder(`level ${String(level)}`, level === 0 ? null : `level ${String(level - 1)}`, 0),
    );
    deep.push(request('deepest', 'level 4999', 0, 'GET'));
    const tree = buildTree(deep);

    expect(tree.byId.get('level 0')?.requestCount).toBe(1);
    expect(ancestorIds(tree, 'deepest')).toHaveLength(5000);
  });
});

describe('tree helpers', () => {
  const tree = buildTree(items);

  it('list folders with their full path, in tree order', () => {
    expect(folderOptions(tree).map((option) => option.label)).toEqual([
      'Orders',
      'Orders / Archive',
      'Orders / Archive / Empty',
      'Admin',
    ]);
  });

  it('find the folders to expand for a filter', () => {
    const none = { methods: new Set<string>(), version: null, text: '' };
    const posts = { ...none, methods: new Set(['POST']) };
    expect(foldersWithMatches(tree, posts).sort()).toEqual(['Admin', 'Archive', 'Orders']);
    expect(foldersWithMatches(tree, { ...none, version: 'v1' })).toEqual(['Admin']);
    expect(foldersWithMatches(tree, { ...none, text: 'restore' }).sort()).toEqual([
      'Archive',
      'Orders',
    ]);
    expect(foldersWithMatches(tree, none)).toEqual([]);
  });

  it('list versions in numeric order with counts, unknown last', () => {
    const more = [...items, request('Rates', null, 9, 'GET', 'v10'), folder('Other', null, 10)];

    expect(versionOptions(more).map((o) => `${o.label} ${String(o.requestCount)}`)).toEqual([
      'v1 2',
      'v2 2',
      'v10 1',
      'Unknown version 2',
    ]);
  });

  it('find the folders above an item, outermost first', () => {
    expect(ancestorIds(tree, 'Restore order')).toEqual(['Orders', 'Archive']);
    expect(ancestorIds(tree, 'Health check')).toEqual([]);
  });

  it('list the methods used, common ones first', () => {
    expect(methodsIn([...items, request('Purge', null, 9, 'PURGE')])).toEqual([
      'GET',
      'POST',
      'PUT',
      'DELETE',
      'PURGE',
    ]);
  });
});
