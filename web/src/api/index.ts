/**
 * TrackHarbor API endpoint functions.
 */

import { apiUrl, del, get, post, put, serverOriginOnly, uploadFile } from "./client";
import type {
  AddFederationHostBody,
  AlbumDetail,
  AlbumMdResponse,
  AlbumSummary,
  AnalysisDetail,
  AnalyzeResponse,
  ApiVersion,
  ArtistDetail,
  ArtistMdResponse,
  ArtistSummary,
  ArtworkDiscoverResponse,
  DuplicateAlbumGroup,
  MergeAlbumsResponse,
  MergeAllResponse,
  SelectArtworkResponse,
  UploadArtworkResponse,
  BackupResult,
  CommitScanResponse,
  ConnectivityPairResponse,
  ConnectivityStatusResponse,
  CreateDownloadBody,
  CreateExportBody,
  CreateSavedStationBody,
  CreateUserBody,
  DeviceEntry,
  DiscScanResult,
  DuplicateGroup,
  ExportJob,
  FetchArtworkResponse,
  FederationHost,
  FederationSearchResult,
  GenreSummary,
  HealthStatus,
  IntegrityReport,
  IntegrityScanResponse,
  JobDetail,
  LibraryStatus,
  LogicalRecording,
  Lyrics,
  LyricsLrcResponse,
  MatchResponse,
  MetadataReview,
  OfflineDownload,
  OverrideBody,
  PaginatedResponse,
  PairingCodeResponse,
  PairingResponse,
  PlaybackProfile,
  PlayHistoryEntry,
  PlaylistDetail,
  PlaylistResponse,
  RadioNextResponse,
  RadioPlayResponse,
  RadioSession,
  RebuildResponse,
  RecoverResponse,
  RollbackResponse,
  RipDrive,
  RipJob,
  RipJobDetail,
  RipStartResult,
  RouteHint,
  SaveLyricsBody,
  SavedStation,
  ScanManifest,
  ScanRunResponse,
  ScanStatusResponse,
  SearchResponse,
  ServerCapabilities,
  ServerIdentity,
  ServerSettings,
  MusicRootResponse,
  StreamInfo,
  TrackDetail,
  TrackSummary,
  TranscodeProfile,
  TunnelStatusResponse,
  UserSummary,
} from "./types";

// --- Health & capabilities ---

export const getHealth = () => get<HealthStatus>("/health", serverOriginOnly());
export const getCapabilities = () => get<ServerCapabilities>("/server/capabilities");
export const getServerIdentity = () => get<ServerIdentity>("/server/identity");

// --- Pairing / auth ---

export const pairDevice = (code: string, deviceName: string) =>
  post<PairingResponse>("/users/pairing/pair", { code, device_name: deviceName });

// --- Artists ---

export const getArtists = (limit = 50, offset = 0) =>
  get<PaginatedResponse<ArtistSummary>>(`/library/artists?limit=${limit}&offset=${offset}`);

export const getArtist = (id: number) => get<ArtistDetail>(`/library/artists/${id}`);

export const getArtistAlbums = (id: number) =>
  get<AlbumSummary[]>(`/library/artists/${id}/albums`);

export const getArtistTracks = (id: number) =>
  get<TrackSummary[]>(`/library/artists/${id}/tracks`);

// --- Albums ---

export const getAlbums = (limit = 50, offset = 0, genre?: string, year?: number) => {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (genre) params.set("genre", genre);
  if (year !== undefined) params.set("year", String(year));
  return get<PaginatedResponse<AlbumSummary>>(`/library/albums?${params}`);
};

export const getAlbum = (id: number) => get<AlbumDetail>(`/library/albums/${id}`);

export const getAlbumTracks = (id: number) =>
  get<TrackSummary[]>(`/library/albums/${id}/tracks`);

export const getDuplicateAlbums = () =>
  get<DuplicateAlbumGroup[]>(`/library/albums/duplicates`);

export const mergeAlbums = (
  targetAlbumId: number,
  sourceAlbumIds: number[],
  albumArtist?: string,
) =>
  post<MergeAlbumsResponse>(`/library/albums/merge`, {
    target_album_id: targetAlbumId,
    source_album_ids: sourceAlbumIds,
    album_artist: albumArtist,
  });

export const mergeAllDuplicateAlbums = () =>
  post<MergeAllResponse>(`/library/albums/merge-all`);

// --- Tracks ---

export const getTracks = (limit = 50, offset = 0, genre?: string) => {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (genre) params.set("genre", genre);
  return get<PaginatedResponse<TrackSummary>>(`/library/tracks?${params}`);
};

