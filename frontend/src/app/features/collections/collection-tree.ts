import type { CollectionItem } from '../../core/collections/collection.models';

/** Common methods first, in this order; any others follow alphabetically. */
const METHOD_ORDER = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'];

export type SortOrder = 'collection' | 'name' | 'method';

export interface TreeNode {
  readonly item: CollectionItem;
  readonly children: TreeNode[];
  /** Requests anywhere inside this folder; 1 for a request. */
  requestCount: number;
}

export interface CollectionTree {
  readonly roots: TreeNode[];
  readonly byId: ReadonlyMap<string, TreeNode>;
}

/** What to show: only these methods (all when empty), only inside a folder, in an order. */
export interface TreeView {
  readonly methods: ReadonlySet<string>;
  readonly folderId: string | null;
  readonly sort: SortOrder;
}

/** One line of the rendered tree. */
export interface TreeRow {
  readonly node: TreeNode;
  readonly depth: number;
  readonly expanded: boolean;
  /** Requests inside a folder that pass the method filter. */
  readonly requestCount: number;
}

export interface FolderOption {
  readonly id: string;
  /** The folder's full path, such as "Orders / Archive". */
  readonly label: string;
}

/** Build the tree from the flat item list. Siblings keep their order from the collection. */
export function buildTree(items: readonly CollectionItem[]): CollectionTree {
  const byId = new Map<string, TreeNode>(
    items.map((item) => [item.id, { item, children: [], requestCount: 0 }]),
  );
  const roots: TreeNode[] = [];
  for (const node of byId.values()) {
    const parent = node.item.parent_id === null ? undefined : byId.get(node.item.parent_id);
    (parent ? parent.children : roots).push(node);
  }

  const byPosition = (a: TreeNode, b: TreeNode) => a.item.position - b.item.position;
  roots.sort(byPosition);
  for (const node of byId.values()) node.children.sort(byPosition);

  // Children come after their parent in depth-first order, so walking it backwards counts each
  // folder's children before the folder itself.
  for (const node of depthFirst(roots).reverse()) {
    node.requestCount =
      node.item.kind === 'request' ? 1 : sum(node.children.map((child) => child.requestCount));
  }
  return { roots, byId };
}

/** The rows to render: expanded folders show their children, filters hide what does not match. */
export function visibleRows(
  tree: CollectionTree,
  expanded: ReadonlySet<string>,
  view: TreeView,
): TreeRow[] {
  const matching = view.methods.size > 0 ? countMatching(tree.roots, view.methods) : null;
  const countOf = (node: TreeNode) => (matching ? (matching.get(node) ?? 0) : node.requestCount);
  const start = view.folderId ? (tree.byId.get(view.folderId)?.children ?? []) : tree.roots;

  const rows: TreeRow[] = [];
  const stack = pending(sortSiblings(start, view.sort), 0);
  for (let entry = stack.pop(); entry; entry = stack.pop()) {
    const { node, depth } = entry;
    // With a method filter, only matching requests and the folders that contain them are shown.
    if (matching && countOf(node) === 0) continue;
    const isOpen = node.item.kind === 'folder' && expanded.has(node.item.id);
    rows.push({ node, depth, expanded: isOpen, requestCount: countOf(node) });
    if (isOpen) {
      for (const child of pending(sortSiblings(node.children, view.sort), depth + 1)) {
        stack.push(child);
      }
    }
  }
  return rows;
}

/** IDs of folders that contain a request with one of the methods: these get expanded. */
export function foldersWithMethods(tree: CollectionTree, methods: ReadonlySet<string>): string[] {
  const matching = countMatching(tree.roots, methods);
  return [...matching]
    .filter(([node, count]) => node.item.kind === 'folder' && count > 0)
    .map(([node]) => node.item.id);
}

/** IDs of the folders that contain the item, outermost first. */
export function ancestorIds(tree: CollectionTree, itemId: string): string[] {
  const ids: string[] = [];
  let parentId = tree.byId.get(itemId)?.item.parent_id ?? null;
  while (parentId !== null) {
    ids.unshift(parentId);
    parentId = tree.byId.get(parentId)?.item.parent_id ?? null;
  }
  return ids;
}

/** Every folder, in tree order, labelled with its full path. */
export function folderOptions(tree: CollectionTree): FolderOption[] {
  const options: FolderOption[] = [];
  const stack = [...tree.roots].reverse().map((node) => ({ node, path: [node.item.name] }));
  for (let entry = stack.pop(); entry; entry = stack.pop()) {
    const { node, path } = entry;
    if (node.item.kind !== 'folder') continue;
    options.push({ id: node.item.id, label: path.join(' / ') });
    for (const child of [...node.children].reverse()) {
      stack.push({ node: child, path: [...path, child.item.name] });
    }
  }
  return options;
}

/** The methods used in the collection, common ones first. */
export function methodsIn(items: readonly CollectionItem[]): string[] {
  const methods = new Set(items.flatMap((item) => (item.method ? [item.method] : [])));
  return [...methods].sort(compareMethods);
}

/**
 * Sorting applies to requests within each folder. Folders keep their collection order and come
 * first, so the hierarchy stays recognisable.
 */
function sortSiblings(nodes: readonly TreeNode[], sort: SortOrder): readonly TreeNode[] {
  if (sort === 'collection') return nodes;
  const folders = nodes.filter((node) => node.item.kind === 'folder');
  const requests = nodes.filter((node) => node.item.kind === 'request');
  requests.sort((a, b) =>
    sort === 'method'
      ? compareMethods(a.item.method ?? '', b.item.method ?? '') || compareNames(a, b)
      : compareNames(a, b),
  );
  return [...folders, ...requests];
}

function compareNames(a: TreeNode, b: TreeNode): number {
  return a.item.name.localeCompare(b.item.name, undefined, { numeric: true, sensitivity: 'base' });
}

function compareMethods(a: string, b: string): number {
  const rank = (method: string) => {
    const index = METHOD_ORDER.indexOf(method);
    return index === -1 ? METHOD_ORDER.length : index;
  };
  return rank(a) - rank(b) || a.localeCompare(b);
}

/** For each node, how many requests at or below it have one of the methods. */
function countMatching(
  roots: readonly TreeNode[],
  methods: ReadonlySet<string>,
): Map<TreeNode, number> {
  const counts = new Map<TreeNode, number>();
  for (const node of depthFirst(roots).reverse()) {
    const count =
      node.item.kind === 'request'
        ? Number(methods.has(node.item.method ?? ''))
        : sum(node.children.map((child) => counts.get(child) ?? 0));
    counts.set(node, count);
  }
  return counts;
}

/** Every node, each parent before its children. Uses a stack, so deep trees are fine. */
function depthFirst(roots: readonly TreeNode[]): TreeNode[] {
  const order: TreeNode[] = [];
  const stack = [...roots];
  for (let node = stack.pop(); node; node = stack.pop()) {
    order.push(node);
    for (const child of node.children) stack.push(child);
  }
  return order;
}

/** Stack entries for siblings, reversed so they pop off in display order. */
function pending(nodes: readonly TreeNode[], depth: number): { node: TreeNode; depth: number }[] {
  return [...nodes].reverse().map((node) => ({ node, depth }));
}

function sum(values: readonly number[]): number {
  return values.reduce((total, value) => total + value, 0);
}
