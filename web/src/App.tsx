import { NavLink, Route, Routes } from "react-router-dom";
import AlbumsPage from "./pages/AlbumsPage";
import ArtistsPage from "./pages/ArtistsPage";
import ArtistDetailPage from "./pages/ArtistDetailPage";
import AlbumDetailPage from "./pages/AlbumDetailPage";
import SearchPage from "./pages/SearchPage";
import PlaylistsPage from "./pages/PlaylistsPage";
import FavouritesPage from "./pages/FavouritesPage";
import HistoryPage from "./pages/HistoryPage";
import RadioPage from "./pages/RadioPage";
import RecentlyAddedPage from "./pages/RecentlyAddedPage";
import SettingsPage from "./pages/SettingsPage";
import AdminPage from "./pages/AdminPage";
import TracksPage from "./pages/TracksPage";
import MetadataReviewPage from "./pages/MetadataReviewPage";
import ArtworkReviewPage from "./pages/ArtworkReviewPage";
import MergeAlbumsPage from "./pages/MergeAlbumsPage";
import LyricsReviewPage from "./pages/LyricsReviewPage";
import LyricsEditorPage from "./pages/LyricsEditorPage";
import AnalysisPage from "./pages/AnalysisPage";
import FederationPage from "./pages/FederationPage";
import GenresPage from "./pages/GenresPage";
import HomePage from "./pages/HomePage";
import RippingPage from "./pages/RippingPage";
import ConnectivityPage from "./pages/ConnectivityPage";
import DownloadsPage from "./pages/DownloadsPage";
import ExportsPage from "./pages/ExportsPage";
import UsersPage from "./pages/UsersPage";
import PlaybackSettingsPage from "./pages/PlaybackSettingsPage";
import LibraryStatusPage from "./pages/LibraryStatusPage";
import SavedStationsPage from "./pages/SavedStationsPage";
import YearsPage from "./pages/YearsPage";
import WantlistPage from "./pages/WantlistPage";
import PlayerBar from "./components/PlayerBar";
import MobilePlayerBar from "./components/MobilePlayerBar";
import MobileBottomNav from "./components/MobileBottomNav";
import MobileTopBar from "./components/MobileTopBar";
import { PlayerProvider } from "./context/PlayerContext";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { SkinProvider } from "./context/SkinContext";
import { useIsMobile } from "./hooks/useIsMobile";
import LoginPage from "./pages/LoginPage";
import MobileLibraryPage from "./pages/MobileLibraryPage";
import { useLocation } from "react-router-dom";