export const getTrack = (id: number) => get<TrackDetail>(`/library/tracks/${id}`);

// --- Genres ---

export const getGenres = () => get<GenreSummary[]>(`/library/genres`);

// --- Search ---

export const search = (q: string) =>
  get<SearchResponse>(`/library/search?q=${encodeURIComponent(q)}`);

// S10: Semantic search — free-form natural language queries.
export const semanticSearch = (q: string, limit?: number) => {
  const params = new URLSearchParams({ q });
  if (limit) params.set("limit", String(limit));
  return get<SearchResponse>(`/library/search/semantic?${params.toString()}`);
};

// S4: Lyrics search — full-text search of lyrics content.
export const lyricsSearch = (q: string, limit?: number) => {
  const params = new URLSearchParams({ q });
  if (limit) params.set("limit", String(limit));
  return get<SearchResponse>(`/library/search/lyrics?${params.toString()}`);
};

// --- Playlists ---

export const getPlaylists = () => get<PlaylistResponse[]>(`/library/playlists`);

export const createPlaylist = (name: string, description?: string) =>
  post<PlaylistResponse>(`/library/playlists`, { name, description });

export const getPlaylist = (id: number) => get<PlaylistDetail>(`/library/playlists/${id}`);

export const deletePlaylist = (id: number) => del(`/library/playlists/${id}`);

export const addTrackToPlaylist = (playlistId: number, trackId: number) =>
  post(`/library/playlists/${playlistId}/tracks`, { track_id: trackId });

export const removeTrackFromPlaylist = (playlistId: number, trackId: number) =>
  del(`/library/playlists/${playlistId}/tracks/${trackId}`);

// --- Favourites ---

export const getFavourites = () => get<TrackSummary[]>(`/library/favourites`);

export const addFavourite = (trackId: number) =>
  post(`/library/favourites/${trackId}`);

export const removeFavourite = (trackId: number) =>
  del(`/library/favourites/${trackId}`);

// --- Play history ---

export const getHistory = (limit = 50) =>
  get<PlayHistoryEntry[]>(`/library/history?limit=${limit}`);

export const recordPlay = (trackId: number) =>
  post<PlayHistoryEntry>(`/library/history`, { track_id: trackId });

// --- Lyrics ---

export const getLyrics = (audioFileId: number) =>
  get<Lyrics>(`/lyrics/${audioFileId}`);

export const fetchLyrics = (audioFileId: number, artist?: string, title?: string) =>
  post<{ audio_file_id: number; fetched: boolean; lyrics: Lyrics | null; error: string | null }>(
    `/lyrics/${audioFileId}/fetch`,
    { artist, title },
  );

// --- Streaming ---

export const getStreamProfiles = () =>
  get<TranscodeProfile[]>(`/stream/profiles`);

export const streamUrl = (audioFileId: number, profile?: string, replaygain?: boolean) =>
  profile
    ? apiUrl(`/stream/${audioFileId}?profile=${profile}${replaygain ? "&replaygain=true" : ""}`)
    : apiUrl(`/stream/${audioFileId}`);

// S6: export/download URL for a track (original or transcoded).
export const exportUrl = (audioFileId: number, profile?: string) =>
  profile
    ? apiUrl(`/stream/${audioFileId}/export?profile=${profile}`)
    : apiUrl(`/stream/${audioFileId}/export`);

// S6: gapless playback — get stream info for the next track in the album.
export const getNextTrackInfo = (audioFileId: number, profile?: string) => {
  const params = new URLSearchParams();
  if (profile) params.set("profile", profile);
  const qs = params.toString();
  return get<StreamInfo>(`/stream/${audioFileId}/next-info${qs ? `?${qs}` : ""}`);
};

// --- Radio ---

export const radioPlay = (query: string, limit?: number) =>
  post<RadioPlayResponse>("/radio/play", { query, limit });

export const radioFeedback = (
  sessionId: string,
  trackId: number,
  kind: "like" | "less_like_this" | "more_like_this",
) =>
  post<{ ok: boolean }>("/radio/feedback", {
    session_id: sessionId,
    track_id: trackId,
    kind,
  });

export const getRadioSession = (sessionId: string) =>
  get<RadioSession>(`/radio/session/${sessionId}`);

export const radioNext = (sessionId: string, limit?: number) =>
  post<RadioNextResponse>(`/radio/session/${sessionId}/next`, { limit });

// --- Admin: ingest / scan ---

