/**
 * TrackHarbor API type definitions.
 */

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ArtistSummary {
  artist_id: number;
  name: string;
  musicbrainz_id: string | null;
  album_count: number;
}

export interface ArtistDetail extends ArtistSummary {
  track_count: number;
  created_at: string;
}

export interface AlbumSummary {
  album_id: number;
  title: string;
  artist: string | null;
  year: number | null;
  genre: string | null;
  album_artist: string | null;
  musicbrainz_id: string | null;
  track_count: number;
}

export interface AlbumDetail extends AlbumSummary {
  artist_id: number | null;
  total_tracks: number | null;
  total_discs: number | null;
  track_count: number;
  created_at: string;
}

export interface DuplicateAlbumGroup {
  title: string;
  albums: AlbumSummary[];
}

export interface MergeAlbumsResponse {
  target_album_id: number;
  merged_count: number;
  tracks_moved: number;
  deleted_album_ids: number[];
}

export interface MergeAllResponse {
  groups_merged: number;
  total_albums_deleted: number;
  total_tracks_moved: number;
  deleted_album_ids: number[];
}

export interface TrackSummary {
  track_id: number;
  title: string;
  artist: string | null;
  artist_id: number | null;
  album: string | null;
  album_id: number | null;
  track_number: number | null;
  disc_number: number | null;
  duration_seconds: number | null;
  genre: string | null;
  musicbrainz_id: string | null;
}

export interface TrackDetail extends TrackSummary {
  artist_id: number | null;
  album_id: number | null;
  disc_number: number | null;
  audio_file_id: number | null;
  codec: string | null;
  file_size: number | null;
  stream_path: string | null;
}

export interface GenreSummary {
  name: string;
  album_count: number;
  track_count: number;
}

export interface SearchResponse {
  artists: ArtistSummary[];
  albums: AlbumSummary[];
  tracks: TrackSummary[];
}

export interface PlaylistResponse {
  playlist_id: number;
  name: string;
  description: string | null;
  track_count: number;
  created_at: string;
}

export interface PlaylistDetail extends PlaylistResponse {
  tracks: TrackSummary[];
}

export interface PlayHistoryEntry {
  track_id: number;
  title: string;
  artist: string | null;
  artist_id: number | null;
  album: string | null;
  album_id: number | null;
  played_at: string;
}

export interface ServerCapabilities {
  server: {
    server_id: string;
    display_name: string;
  };
  capabilities: Array<{
    name: string;
    enabled: boolean;
    version: string;
  }>;
}

/**
 * Server identity returned by GET /api/v1/server/identity.
 */
export interface ApiVersion {
  major: number;
  minor: number;
  patch: number;
  label?: string | null;
}

export interface ServerIdentity {
  server_id: string;
  display_name: string;
  api_version: ApiVersion;
  created_at: string;
}

/**
 * Response from POST /api/v1/users/pairing/pair.
 */
export interface PairingResponse {
  device_id: number;
  user_id: number;
  username: string;
  device_token: string;
}

export interface HealthStatus {
  status: string;
  server_id: string;
  version: string;
}

export interface LyricWord {
  text: string;
  time: number | null;
}

export interface LyricLine {
  text: string;
  time: number | null;
  words?: LyricWord[];
  /** Vocal track identifier for overlapping lines (duets, backing vocals). Default: "lead". */
  voice?: string;
}

export interface Lyrics {
  schema: string;
  title: string;
  artist: string;
  duration_seconds: number | null;
  synced: boolean;
  sync_mode?: "none" | "line" | "word";
  lines: LyricLine[];
  source: string;
  provenance: Record<string, unknown>;
}

export interface TranscodeProfile {
  name: string;
  codec: string;
  container: string;
  bitrate: string;
  content_type: string;
  description: string;
}

// --- Admin: ingest / scan ---

export interface ScanRunResponse {
  scan_run_id: number;
  state: string;
  file_count: number;
  summary: ScanSummary;
  files: ScannedFileEntry[];
  errors: string[];
}

