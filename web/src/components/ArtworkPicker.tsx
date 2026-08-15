import { useCallback, useEffect, useRef, useState } from "react";
import {
  artworkCoverUrl,
  discoverArtwork,
  fetchArtwork,
  getAlbumTracks,
  getTrack,
  imageByPathUrl,
  selectArtwork,
  uploadArtwork,
} from "../api";
import type {
  ArtworkDiscoverResponse,
  ArtworkInfo,
  FetchArtworkResponse,
  TrackSummary,
} from "../api/types";

interface ArtworkPickerProps {
  albumId: number;
  albumTitle?: string;
  open: boolean;
  onClose: () => void;
  onArtworkChanged?: () => void;
}

/**
 * Modal dialog for changing an album's cover art.
 *
 * Lets the user:
 *  - See the current cover
 *  - Discover images in the album folder and pick one
 *  - Fetch from Cover Art Archive
 *  - Upload their own image
 */
export default function ArtworkPicker({
  albumId,
  albumTitle,
  open,
  onClose,
  onArtworkChanged,
}: ArtworkPickerProps) {
  const [discoverResult, setDiscoverResult] = useState<ArtworkDiscoverResponse | null>(null);
  const [discovering, setDiscovering] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [selecting, setSelecting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [coverVersion, setCoverVersion] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Reset state when opened.
  useEffect(() => {
    if (open) {
      setDiscoverResult(null);
      setError(null);
      setMessage(null);
      setLoaded(false);
      setCoverVersion(0);
    }
  }, [open, albumId]);

  // Auto-discover on open.
  useEffect(() => {
    if (!open || loaded) return;
    setLoaded(true);
    runDiscover();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, loaded]);

  const refreshCover = () => setCoverVersion((v) => v + 1);

  const runDiscover = useCallback(() => {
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
        if (res) setDiscoverResult(res);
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
          onArtworkChanged?.();
        } else {
          setMessage(`No artwork found: ${res.error ?? "unknown error"}`);
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setFetching(false));
  }, [albumId, onArtworkChanged]);

  const handleSelect = useCallback(
    (art: ArtworkInfo) => {
      setSelecting(art.relative_path);
      setError(null);
      setMessage(null);
      selectArtwork(albumId, art.relative_path)
        .then(() => {
          setMessage(`Set "${art.filename}" as the album cover.`);
          refreshCover();
          onArtworkChanged?.();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setSelecting(null));
    },
    [albumId, onArtworkChanged],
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
          onArtworkChanged?.();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => {
          setUploading(false);
          if (fileInputRef.current) fileInputRef.current.value = "";
        });
    },
    [albumId, onArtworkChanged],
  );

  if (!open) return null;

  const coverSrc = `${artworkCoverUrl(albumId, 200)}&v=${coverVersion}`;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-content artwork-picker" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Change Album Artwork{albumTitle ? ` — ${albumTitle}` : ""}</h2>
          <button className="modal-close" onClick={onClose}>✕</button>
        </div>

        {error && <div className="error">{error}</div>}
        {message && <div className="success">{message}</div>}

        {/* Current cover */}
        <div className="artwork-picker-current">
          <img
            src={coverSrc}
            alt="Current cover"
            className="artwork-picker-cover"
            onError={(e) => {
              (e.currentTarget as HTMLImageElement).style.opacity = "0.2";
            }}
          />
          <div className="artwork-picker-actions">
            <button className="admin-btn" onClick={runDiscover} disabled={discovering}>
              {discovering ? "Scanning folder…" : "Refresh from Folder"}
            </button>
            <button className="admin-btn" onClick={handleFetch} disabled={fetching}>
              {fetching ? "Fetching…" : "Fetch from Archive"}
            </button>
            <button
              className="admin-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
            >
              {uploading ? "Uploading…" : "Upload Image"}
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif,image/bmp"
              onChange={handleUpload}
              style={{ display: "none" }}
            />
          </div>
        </div>

        {/* Gallery of discovered images */}
        {discoverResult && discoverResult.artworks.length > 0 && (
          <div className="artwork-picker-gallery">
            <h3>Images in Album Folder</h3>
            <p className="meta">Click an image to set it as the cover.</p>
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
                    {discoverResult.current_cover === art.relative_path && (
                      <span className="badge badge-cover">Current</span>
                    )}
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
                    {selecting === art.relative_path ? "Setting…" : "Set as Cover"}
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {discoverResult && discoverResult.artworks.length === 0 && !discovering && (
          <div className="empty">
            <p>No images found in the album folder.</p>
            <p className="meta">
              Upload your own image or fetch from Cover Art Archive above.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
