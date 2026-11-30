import React, { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import {
  EmptyState,
  ErrorState,
  Pagination,
  SearchInput,
  Select,
  Skeleton,
  Surface,
  type SelectOption,
} from './primitives';

export interface DataTableColumn<T> {
  key: string;
  header: string;
  sortValue?: (row: T) => string | number;
  render: (row: T) => React.ReactNode;
  align?: 'left' | 'right';
}

export interface DataTableProps<T> {
  rows: T[];
  columns: DataTableColumn<T>[];
  getRowId: (row: T) => string;
  caption: string;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyDescription?: string;
  searchPlaceholder?: string;
  matchesSearch?: (row: T, query: string) => boolean;
  filterOptions?: SelectOption[];
  matchesFilter?: (row: T, filterValue: string) => boolean;
  selectable?: boolean;
  selectedIds?: Set<string>;
  onSelectionChange?: (next: Set<string>) => void;
  renderRowActions?: (row: T) => React.ReactNode;
  pageSize?: number;
}

/**
 * Accessible semantic HTML DataTable with sorting, search, filtering, pagination,
 * selection, and loading/empty/error states. Never uses click-only rows or innerHTML.
 */
export function DataTable<T>({
  rows,
  columns,
  getRowId,
  caption,
  loading = false,
  error = null,
  onRetry,
  emptyTitle = 'No records found',
  emptyDescription = 'Try adjusting your search or filter criteria.',
  searchPlaceholder = 'Search records...',
  matchesSearch,
  filterOptions,
  matchesFilter,
  selectable = false,
  selectedIds,
  onSelectionChange,
  renderRowActions,
  pageSize = 10,
}: DataTableProps<T>) {
  const [query, setQuery] = useState('');
  const [filterVal, setFilterVal] = useState(filterOptions?.[0]?.value ?? 'ALL');
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [page, setPage] = useState(1);

  const processed = useMemo(() => {
    let list = [...rows];
    if (query.trim() && matchesSearch) {
      const q = query.trim().toLowerCase();
      list = list.filter((r) => matchesSearch(r, q));
    }
    if (filterVal !== 'ALL' && matchesFilter) {
      list = list.filter((r) => matchesFilter(r, filterVal));
    }
    if (sortKey) {
      const col = columns.find((c) => c.key === sortKey);
      if (col?.sortValue) {
        const getter = col.sortValue;
        list.sort((a, b) => {
          const av = getter(a);
          const bv = getter(b);
          const cmp = av < bv ? -1 : av > bv ? 1 : 0;
          return sortDir === 'asc' ? cmp : -cmp;
        });
      }
    }
    return list;
  }, [rows, query, matchesSearch, filterVal, matchesFilter, sortKey, sortDir, columns]);

  const totalPages = Math.max(1, Math.ceil(processed.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageRows = processed.slice((safePage - 1) * pageSize, safePage * pageSize);

  const toggleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir('asc');
    }
  };

  if (loading) {
    return (
      <Surface aria-busy="true">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Skeleton height={28} />
          <Skeleton height={22} />
          <Skeleton height={22} />
          <Skeleton height={22} />
        </div>
      </Surface>
    );
  }

  if (error) {
    return <ErrorState message={error} onRetry={onRetry} />;
  }

  return (
    <Surface>
      {(matchesSearch || filterOptions) && (
        <div style={{ display: 'flex', gap: 10, justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 12 }}>
          {matchesSearch && (
            <div style={{ flex: '1 1 220px', maxWidth: 320 }}>
              <SearchInput
                value={query}
                onChange={(v) => {
                  setQuery(v);
                  setPage(1);
                }}
                placeholder={searchPlaceholder}
              />
            </div>
          )}
          {filterOptions && (
            <div style={{ minWidth: 160 }}>
              <Select
                aria-label="Filter rows"
                options={filterOptions}
                value={filterVal}
                onChange={(e) => {
                  setFilterVal(e.target.value);
                  setPage(1);
                }}
              />
            </div>
          )}
        </div>
      )}

      {pageRows.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <caption className="viq-sr-only">{caption}</caption>
            <thead>
              <tr>
                {selectable && (
                  <th scope="col" style={{ padding: '10px 8px', borderBottom: '1px solid var(--viq-border-subtle)' }}>
                    <span className="viq-sr-only">Select</span>
                  </th>
                )}
                {columns.map((col) => (
                  <th
                    key={col.key}
                    scope="col"
                    aria-sort={sortKey === col.key ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                    style={{
                      padding: '10px 8px',
                      borderBottom: '1px solid var(--viq-border-subtle)',
                      textAlign: col.align || 'left',
                      fontSize: 11,
                      fontWeight: 600,
                      textTransform: 'uppercase',
                      letterSpacing: '0.05em',
                      color: 'var(--viq-text-muted)',
                    }}
                  >
                    {col.sortValue ? (
                      <button
                        type="button"
                        onClick={() => toggleSort(col.key)}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 4,
                          background: 'transparent',
                          border: 'none',
                          color: 'inherit',
                          font: 'inherit',
                          textTransform: 'inherit',
                          cursor: 'pointer',
                          padding: 0,
                        }}
                      >
                        <span>{col.header}</span>
                        {sortKey === col.key && (sortDir === 'asc' ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
                      </button>
                    ) : (
                      col.header
                    )}
                  </th>
                ))}
                {renderRowActions && (
                  <th scope="col" style={{ padding: '10px 8px', borderBottom: '1px solid var(--viq-border-subtle)', fontSize: 11, color: 'var(--viq-text-muted)', textTransform: 'uppercase' }}>
                    Actions
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {pageRows.map((row) => {
                const id = getRowId(row);
                const checked = selectedIds?.has(id) ?? false;
                return (
                  <tr key={id}>
                    {selectable && onSelectionChange && (
                      <td style={{ padding: '10px 8px', borderBottom: '1px solid var(--viq-border-subtle)' }}>
                        <input
                          type="checkbox"
                          aria-label={`Select row ${id}`}
                          checked={checked}
                          onChange={(e) => {
                            const next = new Set(selectedIds);
                            if (e.target.checked) next.add(id);
                            else next.delete(id);
                            onSelectionChange(next);
                          }}
                        />
                      </td>
                    )}
                    {columns.map((col) => (
                      <td
                        key={col.key}
                        style={{
                          padding: '10px 8px',
                          borderBottom: '1px solid var(--viq-border-subtle)',
                          textAlign: col.align || 'left',
                        }}
                      >
                        {col.render(row)}
                      </td>
                    ))}
                    {renderRowActions && (
                      <td style={{ padding: '10px 8px', borderBottom: '1px solid var(--viq-border-subtle)' }}>
                        {renderRowActions(row)}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {processed.length > pageSize && (
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 12 }}>
          <Pagination page={safePage} totalPages={totalPages} onPageChange={setPage} />
        </div>
      )}
    </Surface>
  );
}