function MainApp() {
  const { serverIdentity, serverUrl, username, logout } = useAuth();
  const isMobile = useIsMobile();
  const location = useLocation();

  // Pushed screens hide the bottom tab bar (per Android wireframe).
  const isPushedScreen = isMobile && (
    location.pathname.startsWith("/albums/") ||
    location.pathname.startsWith("/artists/") ||
    location.pathname.startsWith("/settings") ||
    location.pathname.startsWith("/federation")
  );

  return (
    <PlayerProvider>
      <div className="app">
        {!isMobile && (
          <nav className="sidebar">
            <div className="logo">
              <span className="logo-icon">▶</span> TrackHarbor
            </div>
            {serverIdentity && (
              <div className="sidebar-server">{serverIdentity.display_name}</div>
            )}
            <NavLink to="/" end className="nav-link">Home</NavLink>
            <NavLink to="/albums" className="nav-link">Albums</NavLink>
            <NavLink to="/artists" className="nav-link">Artists</NavLink>
            <NavLink to="/tracks" className="nav-link">Tracks</NavLink>
            <NavLink to="/playlists" className="nav-link">Playlists</NavLink>
            <NavLink to="/federation" className="nav-link">Homes</NavLink>
            <NavLink to="/favourites" className="nav-link">Favs</NavLink>
            <NavLink to="/history" className="nav-link">History</NavLink>
            <div className="nav-divider"></div>
            <NavLink to="/search" className="nav-link">Search</NavLink>
            <NavLink to="/radio" className="nav-link">Radio</NavLink>
            <NavLink to="/saved-stations" className="nav-link">Stations</NavLink>
            <NavLink to="/recent" className="nav-link">Recent</NavLink>
            <div className="nav-divider"></div>
            <NavLink to="/metadata" className="nav-link">Metadata</NavLink>
            <NavLink to="/artwork" className="nav-link">Artwork</NavLink>
            <NavLink to="/merge-albums" className="nav-link">Merge Albums</NavLink>
            <NavLink to="/wantlist" className="nav-link">Wantlist</NavLink>
            <NavLink to="/lyrics" className="nav-link">Lyrics</NavLink>
            <NavLink to="/lyrics-editor" className="nav-link">Lyrics Editor</NavLink>
            <NavLink to="/analysis" className="nav-link">Analysis</NavLink>
            <div className="nav-divider"></div>
            <NavLink to="/ripping" className="nav-link">Ripping</NavLink>
            <NavLink to="/downloads" className="nav-link">Downloads</NavLink>
            <NavLink to="/exports" className="nav-link">Exports</NavLink>
            <NavLink to="/library-status" className="nav-link">Library Status</NavLink>
            <NavLink to="/users" className="nav-link">Users</NavLink>
            <NavLink to="/connectivity" className="nav-link">Connectivity</NavLink>
            <NavLink to="/playback-settings" className="nav-link">Playback</NavLink>
            <NavLink to="/settings" className="nav-link">Profile</NavLink>
            <NavLink to="/admin" className="nav-link">Admin</NavLink>
            <div className="sidebar-footer">
              {username && <span className="sidebar-user">{username}</span>}
              <span className="sidebar-server" title="TrackHarbor server URL">{serverUrl}</span>
              <button className="logout-btn" onClick={logout}>Logout</button>
            </div>
          </nav>
        )}
        {isMobile && !isPushedScreen && <MobileTopBar />}
        <main className={`content${isPushedScreen ? " pushed" : ""}`}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/albums" element={isMobile ? <MobileLibraryPage /> : <AlbumsPage />} />
            <Route path="/artists" element={<ArtistsPage />} />
            <Route path="/recent" element={<RecentlyAddedPage />} />
            <Route path="/tracks" element={<TracksPage />} />
            <Route path="/genres" element={<GenresPage />} />
            <Route path="/years" element={<YearsPage />} />
            <Route path="/artists/:id" element={<ArtistDetailPage />} />
            <Route path="/albums/:id" element={<AlbumDetailPage />} />
            <Route path="/search" element={<SearchPage />} />
            <Route path="/radio" element={<RadioPage />} />
            <Route path="/playlists" element={<PlaylistsPage />} />
            <Route path="/favourites" element={<FavouritesPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/federation" element={<FederationPage />} />
            <Route path="/analysis" element={<AnalysisPage />} />
            <Route path="/metadata" element={<MetadataReviewPage />} />
            <Route path="/artwork" element={<ArtworkReviewPage />} />
          <Route path="/merge-albums" element={<MergeAlbumsPage />} />
          <Route path="/wantlist" element={<WantlistPage />} />
            <Route path="/lyrics" element={<LyricsReviewPage />} />
            <Route path="/lyrics-editor" element={<LyricsEditorPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="/ripping" element={<RippingPage />} />
            <Route path="/connectivity" element={<ConnectivityPage />} />
            <Route path="/downloads" element={<DownloadsPage />} />
            <Route path="/exports" element={<ExportsPage />} />
            <Route path="/users" element={<UsersPage />} />
            <Route path="/playback-settings" element={<PlaybackSettingsPage />} />
            <Route path="/library-status" element={<LibraryStatusPage />} />
            <Route path="/saved-stations" element={<SavedStationsPage />} />
          </Routes>
        </main>
        {isMobile ? <MobilePlayerBar /> : <PlayerBar />}
        {isMobile && !isPushedScreen && <MobileBottomNav />}
      </div>
    </PlayerProvider>
  );
}

function AuthGate() {
  const { token } = useAuth();
  if (!token) return <LoginPage />;
  return <MainApp />;
}

export default function App() {
  return (
    <SkinProvider>
      <AuthProvider>
        <AuthGate />
      </AuthProvider>
    </SkinProvider>
  );
}
