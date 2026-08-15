import { useCallback, useEffect, useRef, useState } from "react";
import {
  artworkCoverUrl,
  discoverArtwork,
  fetchArtwork,
  getAlbum,
  getAlbumMd,
  getAlbumTracks,
  getAlbums,
  getArtistMd,
  getTrack,
  imageByPathUrl,
  saveAlbumMd,
  saveArtistMd,
  selectArtwork,
  uploadArtwork,
} from "../api";
import type {
  AlbumMdResponse,
  AlbumSummary,
  ArtistMdResponse,
  ArtworkDiscoverResponse,
  ArtworkInfo,
  FetchArtworkResponse,
  TrackSummary,
} from "../api/types";

export default function ArtworkReviewPage() {
  const [albums, setAlbums] = useState<AlbumSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    getAlbums(100, 0)
      .then((res) => setAlbums(res.items))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading albums…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page artwork-review">
      <h1>Artwork Review</h1>
      <p className="meta">
        Review album artwork, pick from images in the album folder, fetch from
        Cover Art Archive, or upload your own.
      </p>
      {albums.length === 0 ? (
        <p className="empty">No albums found.</p>
      ) : (
        <div className="card-grid artwork-grid">
          {albums.map((album) => (
            <button
              key={album.album_id}
              className={`card artwork-card${selected === album.album_id ? " selected" : ""}`}
              onClick={() => setSelected(album.album_id)}
            >
              <div className="artwork-thumb">
                <img
                  src={artworkCoverUrl(album.album_id, 96)}
                  alt=""
                  className="album-cover-img"
                  onError={(e) => {
                    (e.currentTarget as HTMLImageElement).style.display = "none";
                  }}
                  onLoad={(e) => {
                    (e.currentTarget as HTMLImageElement).style.display = "block";
                  }}
                />
                <span className="artwork-placeholder-icon">♪</span>
              </div>
              <div className="card-title">{album.title}</div>
              <div className="card-subtitle">{album.artist ?? "—"}</div>
            </button>
          ))}
        </div>
      )}
      {selected != null && <AlbumArtworkEditor albumId={selected} />}
    </div>
  );
}