export const startScan = (sourcePath?: string, autoImport?: boolean) =>
  post<ScanRunResponse>("/ingest/scan", {
    ...(sourcePath ? { source_path: sourcePath } : {}),
    ...(autoImport ? { auto_import: true } : {}),
  });

export const listScans = () =>
  get<ScanStatusResponse[]>("/ingest/scans");

export const getScanStatus = (scanId: string) =>
  get<ScanStatusResponse>(`/ingest/scans/${scanId}`);

export const cancelScan = (scanId: string) =>
  post<ScanStatusResponse>(`/ingest/scans/${scanId}/cancel`);

export const commitScan = (scanId: string, dryRun: boolean) =>
  post<CommitScanResponse>(`/ingest/scans/${scanId}/commit`, { dry_run: dryRun });

export const rebuildLibrary = () =>
  post<RebuildResponse>("/ingest/rebuild", {});

// --- Admin: settings ---

export const getSettings = () =>
  get<ServerSettings>("/settings");

export const setMusicRoot = (musicRoot: string) =>
  put<MusicRootResponse>("/settings/music-root", { music_root: musicRoot });

// --- Admin: users & devices ---

export const getUsers = () => get<UserSummary[]>("/users");

export const createUser = (body: CreateUserBody) =>
  post<UserSummary>("/users", body);

export const getDevices = (userId?: number) =>
  get<DeviceEntry[]>(`/users/devices${userId ? `?user_id=${userId}` : ""}`);

export const revokeDevice = (deviceId: number) =>
  post<{ revoked: boolean }>(`/users/devices/${deviceId}/revoke`, {});

// --- Admin: connectivity ---

export const getConnectivityStatus = () =>
  get<ConnectivityStatusResponse>("/connectivity/status");

export const enableConnectivityProvider = (name: string) =>
  post<{ enabled: boolean }>("/connectivity/enable", { name });

export const disableConnectivityProvider = (name: string) =>
  post<{ disabled: boolean }>("/connectivity/disable", { name });

// S11: Tunnel management — start/stop/restart background tunnel processes.
export const startTunnel = (provider: string, localPort?: number, hostname?: string) =>
  post<TunnelStatusResponse>("/connectivity/tunnel/start", {
    provider,
    local_port: localPort ?? 8000,
    hostname: hostname ?? null,
  });

export const stopTunnel = (provider: string) =>
  post<TunnelStatusResponse>("/connectivity/tunnel/stop", { name: provider });

export const restartTunnel = (provider: string) =>
  post<TunnelStatusResponse>("/connectivity/tunnel/restart", { name: provider });

export const getTunnelHealth = () =>
  get<TunnelStatusResponse[]>("/connectivity/tunnel/health");

// --- Admin: integrity ---

export const getDuplicates = async (): Promise<DuplicateGroup[]> => {
  const resp = await get<{ exact: DuplicateGroup[]; fingerprint: DuplicateGroup[]; total_groups: number }>("/integrity/duplicates");
  return [...resp.exact, ...resp.fingerprint];
};

export const quarantineDuplicate = (id: string) =>
  post<{ quarantined: boolean }>(`/integrity/duplicates/${id}/quarantine`, {});

export const runIntegrityScan = () =>
  post<IntegrityScanResponse>("/integrity/scan", {});

export const getIntegrityReport = () =>
  get<IntegrityReport>("/integrity/report");

// --- Admin: ripping ---

export const getDrives = () => get<RipDrive[]>("/ripping/drives");

export const getRipJobs = () => get<RipJob[]>("/ripping/jobs");

// --- Metadata review ---

export const getMetadataReviews = () =>
  get<MetadataReview[]>("/metadata/reviews");

export const approveMetadataReview = (id: number) =>
  post(`/metadata/reviews/${id}/approve`, {});

export const rejectMetadataReview = (id: number) =>
  post(`/metadata/reviews/${id}/reject`, {});

export const rollbackMetadata = (snapshotId: string) =>
  post(`/metadata/rollback/${snapshotId}`, {});

export const matchMetadata = (audioFileId: number) =>
  post<MatchResponse>("/metadata/match", { audio_file_id: audioFileId });

// --- Artwork ---

export const discoverArtwork = (audioFileId: number) =>
  get<ArtworkDiscoverResponse>(`/artwork/discover/${audioFileId}`);

export const fetchArtwork = (albumId: number) =>
  post<FetchArtworkResponse>(`/artwork/fetch/${albumId}`, {});

export const selectArtwork = (albumId: number, relativePath: string) =>
  post<SelectArtworkResponse>(`/artwork/album/${albumId}/select`, { relative_path: relativePath });