export interface ScanSummary {
  file_count: number;
  codecs: Record<string, number>;
  error_count: number;
  with_artwork: number;
}

export interface ScannedFileEntry {
  relative_path: string;
  canonical_path: string;
  needs_move: boolean;
  file_hash: string;
  file_size: number;
  codec: string | null;
  sample_rate: number | null;
  bit_rate: number | null;
  channels: number | null;
  bit_depth: number | null;
  duration: number | null;
  tags: Record<string, unknown>;
  has_embedded_artwork: boolean;
  metadata: {
    artist: string;
    album: string;
    title: string;
    track_number: number | null;
    year: number | null;
    album_artist: string | null;
    genre: string | null;
  };
  errors: string[];
}

export interface ScanStatusResponse {
  scan_run_id: number;
  state: string;
  music_root: string;
  file_count: number;
  files_scanned: number;
  files_imported: number;
  files_skipped: number;
  current_path: string | null;
  summary: Record<string, unknown>;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface CommitScanResponse {
  scan_run_id: number;
  dry_run: boolean;
  move_count: number;
  skip_count: number;
  errors: string[];
  sidecars_written: string[];
  moves: Array<{ source: string; destination: string }>;
}

export interface RebuildResponse {
  rebuilt: boolean;
  [key: string]: unknown;
}

// --- Admin: settings ---

export interface ServerSettings {
  music_root: string | null;
  derived_data_root: string;
  environment: string;
  host: string;
  port: number;
}

export interface MusicRootResponse {
  music_root: string;
  created: boolean;
}

// --- Admin: users & devices ---

export interface UserSummary {
  user_id: number;
  username: string;
  display_name?: string | null;
  role?: string | null;
  created_at?: string | null;
}

export interface CreateUserBody {
  username: string;
  password?: string;
  display_name?: string;
  role?: string;
}

export interface DeviceEntry {
  device_id: number;
  device_name?: string | null;
  platform?: string | null;
  last_seen?: string | null;
  created_at?: string | null;
  active?: boolean;
}

// --- Admin: connectivity ---

export interface ConnectivityProvider {
  name: string;
  enabled: boolean;
  [key: string]: unknown;
}

export interface ConnectivityStatusResponse {
  providers: ConnectivityProvider[];
}

// --- Admin: integrity ---

export interface DuplicateRecommendation {
  keep: number;
  reason: string;
  demote: number[];
}

export interface DuplicateFile {
  audio_file_id: number;
  path: string;
  codec?: string | null;
  file_size?: number;
  sample_rate?: number | null;
  bit_depth?: number | null;
  quality_rank?: number;
  [key: string]: unknown;
}

export interface DuplicateGroup {
  group_id: string;
  fingerprint?: string | null;
  files: DuplicateFile[];
  recommendation?: DuplicateRecommendation | null;
  [key: string]: unknown;
}

export interface IntegrityReport {
  checksum_mismatches?: Array<Record<string, unknown>>;
  missing_files?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface IntegrityScanResponse {
  started: boolean;
  [key: string]: unknown;
}

// --- Admin: ripping ---

export interface RipDrive {
  drive_id: string;
  name?: string | null;
  [key: string]: unknown;
}

export interface RipJob {
  job_id: number;
  status?: string | null;
  [key: string]: unknown;
}

// --- Radio ---

export interface ScoredTrack {
  track_id: number;
  title: string;
  artist: string | null;
  artist_id: number | null;
  album: string | null;
  album_id: number | null;
  track_number: number | null;
  disc_number: number | null;
  duration_seconds: number | null;
  audio_file_id: number | null;
  genre: string | null;
  score: number;
  explanation: Record<string, unknown>;
}

export interface RadioPlayResponse {
  session_id: string;
  parsed_query: Record<string, unknown>;
  queue: ScoredTrack[];
  explanation: string;
}

export interface RadioSession {
  session_id: string;
  parsed_query: Record<string, unknown>;
  queue: ScoredTrack[];
  played: number[];
  liked: number[];
  less_like_this: number[];
  created_at: string;
}

export interface RadioNextResponse {
  session_id: string;
  tracks: ScoredTrack[];
  remaining: number;
}

// --- Metadata review ---

export interface MetadataReview {
  review_id: number;
  audio_file_id: number;
  audio_file_path: string;
  current_tags: Record<string, unknown>;
  suggested_tags: Record<string, unknown>;
  confidence: number;
  snapshot_id?: string | null;
  status?: string | null;
  created_at?: string | null;
}

export interface MatchResponse {
  audio_file_id: number;
  matched: boolean;
  confidence: number;
  suggested_tags: Record<string, unknown>;
  [key: string]: unknown;
}

// --- Artwork ---

export interface ArtworkInfo {
  relative_path: string;
  filename: string;
  is_cover: boolean;
  is_square: boolean;
  width: number | null;
  height: number | null;
  thumbnail_url: string | null;
}

export interface ArtworkDiscoverResponse {
  audio_file_id: number;
  album_id: number | null;
  album_dir: string | null;
  artworks: ArtworkInfo[];
  current_cover: string | null;
  [key: string]: unknown;
}

export interface FetchArtworkResponse {
  album_id: number;
  fetched: boolean;
  url: string | null;
  saved_path: string | null;
  error: string | null;
  [key: string]: unknown;
}

export interface SelectArtworkResponse {
  album_id: number;
  selected: boolean;
  cover_path: string | null;
  error: string | null;
}

export interface UploadArtworkResponse {
  album_id: number;
  uploaded: boolean;
  cover_path: string | null;
  error: string | null;
}

export interface ArtistMdResponse {
  artist_id: number;
  markdown: string;
  updated_at?: string | null;
}

export interface AlbumMdResponse {
  album_id: number;
  markdown: string;
  updated_at?: string | null;
}

// --- Lyrics ---

export interface LyricsLrcResponse {
  audio_file_id: number;
  lrc: string;
  synced: boolean;
}

export interface SaveLyricsBody {
  plain?: string;
  lrc?: string;
  locked_by_user?: boolean;
  source?: string;
}

// --- Analysis ---

export interface AnalysisDetail {
  track_id: number;
  audio_file_id: number | null;
  bpm: number | null;
  key: string | null;
  loudness: number | null;
  valence: number | null;
  arousal: number | null;
  danceability: number | null;
  party_score: number | null;
  moods: Array<{ name: string; score: number }>;
  styles: Array<{ name: string; score: number }>;
  embedding?: {
    dimension: number;
    model_version: string;
  } | null;
  model_version: string | null;
  provenance: Record<string, unknown>;
  overridden: boolean;
  [key: string]: unknown;
}

export interface AnalyzeResponse {
  audio_file_id: number;
  track_id: number | null;
  status: string;
  [key: string]: unknown;
}

export interface OverrideBody {
  bpm?: number;
  key?: string;
  moods?: Array<{ name: string; score: number }>;
  styles?: Array<{ name: string; score: number }>;
}

// --- Federation ---

export interface FederationHost {
  server_id: string;
  display_name: string;
  api_url: string;
  capabilities: string[];
  last_seen: string | null;
  online: boolean;
  [key: string]: unknown;
}

export interface FederationSearchResult {
  mb_recording_id: string | null;
  title: string;
  artist: string;
  album: string | null;
  sources: Array<{
    server_id: string;
    display_name: string;
    [key: string]: unknown;
  }>;
  [key: string]: unknown;
}

export interface LogicalRecording {
  mb_recording_id: string;
  title: string;
  artist: string;
  sources: Array<{
    server_id: string;
    display_name: string;
    audio_file_id?: number;
    [key: string]: unknown;
  }>;
  [key: string]: unknown;
}

export interface AddFederationHostBody {
  server_id: string;
  display_name: string;
  api_url: string;
}

// --- Backup ---

export interface BackupResult {
  database_path: string;
  config_path: string;
  created_at?: string;
  [key: string]: unknown;
}

// --- Ripping ---

export interface DiscRelease {
  id: string;
  title: string;
  date?: string | null;
  country?: string | null;
  [key: string]: unknown;
}

export interface DiscScanResult {
  disc_id: string;
  track_count: number;
  releases: DiscRelease[];
  [key: string]: unknown;
}

export interface RipStartResult {
  job_id: string;
  status: string;
  [key: string]: unknown;
}

export interface RipJobDetail {
  job_id: string;
  status: string;
  device?: string | null;
  output_dir?: string | null;
  musicbrainz_release_id?: string | null;
  progress?: number | null;
  error?: string | null;
  [key: string]: unknown;
}

// --- Pairing ---

export interface PairingCodeResponse {
  code: string;
  expires_at?: string | null;
  [key: string]: unknown;
}

// --- Jobs ---

export interface JobDetail {
  job_id: string;
  status: string;
  [key: string]: unknown;
}

// --- Streaming ---

export interface StreamProfile {
  name: string;
  codec: string;
  container: string;
  bitrate: string;
  content_type: string;
  description: string;
}

export interface StreamInfo {
  audio_file_id: number;
  profiles: StreamProfile[];
  replaygain_gain_db?: number | null;
  [key: string]: unknown;
}

// --- Connectivity ---

export interface RouteHint {
  id: string;
  provider: string;
  hint: string;
  [key: string]: unknown;
}

// --- Ingest scan recovery ---

export interface ScanManifest {
  music_root: string;
  file_count: number;
  summary: ScanSummary;
  files: ScannedFileEntry[];
}

export interface RecoverResponse {
  status: string;
  pending: Array<Record<string, unknown>>;
  done: Array<Record<string, unknown>>;
  failed: Array<Record<string, unknown>>;
}

export interface RollbackResponse {
  status: string;
  reversed: number;
  errors: string[];
}

// --- Downloads (offline) ---

export interface OfflineDownload {
  download_id: string;
  item_type: string;
  item_id: string;
  format_profile?: string | null;
  status?: string | null;
  progress?: number | null;
  error?: string | null;
  created_at?: string | null;
  [key: string]: unknown;
}

export interface CreateDownloadBody {
  item_type: string;
  item_id: string;
  format_profile?: string;
}

// --- Exports ---

export interface ExportJob {
  job_id: string;
  item_type: string;
  item_id: string;
  format?: string | null;
  include_sidecars?: boolean;
  status?: string | null;
  progress?: number | null;
  error?: string | null;
  created_at?: string | null;
  [key: string]: unknown;
}

export interface CreateExportBody {
  item_type: string;
  item_id: string;
  format?: string;
  include_sidecars?: boolean;
}

// --- Playback profile ---

export interface PlaybackProfile {
  local?: string | null;
  remote_wifi?: string | null;
  remote_mobile?: string | null;
  remote_high?: string | null;
  [key: string]: unknown;
}

// --- Library status ---

export interface LibraryStatus {
  total_artists: number;
  total_albums: number;
  total_tracks: number;
  total_audio_files: number;
  total_file_size: number;
  last_scan_date?: string | null;
  last_integrity_scan_date?: string | null;
  [key: string]: unknown;
}

// --- Saved radio stations ---

export interface SavedStation {
  station_id?: number | null;
  name: string;
  query: string;
  created_at?: string | null;
  [key: string]: unknown;
}

export interface CreateSavedStationBody {
  name: string;
  query: string;
}

// --- Connectivity pairing ---

export interface ConnectivityPairResponse {
  qr_payload?: Record<string, unknown> | null;
  server_identity?: Record<string, unknown> | null;
  connection_hints?: Array<Record<string, unknown>>;
  expires_at?: string | null;
  [key: string]: unknown;
}

// --- Tunnel management (S11) ---

export interface TunnelStartRequest {
  provider: string;
  local_port?: number;
  hostname?: string | null;
}

export interface TunnelStatusResponse {
  provider: string;
  tunnel_url: string | null;
  healthy: boolean;
  error: string | null;
}
