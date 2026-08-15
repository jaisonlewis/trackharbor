import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { artworkCoverUrl, getDuplicateAlbums, mergeAlbums } from "../api";
import type { DuplicateAlbumGroup, MergeAlbumsResponse } from "../api/types";

export default function MergeAlbumsPage() {
  const [groups, setGroups] = useState<DuplicateAlbumGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [merging, setMerging] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDuplicateAlbums()
      .then((data) => setGroups(data))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleMerge = useCallback(
    (group: DuplicateAlbumGroup, targetId: number) => {
      const sourceIds = group.albums
        .filter((a) => a.album_id !== targetId)
        .map((a) => a.album_id);
      if (sourceIds.length === 0) return;
      const target = group.albums.find((a) => a.album_id === targetId);
      const artistNames = new Set(group.albums.map((a) => a.artist));
      const isCompilation = artistNames.size > 1;
      const albumArtist = isCompilation ? "Various Artists" : undefined;

      const label = `"${group.title}" — merge ${sourceIds.length} album(s) into "${target?.artist ?? "Unknown"} — ${target?.title ?? ""}"${isCompilation ? " (as Various Artists)" : ""}`;
      if (!window.confirm(`Merge ${label}?`)) return;

      setMerging(label);
      setMessage(null);
      setError(null);
      mergeAlbums(targetId, sourceIds, albumArtist)
        .then((res: MergeAlbumsResponse) => {
          setMessage(
            `Merged ${res.merged_count} album(s), moved ${res.tracks_moved} track(s). ` +
              `Deleted: ${res.deleted_album_ids.join(", ")}`,
          );
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setMerging(null));
    },
    [load],
  );

  const handleAutoMergeAll = useCallback(() => {
    if (groups.length === 0) return;
    if (
      !window.confirm(
        `Auto-merge all ${groups.length} duplicate groups?\n\n` +
          `Each group will be merged into the album with the most tracks. ` +
          `This cannot be undone.`,
      )
    )
      return;

    setMerging("auto-merge-all");
    setError(null);
    setMessage(null);

    // Merge groups sequentially to avoid concurrent DB writes.
    const mergeNext = (idx: number): Promise<void> => {
      if (idx >= groups.length) return Promise.resolve();
      const group = groups[idx];
      // Pick the album with the most tracks as the target.
      const target = [...group.albums].sort(
        (a, b) => b.track_count - a.track_count,
      )[0];
      const sourceIds = group.albums
        .filter((a) => a.album_id !== target.album_id)
        .map((a) => a.album_id);
      if (sourceIds.length === 0) return mergeNext(idx + 1);

      const artistNames = new Set(group.albums.map((a) => a.artist));
      const albumArtist = artistNames.size > 1 ? "Various Artists" : undefined;

      return mergeAlbums(target.album_id, sourceIds, albumArtist)
        .then(() => mergeNext(idx + 1))
        .catch((err: unknown) => {
          setError(
            `Failed at group "${group.title}": ${err instanceof Error ? err.message : String(err)}`,
          );
        });
    };

    mergeNext(0)
      .then(() => {
        setMessage("Auto-merge complete. All duplicate groups merged.");
        load();
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setMerging(null));
  }, [groups, load]);

  return (
    <div className="page merge-albums-page">
      <h1>Merge Albums</h1>
      <p className="meta">
        Albums with the same title but different artists (e.g. compilations
        split by artist during import) are grouped below. Pick a target album
        for each group to merge the others into it.
      </p>

      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      {loading ? (
        <div className="loading">Finding duplicate albums…</div>
      ) : groups.length === 0 ? (
        <div className="empty">
          <p>No duplicate album titles found.</p>
          <p className="meta">
            Every album title in your library is unique. Nothing to merge.
          </p>
        </div>
      ) : (
        <>
          <div className="merge-auto-bar">
            <button
              className="admin-btn merge-auto-btn"
              onClick={handleAutoMergeAll}
              disabled={merging !== null}
            >
              {merging === "auto-merge-all"
                ? "Merging all groups…"
                : `Auto-merge all ${groups.length} groups`}
            </button>
            <span className="meta">
              Merges each group into the album with the most tracks.
            </span>
          </div>
          <div className="merge-groups">
            {groups.map((group) => {
            const artistNames = new Set(group.albums.map((a) => a.artist));
            const isCompilation = artistNames.size > 1;
            return (
              <div key={group.title} className="merge-group">
                <div className="merge-group-header">
                  <h2>{group.title}</h2>
                  <span className="badge badge-info">
                    {group.albums.length} albums
                  </span>
                  {isCompilation && (
                    <span className="badge badge-compilation">
                      Different artists
                    </span>
                  )}
                </div>
                <div className="merge-album-list">
                  {group.albums.map((album) => (
                    <div key={album.album_id} className="merge-album-item">
                      <div className="cover-placeholder merge-cover">
                        <img
                          src={artworkCoverUrl(album.album_id, 80)}
                          alt=""
                          className="album-cover-img"
                          loading="lazy"
                          onError={(e) => {
                            (e.currentTarget as HTMLImageElement).style.display = "none";
                          }}
                        />
                      </div>
                      <div className="merge-album-info">
                        <Link
                          to={`/albums/${album.album_id}`}
                          className="merge-album-title"
                        >
                          {album.title}
                        </Link>
                        <span className="merge-album-artist">
                          {album.artist ?? "Unknown Artist"}
                          {album.year ? ` · ${album.year}` : ""}
                        </span>
                        <span className="merge-album-tracks">
                          {album.track_count} track{album.track_count !== 1 ? "s" : ""}
                        </span>
                      </div>
                      <button
                        className="admin-btn merge-btn"
                        onClick={() => handleMerge(group, album.album_id)}
                        disabled={merging !== null}
                      >
                        Merge into this
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
          </div>
        </>
      )}
    </div>
  );
}