export const uploadArtwork = (albumId: number, file: File) =>
  uploadFile<UploadArtworkResponse>(`/artwork/album/${albumId}/upload`, file, "file");

export const artworkCoverUrl = (albumId: number, size?: number) => {
  const base = apiUrl(`/artwork/album/${albumId}/cover`);
  return size ? `${base}?size=${size}` : base;
};

export const imageByPathUrl = (relativePath: string, size?: number) => {
  const base = apiUrl(`/artwork/image/${relativePath}`);
  return size ? `${base}?size=${size}` : base;
};

export const getArtistMd = (artistId: number) =>
  get<ArtistMdResponse>(`/artwork/artist/${artistId}/md`);

export const saveArtistMd = (artistId: number, markdown: string) =>
  post<ArtistMdResponse>(`/artwork/artist/${artistId}/md`, { markdown });

export const getAlbumMd = (albumId: number) =>
  get<AlbumMdResponse>(`/artwork/album/${albumId}/md`);

export const saveAlbumMd = (albumId: number, markdown: string) =>
  post<AlbumMdResponse>(`/artwork/album/${albumId}/md`, { markdown });

// --- Lyrics (extended) ---

export const getLyricsLrc = (audioFileId: number) =>
  get<LyricsLrcResponse>(`/lyrics/${audioFileId}/lrc`);

export const saveLyrics = (audioFileId: number, body: SaveLyricsBody) =>
  post<Lyrics>(`/lyrics/${audioFileId}`, body);

/**
 * Save full lyrics model (trackharbor.lyrics/1 schema) — sends the complete
 * Lyrics object with lines, sync mode, and word-level timing so the server
 * can persist structured lyrics (not just plain/LRC text).
 */
export const saveLyricsFull = (audioFileId: number, body: Lyrics) =>
  post<Lyrics>(`/lyrics/${audioFileId}`, body);

/** S10: Trigger forced alignment on plain lyrics (POST /lyrics/{id}/align). */
export const alignLyrics = (audioFileId: number) =>
  post<{ audio_file_id: number; aligned: boolean; lyrics: Lyrics | null; sync_mode: string; error: string | null }>(
    `/lyrics/${audioFileId}/align`,
    {},
  );

// --- Analysis ---

export const getAnalysis = (trackId: number) =>
  get<AnalysisDetail>(`/analysis/${trackId}`);

export const analyzeAudio = (audioFileId: number) =>
  post<AnalyzeResponse>(`/analysis/analyze/${audioFileId}`, {});

export const overrideAnalysis = (trackId: number, body: OverrideBody) =>
  post<AnalysisDetail>(`/analysis/${trackId}/override`, body);

// --- Federation ---

export const getFederationHosts = async (): Promise<FederationHost[]> => {
  const res = await get<{ hosts: FederationHost[] }>("/federation/hosts");
  return res.hosts ?? [];
};

export const addFederationHost = (body: AddFederationHostBody) =>
  post<FederationHost>("/federation/hosts", body);

export const removeFederationHost = (serverId: string) =>
  del(`/federation/hosts/${encodeURIComponent(serverId)}`);

export const federatedSearch = (q: string) =>
  get<FederationSearchResult[]>(`/federation/search?q=${encodeURIComponent(q)}`);

export const getLogicalRecording = (mbId: string) =>
  get<LogicalRecording>(`/federation/logical/${encodeURIComponent(mbId)}`);

// --- Backup ---

export const createBackup = () =>
  post<BackupResult>("/integrity/backup", {});

// --- Ripping (extended) ---

export const scanDisc = (device: string) =>
  post<DiscScanResult>("/ripping/scan", { device });

export const startRip = (device: string, outputDir: string, mbReleaseId?: string) =>
  post<RipStartResult>("/ripping/rip", {
    device,
    output_dir: outputDir,
    musicbrainz_release_id: mbReleaseId,
  });

export const getRipJob = (jobId: number) =>
  get<RipJobDetail>(`/ripping/jobs/${encodeURIComponent(jobId)}`);

export const pauseRipJob = (jobId: number) =>
  post<RipJobDetail>(`/ripping/jobs/${encodeURIComponent(jobId)}/pause`, {});

export const retryRipJob = (jobId: number) =>
  post<RipJobDetail>(`/ripping/jobs/${encodeURIComponent(jobId)}/retry`, {});

// --- Pairing code generation ---

export const generatePairingCode = (role?: string, ttlSeconds?: number) =>
  post<PairingCodeResponse>("/users/pairing/code", {
    role: role ?? "household",
    ttl_seconds: ttlSeconds ?? 600,
  });