function AlbumArtworkEditor({ albumId }: { albumId: number }) {
  const [albumMd, setAlbumMd] = useState("");
  const [artistMd, setArtistMd] = useState("");
  const [artistId, setArtistId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [savingAlbum, setSavingAlbum] = useState(false);
  const [savingArtist, setSavingArtist] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [selecting, setSelecting] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [discoverResult, setDiscoverResult] = useState<ArtworkDiscoverResponse | null>(null);
  const [coverVersion, setCoverVersion] = useState(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      getAlbum(albumId),
      getAlbumMd(albumId).catch(() => ({ markdown: "" } as AlbumMdResponse)),
    ])
      .then(([detail, md]) => {
        setArtistId(detail.artist_id);
        setAlbumMd(md.markdown ?? "");
        if (detail.artist_id != null) {
          getArtistMd(detail.artist_id)
            .then((res: ArtistMdResponse) => setArtistMd(res.markdown ?? ""))
            .catch(() => setArtistMd(""));
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, [albumId]);

  useEffect(() => {
    load();
  }, [load]);

  const refreshCover = () => setCoverVersion((v) => v + 1);

  const handleSaveAlbum = useCallback(() => {
    setSavingAlbum(true);
    setError(null);
    setMessage(null);
    saveAlbumMd(albumId, albumMd)
      .then(() => setMessage("Album notes saved."))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setSavingAlbum(false));
  }, [albumId, albumMd]);

  const handleSaveArtist = useCallback(() => {
    if (artistId == null) return;
    setSavingArtist(true);
    setError(null);
    setMessage(null);
    saveArtistMd(artistId, artistMd)
      .then(() => setMessage("Artist bio saved."))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setSavingArtist(false));
  }, [artistId, artistMd]);

  const handleDiscover = useCallback(() => {
    setDiscovering(true);
    setError(null);
    setMessage(null);
    setDiscoverResult(null);
    getAlbumTracks(albumId)
      .then((tracks: TrackSummary[]) => {
        const withFile = tracks.find((t) => t.musicbrainz_id != null) ?? tracks[0];
        if (!withFile) {
          setError("No tracks found for this album.");
          return;
        }
        // discoverArtwork needs an audio_file_id, not a track_id.
        return getTrack(withFile.track_id).then((detail) => {
          if (!detail.audio_file_id) {
            setError("No audio file found for this album's tracks.");
            return undefined;
          }
          return discoverArtwork(detail.audio_file_id);
        });
      })
      .then((res) => {
        if (res) {
          setDiscoverResult(res);
          setMessage(
            res.artworks.length > 0
              ? `Found ${res.artworks.length} image(s) in the album folder.`
              : "No images found in the album folder.",
          );
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setDiscovering(false));
  }, [albumId]);

  const handleFetch = useCallback(() => {
    setFetching(true);
    setError(null);
    setMessage(null);
    fetchArtwork(albumId)
      .then((res: FetchArtworkResponse) => {
        if (res.fetched) {
          setMessage("Artwork fetched and saved from Cover Art Archive.");
          refreshCover();
        } else {
          setMessage(`No artwork found: ${res.error ?? "unknown error"}`);
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setFetching(false));
  }, [albumId]);

  const handleSelect = useCallback(
    (artwork: ArtworkInfo) => {
      setSelecting(artwork.relative_path);
      setError(null);
      setMessage(null);
      selectArtwork(albumId, artwork.relative_path)
        .then(() => {
          setMessage(`Selected "${artwork.filename}" as the album cover.`);
          refreshCover();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setSelecting(null));
    },
    [albumId],
  );

  const handleUpload = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      setUploading(true);
      setError(null);
      setMessage(null);
      uploadArtwork(albumId, file)
        .then(() => {
          setMessage(`Uploaded "${file.name}" as the album cover.`);
          refreshCover();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => {
          setUploading(false);
          if (fileInputRef.current) fileInputRef.current.value = "";
        });
    },
    [albumId],
  );

  if (loading) return <div className="loading">Loading album…</div>;

  const coverSrc = `${artworkCoverUrl(albumId, 200)}&v=${coverVersion}`;

  return (
    <div className="markdown-editor-section">
      <h2>Album Artwork & Notes</h2>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      {/* Current cover preview */}
      <div className="artwork-current-section">
        <h3>Current Cover</h3>
        <div className="artwork-current-cover">
          <img
            src={coverSrc}
            alt="Album cover"
            className="album-detail-cover"
            onError={(e) => {
              (e.currentTarget as HTMLImageElement).style.display = "none";
            }}
          />
          <p className="meta">
            {discoverResult?.current_cover
              ? `cover.jpg exists in album folder`
              : "No cover set yet"}
          </p>
        </div>
      </div>

      {/* Action buttons */}
      <div className="artwork-actions">
        <button className="admin-btn" onClick={handleDiscover} disabled={discovering}>
          {discovering ? "Discovering…" : "Discover Images in Folder"}
        </button>
        <button className="admin-btn" onClick={handleFetch} disabled={fetching}>
          {fetching ? "Fetching…" : "Fetch from Cover Art Archive"}
        </button>
        <button
          className="admin-btn"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
        >
          {uploading ? "Uploading…" : "Upload Your Own Image"}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif,image/bmp"
          onChange={handleUpload}
          style={{ display: "none" }}
        />
      </div>

      {/* Discovered images gallery */}
      {discoverResult && discoverResult.artworks.length > 0 && (
        <div className="discover-gallery">
          <h3>Images Found in Album Folder</h3>
          <p className="meta">
            Click an image to set it as the album cover. Square images are
            marked with a badge.
          </p>
          <div className="artwork-gallery-grid">
            {discoverResult.artworks.map((art) => (
              <div key={art.relative_path} className="artwork-gallery-item">
                <img
                  src={imageByPathUrl(art.relative_path, 150)}
                  alt={art.filename}
                  className="artwork-gallery-thumb"
                  onError={(e) => {
                    (e.currentTarget as HTMLImageElement).style.opacity = "0.3";
                  }}
                />
                <div className="artwork-gallery-info">
                  <span className="artwork-gallery-name">{art.filename}</span>
                  {art.is_square && <span className="badge badge-square">Square</span>}
                  {art.is_cover && <span className="badge badge-cover">Cover</span>}
                  {art.width && art.height && (
                    <span className="artwork-gallery-dims">
                      {art.width}×{art.height}
                    </span>
                  )}
                </div>
                <button
                  className="admin-btn artwork-select-btn"
                  onClick={() => handleSelect(art)}
                  disabled={selecting === art.relative_path}
                >
                  {selecting === art.relative_path ? "Selecting…" : "Set as Cover"}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Markdown editors */}
      <div className="markdown-editor">
        <h3>Album Markdown</h3>
        <textarea
          className="markdown-textarea"
          value={albumMd}
          onChange={(e) => setAlbumMd(e.target.value)}
          rows={8}
        />
        <button className="admin-btn" onClick={handleSaveAlbum} disabled={savingAlbum}>
          {savingAlbum ? "Saving…" : "Save Album Notes"}
        </button>
        <h4>Preview</h4>
        <pre className="markdown-preview">{albumMd}</pre>
      </div>
      {artistId != null && (
        <div className="markdown-editor">
          <h3>Artist Markdown</h3>
          <textarea
            className="markdown-textarea"
            value={artistMd}
            onChange={(e) => setArtistMd(e.target.value)}
            rows={8}
          />
          <button className="admin-btn" onClick={handleSaveArtist} disabled={savingArtist}>
            {savingArtist ? "Saving…" : "Save Artist Bio"}
          </button>
          <h4>Preview</h4>
          <pre className="markdown-preview">{artistMd}</pre>
        </div>
      )}
    </div>
  );
}
