import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getArtist, getArtistAlbums, getArtistTracks } from "../api";
import type { ArtistDetail, AlbumSummary, TrackSummary } from "../api/types";
import TrackList from "../components/TrackList";
import MobileBackBar from "../components/MobileBackBar";
import { useIsMobile } from "../hooks/useIsMobile";

export default function ArtistDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [artist, setArtist] = useState<ArtistDetail | null>(null);
  const [albums, setAlbums] = useState<AlbumSummary[]>([]);
  const [tracks, setTracks] = useState<TrackSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const isMobile = useIsMobile();

  useEffect(() => {
    if (!id) return;
    const artistId = parseInt(id, 10);
    Promise.all([getArtist(artistId), getArtistAlbums(artistId), getArtistTracks(artistId)])
      .then(([a, al, tr]) => {
        setArtist(a);
        setAlbums(al);
        setTracks(tr);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div className="loading">Loading…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!artist) return <div className="error">Artist not found</div>;

  return (
    <div className="page">
      {isMobile ? (
        <MobileBackBar title={artist.name} />
      ) : (
        <Link to="/artists" className="back-link">← Library</Link>
      )}
      <h1>{artist.name}</h1>
      <p className="meta">{artist.album_count} albums · {artist.track_count} tracks</p>
      <h2>Albums</h2>
      <div className="card-grid">
        {albums.map((album) => (
          <Link key={album.album_id} to={`/albums/${album.album_id}`} className="card">
            <div className="card-title">{album.title}</div>
            <div className="card-subtitle">{album.year ?? ""} · {album.track_count} tracks</div>
          </Link>
        ))}
      </div>
      {tracks.length > 0 && (
        <>
          <h2>All Tracks</h2>
          <TrackList tracks={tracks} />
        </>
      )}
    </div>
  );
}