// --- Generic jobs ---

export const getJob = (jobId: string) =>
  get<JobDetail>(`/jobs/${encodeURIComponent(jobId)}`);

// --- Streaming (extended) ---

export const getStreamInfo = (audioFileId: number) =>
  get<StreamInfo>(`/stream/${audioFileId}/info`);

// --- Connectivity (extended) ---

export const getRouteHints = () =>
  get<RouteHint[]>("/connectivity/route-hints");

// --- Ingest scan recovery ---

export const getScanManifest = (scanId: string) =>
  get<ScanManifest>(`/ingest/scans/${encodeURIComponent(scanId)}/manifest`);

export const recoverScan = () =>
  post<RecoverResponse>(`/ingest/recover`, {});

export const rollbackScan = () =>
  post<RollbackResponse>(`/ingest/rollback`, {});

// --- Version & auth ---

export const getApiVersion = () =>
  get<ApiVersion>(`/version`);

export const getAuthSchemes = () =>
  get<{ schemes: string[] }>(`/auth`);

// --- Federation (single host) ---

export const getFederationHost = (serverId: string) =>
  get<FederationHost>(`/federation/hosts/${encodeURIComponent(serverId)}`);

// --- Downloads (offline) ---

export const getDownloads = () => get<OfflineDownload[]>("/downloads");
export const createDownload = (body: CreateDownloadBody) =>
  post<OfflineDownload>("/downloads", body);
export const deleteDownload = (id: string) => del(`/downloads/${encodeURIComponent(id)}`);

// --- Exports ---

export const getExports = () => get<ExportJob[]>("/exports");
export const createExport = (body: CreateExportBody) =>
  post<ExportJob>("/exports", body);

// --- Playback profile ---

export const getPlaybackProfile = () => get<PlaybackProfile>("/playback/profile");
export const updatePlaybackProfile = (body: PlaybackProfile) =>
  put<PlaybackProfile>("/playback/profile", body);

// --- Library status ---

export const getLibraryStatus = () => get<LibraryStatus>("/library/status");

// --- Saved radio stations ---

export const getSavedStations = () => get<SavedStation[]>("/radio/stations");
export const createSavedStation = (body: CreateSavedStationBody) =>
  post<SavedStation>("/radio/stations", body);
export const deleteSavedStation = (id: string | number) =>
  del(`/radio/stations/${encodeURIComponent(id)}`);

// --- Connectivity pairing ---

export const generateConnectivityPair = () =>
  post<ConnectivityPairResponse>("/connectivity/pair", {});

// --- Wantlist ---

export interface WantlistEntry {
  id: number;
  title: string | null;
  artist: string | null;
  album: string | null;
  year: number | null;
  musicbrainz_recording_id: string | null;
  musicbrainz_release_id: string | null;
  acoustid_score: number | null;
  status: string;
  note: string | null;
  source: string;
  matched_track_id: number | null;
  in_library: boolean;
  created_at: string;
  updated_at: string;
}

export interface WantlistListResponse {
  items: WantlistEntry[];
  total: number;
}

export interface IdentifyResponse {
  identified: boolean;
  title: string | null;
  artist: string | null;
  album: string | null;
  musicbrainz_recording_id: string | null;
  score: number | null;
  in_library: boolean;
  matched_track_id: number | null;
  error: string | null;
}

export interface CreateWantlistEntryBody {
  title?: string;
  artist?: string;
  album?: string;
  year?: number;
  musicbrainz_recording_id?: string;
  note?: string;
}

export interface UpdateWantlistEntryBody {
  status?: string;
  note?: string;
  title?: string;
  artist?: string;
  album?: string;
}

export const getWantlist = (status?: string, limit = 100, offset = 0) => {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return get<WantlistListResponse>(`/wantlist?${params.toString()}`);
};

export const createWantlistEntry = (body: CreateWantlistEntryBody) =>
  post<WantlistEntry>("/wantlist", body);

export const updateWantlistEntry = (id: number, body: UpdateWantlistEntryBody) =>
  put<WantlistEntry>(`/wantlist/${id}`, body);

export const deleteWantlistEntry = (id: number) =>
  del<{ deleted: boolean; id: number }>(`/wantlist/${id}`);

export const identifyAudio = (audioBlob: Blob) => {
  const file = new File([audioBlob], "clip.webm", { type: audioBlob.type || "audio/webm" });
  return uploadFile<IdentifyResponse>("/wantlist/identify", file, "audio");
};
