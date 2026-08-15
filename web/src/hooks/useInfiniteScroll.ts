import { useEffect, useRef } from "react";

/**
 * Hook for infinite scrolling — calls `onLoadMore` when the sentinel
 * element scrolls into view (or is close to it).
 *
 * Re-attaches the observer whenever `hasMore` or `loading` changes so it
 * properly handles the sentinel appearing/disappearing and re-triggers
 * after a load completes while the sentinel is still visible.
 *
 * Usage:
 *   const sentinelRef = useInfiniteScroll(() => loadMore(), {
 *     hasMore,
 *     loading,
 *   });
 *   return <div ref={sentinelRef} />;
 */
export function useInfiniteScroll(
  onLoadMore: () => void,
  opts: { hasMore: boolean; loading: boolean; threshold?: number },
) {
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const { hasMore, loading, threshold = 600 } = opts;

  useEffect(() => {
    const sentinel = sentinelRef.current;
    if (!sentinel || !hasMore || loading) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          onLoadMore();
        }
      },
      { rootMargin: `${threshold}px` },
    );

    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [hasMore, loading, threshold, onLoadMore]);

  return sentinelRef;
}
