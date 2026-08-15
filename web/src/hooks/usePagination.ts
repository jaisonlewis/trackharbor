import { useCallback, useEffect, useRef, useState } from "react";
import type { PaginatedResponse } from "../api/types";

/**
 * Hook for paginated API fetching with "Load More" / infinite scroll support.
 * Handles 10,000+ item libraries by fetching in pages.
 *
 * Uses a ref for the offset to avoid stale closure issues that can cause
 * infinite scroll to stop loading after the first page.
 */
export function usePagination<T>(
  fetcher: (limit: number, offset: number) => Promise<PaginatedResponse<T>>,
  pageSize: number = 50,
  deps: unknown[] = [],
) {
  const [items, setItems] = useState<T[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const offsetRef = useRef(0);
  const fetchingRef = useRef(false);

  const load = useCallback(
    (reset: boolean = false) => {
      if (fetchingRef.current) return;
      fetchingRef.current = true;

      const fetchOffset = reset ? 0 : offsetRef.current;
      if (reset) {
        setLoading(true);
        setItems([]);
        offsetRef.current = 0;
      } else {
        setLoadingMore(true);
      }

      fetcher(pageSize, fetchOffset)
        .then((data) => {
          setTotal(data.total);
          if (reset) {
            setItems(data.items);
          } else {
            setItems((prev) => {
              const seen = new Set(
                prev.map((item) =>
                  (item as { id?: number; album_id?: number; artist_id?: number; track_id?: number }).id
                  ?? (item as { album_id?: number }).album_id
                  ?? (item as { artist_id?: number }).artist_id
                  ?? (item as { track_id?: number }).track_id
                  ?? JSON.stringify(item),
                ),
              );
              const fresh = data.items.filter((item) => {
                const key =
                  (item as { id?: number; album_id?: number; artist_id?: number; track_id?: number }).id
                  ?? (item as { album_id?: number }).album_id
                  ?? (item as { artist_id?: number }).artist_id
                  ?? (item as { track_id?: number }).track_id
                  ?? JSON.stringify(item);
                if (seen.has(key)) return false;
                seen.add(key);
                return true;
              });
              return [...prev, ...fresh];
            });
          }
          offsetRef.current = fetchOffset + pageSize;
          setError(null);
        })
        .catch((e) => setError(e.message))
        .finally(() => {
          setLoading(false);
          setLoadingMore(false);
          fetchingRef.current = false;
        });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pageSize],
  );

  // Keep fetcher in a ref so load() doesn't get recreated every render
  // (the caller typically passes an inline arrow function).
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;
  const stableLoadRef = useRef(load);
  stableLoadRef.current = load;

  useEffect(() => {
    stableLoadRef.current(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  const hasMore = items.length < total;
  const loadMore = useCallback(() => {
    if (!fetchingRef.current) stableLoadRef.current(false);
  }, []);

  return { items, total, loading, loadingMore, error, hasMore, loadMore };
}
