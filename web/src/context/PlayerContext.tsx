import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { TrackDetail } from "../api/types";
import { artworkCoverUrl, getStreamInfo, recordPlay, streamUrl } from "../api";

export type RepeatMode = "off" | "all" | "one";
export type StreamQuality = "original" | "opus160" | "opus128" | "opus96" | "opus64";
export type ReplayGainMode = "off" | "track" | "album";

interface PlayerContextValue {
  queue: TrackDetail[];
  currentIndex: number;
  current: TrackDetail | null;
  isPlaying: boolean;
  currentTime: number;
  duration: number;
  volume: number;
  shuffle: boolean;
  repeat: RepeatMode;
  quality: StreamQuality;
  isRemote: boolean;
  gapless: boolean;
  replayGainMode: ReplayGainMode;
  replayGainDb: number | null;
  isOfflineAvailable: boolean;
  playTrack: (track: TrackDetail) => void;
  playAlbum: (tracks: TrackDetail[]) => void;
  addToQueue: (track: TrackDetail) => void;
  removeFromQueue: (index: number) => void;
  clearQueue: () => void;
  toggle: () => void;
  stop: () => void;
  next: () => void;
  previous: () => void;
  seek: (time: number) => void;
  setVolume: (v: number) => void;
  toggleShuffle: () => void;
  cycleRepeat: () => void;
  setQuality: (q: StreamQuality) => void;
  toggleGapless: () => void;
  cycleReplayGain: () => void;
  cacheTrackForOffline: (track: TrackDetail) => Promise<void>;
  isTrackCachedOffline: (audioFileId: number) => Promise<boolean>;
}

const PlayerContext = createContext<PlayerContextValue | null>(null);

// S6 default remote profile: Opus 160 kbps.
const DEFAULT_REMOTE_PROFILE = "opus160";

// Media cache name for offline audio (S6 PWA offline).
const MEDIA_CACHE = "trackharbor-media-v1";

/**
 * Detect whether the client is likely on a different network than the
 * server (remote). Uses a simple heuristic: if the server URL hostname
 * is a private IP (192.168.x, 10.x, 172.16-31.x) or localhost, we
 * assume LAN; otherwise remote.
 */
function detectIsRemote(): boolean {
  try {
    const url = new URL(window.location.href);
    const host = url.hostname;
    if (host === "localhost" || host === "127.0.0.1" || host === "::1") return false;
    if (host.startsWith("192.168.") || host.startsWith("10.")) return false;
    // 172.16.0.0 – 172.31.255.255
    const parts = host.split(".");
    if (parts.length === 4 && parts[0] === "172") {
      const second = parseInt(parts[1], 10);
      if (second >= 16 && second <= 31) return false;
    }
    return true;
  } catch {
    return false;
  }
}

function profileFor(quality: StreamQuality): string | undefined {
  if (quality === "original") return undefined;
  // Frontend uses compact names (opus160) but the backend expects
  // underscore-separated names (opus_160). Map between them.
  const profileMap: Record<Exclude<StreamQuality, "original">, string> = {
    opus160: "opus_160",
    opus128: "opus_128",
    opus96: "opus_96",
    opus64: "opus_64",
  };
  return profileMap[quality];
}

function qualityLabel(quality: StreamQuality): string {
  const labels: Record<StreamQuality, string> = {
    original: "Original",
    opus160: "Opus 160",
    opus128: "Opus 128",
    opus96: "Opus 96",
    opus64: "Opus 64",
  };
  return labels[quality];
}

/**
 * Build the offline cache key for a given audio file + profile.
 * Used by both the Cache API storage and the service worker fetch handler.
 */
function offlineCacheKey(audioFileId: number, profile?: string): string {
  return profile
    ? `trackharbor:audio:${audioFileId}:${profile}`
    : `trackharbor:audio:${audioFileId}:original`;
}

export function PlayerProvider({ children }: { children: ReactNode }) {
  // S6 gapless: dual audio element approach. The "active" element is
  // currently playing; the "standby" element preloads the next track.
  // On track end, we swap them instantly for seamless transition.
  const audioARef = useRef<HTMLAudioElement | null>(null);
  const audioBRef = useRef<HTMLAudioElement | null>(null);
  // Which element is currently active (true = A, false = B).
  const activeIsARef = useRef(true);

  const [queue, setQueue] = useState<TrackDetail[]>([]);
  const [currentIndex, setCurrentIndex] = useState(-1);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolumeState] = useState(1);
  const [shuffle, setShuffle] = useState(false);
  const [repeat, setRepeat] = useState<RepeatMode>("off");
  const [quality, setQuality] = useState<StreamQuality>("original");
  const [isRemote, setIsRemote] = useState(false);
  const [gapless, setGapless] = useState(true);
  const [replayGainMode, setReplayGainMode] = useState<ReplayGainMode>("off");
  const [replayGainDb, setReplayGainDb] = useState<number | null>(null);
  const [isOfflineAvailable, setIsOfflineAvailable] = useState(false);

  // S6: network-aware quality negotiation. On first load, detect if we're
  // remote and default to Opus 160 (the S6 default remote profile).
  useEffect(() => {
    const remote = detectIsRemote();
    setIsRemote(remote);
    if (remote) {
      setQuality(DEFAULT_REMOTE_PROFILE as StreamQuality);
    }
  }, []);

  // Refs mirroring state for use in stable event handlers (audio "ended").
  const queueRef = useRef(queue);
  const indexRef = useRef(currentIndex);
  const shuffleRef = useRef(shuffle);
  const repeatRef = useRef(repeat);
  const qualityRef = useRef(quality);
  const volumeRef = useRef(volume);
  const gaplessRef = useRef(gapless);
  const replayGainModeRef = useRef(replayGainMode);
  const replayGainDbRef = useRef(replayGainDb);

  useEffect(() => { queueRef.current = queue; }, [queue]);
  useEffect(() => { indexRef.current = currentIndex; }, [currentIndex]);
  useEffect(() => { shuffleRef.current = shuffle; }, [shuffle]);
  useEffect(() => { repeatRef.current = repeat; }, [repeat]);
  useEffect(() => { qualityRef.current = quality; }, [quality]);
  useEffect(() => { volumeRef.current = volume; }, [volume]);
  useEffect(() => { gaplessRef.current = gapless; }, [gapless]);
  useEffect(() => { replayGainModeRef.current = replayGainMode; }, [replayGainMode]);
  useEffect(() => { replayGainDbRef.current = replayGainDb; }, [replayGainDb]);

  const current = currentIndex >= 0 ? queue[currentIndex] ?? null : null;

  // --- ReplayGain: Web Audio API gain node for loudness normalisation ---
  // Applied to the active audio element. For transcoded streams with
  // server-side replaygain=true, the client-side gain is skipped to
  // avoid double normalisation.
  const audioContextRef = useRef<AudioContext | null>(null);
  const gainNodeRef = useRef<GainNode | null>(null);
  const mediaSourceRef = useRef<MediaElementAudioSourceNode | null>(null);
  const webAudioActiveRef = useRef(false); // track if graph is connected

  /** Lazily create the Web Audio graph (audio -> source -> gain -> destination). */
  const _ensureAudioGraph = useCallback((): GainNode | null => {
    if (gainNodeRef.current) {
      // Graph already exists — just make sure the context is running.
      const ctx = audioContextRef.current;
      if (ctx && ctx.state === "suspended") {
        void ctx.resume();
      }
      return gainNodeRef.current;
    }
    const audio = activeIsARef.current ? audioARef.current : audioBRef.current;
    if (!audio) return null;
    try {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new Ctx();
      const source = ctx.createMediaElementSource(audio);
      const gain = ctx.createGain();
      gain.gain.value = 1; // neutral
      source.connect(gain);
      gain.connect(ctx.destination);
      audioContextRef.current = ctx;
      mediaSourceRef.current = source;
      gainNodeRef.current = gain;
      webAudioActiveRef.current = true;
      // AudioContext starts suspended — resume immediately so audio
      // doesn't go silent when the graph is created mid-playback.
      void ctx.resume();
      return gain;
    } catch {
      // MediaElementSource can only be created once per element; if it fails, skip gain.
      return null;
    }
  }, []);

  /** Apply the current ReplayGain value to the gain node (if active). */
  const _applyReplayGain = useCallback(() => {
    const gain = gainNodeRef.current;
    if (!gain) return;
    const mode = replayGainModeRef.current;
    const db = replayGainDbRef.current;
    if (mode === "off" || db == null) {
      gain.gain.value = 1;
    } else {
      // Convert dB to linear gain factor: 10^(db/20).
      gain.gain.value = Math.pow(10, db / 20);
    }
  }, []);

  /** Get the active audio element (the one currently playing or about to play). */
  const getActiveAudio = useCallback((): HTMLAudioElement => {
    return (activeIsARef.current ? audioARef.current : audioBRef.current)!;
  }, []);

  /** Get the standby audio element (for preloading the next track). */
  const getStandbyAudio = useCallback((): HTMLAudioElement => {
    return (activeIsARef.current ? audioBRef.current : audioARef.current)!;
  }, []);

  /**
   * S6 gapless: Preload the next track into the standby audio element.
   * The standby element is kept paused but with the src loaded, so when
   * the current track ends we can swap instantly without any loading gap.
   */
  const _preloadNext = useCallback(() => {
    if (!gaplessRef.current || shuffleRef.current) return;
    const q = queueRef.current;
    const idx = indexRef.current;
    if (idx < 0 || idx + 1 >= q.length) return;
    const nextTrack = q[idx + 1];
    if (!nextTrack?.audio_file_id) return;

    const standby = getStandbyAudio();
    // Only set src if it's different (avoid re-loading the same track).
    const expectedUrl = streamUrl(nextTrack.audio_file_id, profileFor(qualityRef.current));
    if (standby.src === expectedUrl) return; // already preloaded

    standby.pause();
    standby.src = expectedUrl;
    standby.preload = "auto";
    standby.load(); // begin buffering
  }, [getStandbyAudio]);

  /**
   * S6 gapless: Swap active and standby audio elements instantly.
   * The standby element (with next track preloaded) becomes active and
   * starts playing immediately. The old active becomes standby and is
   * cleared for future preloading.
   */
  const _swapToNext = useCallback(() => {
    const oldActive = getActiveAudio();
    const standby = getStandbyAudio();

    // The standby should already have the next track loaded.
    // Start playing it immediately.
    standby.volume = volumeRef.current;
    void standby.play().catch(() => {});

    // Clear the old active element for future preloading.
    oldActive.pause();
    oldActive.src = "";

    // Swap the active flag.
    activeIsARef.current = !activeIsARef.current;

    // Reconnect Web Audio graph to the new active element if needed.
    // Note: createMediaElementSource can only be called once per element,
    // so we need a separate gain node per element. For simplicity, we
    // skip Web Audio gain during gapless transitions and rely on
    // server-side ReplayGain for transcoded profiles instead.
    if (webAudioActiveRef.current && replayGainModeRef.current !== "off") {
      // Try to create a new source node for the new active element.
      // If it fails (already connected), the gain just won't apply.
      try {
        const ctx = audioContextRef.current;
        if (ctx) {
          const source = ctx.createMediaElementSource(standby);
          const gain = gainNodeRef.current;
          if (gain) {
            source.connect(gain);
          }
        }
      } catch {
        // Element already has a source node; skip.
      }
    }

    setIsPlaying(true);
  }, [getActiveAudio, getStandbyAudio]);

  /**
   * Initialise both audio elements with event listeners.
   * Called once on mount.
   */
  const _initAudioElements = useCallback(() => {
    if (audioARef.current && audioBRef.current) return;

    const createTimeUpdateHandler = (el: HTMLAudioElement) => () => {
      // Only update state from the active element.
      const isActive = (activeIsARef.current && el === audioARef.current) ||
                       (!activeIsARef.current && el === audioBRef.current);
      if (!isActive) return;
      setCurrentTime(el.currentTime);
      // S6: gapless preload — when within 3 seconds of the end, preload next track.
      if (el.duration > 0 && el.duration - el.currentTime < 3) {
        _preloadNext();
      }
    };

    const createLoadedMetadataHandler = (el: HTMLAudioElement) => () => {
      const isActive = (activeIsARef.current && el === audioARef.current) ||
                       (!activeIsARef.current && el === audioBRef.current);
      if (!isActive) return;
      setDuration(el.duration || 0);
    };

    const createPlayHandler = (el: HTMLAudioElement) => () => {
      const isActive = (activeIsARef.current && el === audioARef.current) ||
                       (!activeIsARef.current && el === audioBRef.current);
      if (!isActive) return;
      // Resume AudioContext on play (browsers suspend it until user gesture).
      if (audioContextRef.current?.state === "suspended") {
        void audioContextRef.current.resume();
      }
      setIsPlaying(true);
    };

    const createPauseHandler = (el: HTMLAudioElement) => () => {
      const isActive = (activeIsARef.current && el === audioARef.current) ||
                       (!activeIsARef.current && el === audioBRef.current);
      if (!isActive) return;
      setIsPlaying(false);
    };

    const createEndedHandler = (el: HTMLAudioElement) => () => {
      const isActive = (activeIsARef.current && el === audioARef.current) ||
                       (!activeIsARef.current && el === audioBRef.current);
      if (!isActive) return;

      const r = repeatRef.current;
      if (r === "one") {
        el.currentTime = 0;
        void el.play();
        return;
      }

      const q = queueRef.current;
      const idx = indexRef.current;

      if (shuffleRef.current && q.length > 1) {
        let nextIdx = idx;
        while (nextIdx === idx) {
          nextIdx = Math.floor(Math.random() * q.length);
        }
        setCurrentIndex(nextIdx);
        return;
      }

      if (idx + 1 < q.length) {
        // S6 gapless: if the next track is already preloaded in the
        // standby element, swap instantly instead of loading from scratch.
        const nextTrack = q[idx + 1];
        const standby = getStandbyAudio();
        const expectedUrl = nextTrack?.audio_file_id
          ? streamUrl(nextTrack.audio_file_id, profileFor(qualityRef.current))
          : "";

        if (gaplessRef.current && expectedUrl && standby.src === expectedUrl && standby.readyState >= 2) {
          // Seamless swap!
          _swapToNext();
          setCurrentIndex(idx + 1);
          // Preload the next-next track.
          setTimeout(() => _preloadNext(), 100);
        } else {
          // Fallback: normal transition (small gap).
          setCurrentIndex(idx + 1);
        }
      } else if (r === "all" && q.length > 0) {
        setCurrentIndex(0);
      } else {
        setIsPlaying(false);
      }
    };

    if (!audioARef.current) {
      const a = new Audio();
      a.addEventListener("timeupdate", createTimeUpdateHandler(a));
      a.addEventListener("loadedmetadata", createLoadedMetadataHandler(a));
      a.addEventListener("durationchange", createLoadedMetadataHandler(a));
      a.addEventListener("play", createPlayHandler(a));
      a.addEventListener("pause", createPauseHandler(a));
      a.addEventListener("ended", createEndedHandler(a));
      audioARef.current = a;
    }
    if (!audioBRef.current) {
      const b = new Audio();
      b.addEventListener("timeupdate", createTimeUpdateHandler(b));
      b.addEventListener("loadedmetadata", createLoadedMetadataHandler(b));
      b.addEventListener("durationchange", createLoadedMetadataHandler(b));
      b.addEventListener("play", createPlayHandler(b));
      b.addEventListener("pause", createPauseHandler(b));
      b.addEventListener("ended", createEndedHandler(b));
      audioBRef.current = b;
    }
  }, [_preloadNext, _swapToNext, getStandbyAudio]);

  // Initialise audio elements on mount.
  useEffect(() => {
    _initAudioElements();
  }, [_initAudioElements]);

  const loadAndPlay = useCallback((track: TrackDetail) => {
    if (!track.audio_file_id) return;
    _initAudioElements();
    const audio = getActiveAudio();
    // Clear standby.
    const standby = getStandbyAudio();
    standby.pause();
    standby.src = "";

    audio.pause();
    audio.src = streamUrl(track.audio_file_id, profileFor(qualityRef.current));
    audio.volume = volumeRef.current;
    void audio.play().catch(() => {});
    setCurrentTime(0);
    setDuration(track.duration_seconds ?? 0);
    recordPlay(track.track_id).catch(() => {});

    // ReplayGain: fetch stream info and apply gain if enabled.
    // Set up the Web Audio graph on first play (requires user gesture).
    if (replayGainModeRef.current !== "off") {
      _ensureAudioGraph();
      _applyReplayGain();
    }
    getStreamInfo(track.audio_file_id)
      .then((info) => {
        const db = (info as { replaygain_gain_db?: number | null }).replaygain_gain_db ?? null;
        setReplayGainDb(db);
      })
      .catch(() => setReplayGainDb(null));

    // S6: check if this track is available offline.
    _checkOfflineAvailable(track.audio_file_id, profileFor(qualityRef.current))
      .then(setIsOfflineAvailable)
      .catch(() => setIsOfflineAvailable(false));
  }, [getActiveAudio, getStandbyAudio, _initAudioElements, _ensureAudioGraph, _applyReplayGain]);

  // Load the current track whenever it changes (queue/index transitions).
  useEffect(() => {
    if (current) loadAndPlay(current);
  }, [current, loadAndPlay]);

  // Reload the current track when the stream quality profile changes.
  useEffect(() => {
    if (!current) return;
    const audio = getActiveAudio();
    if (!audio.src) return;
    audio.src = streamUrl(current.audio_file_id ?? 0, profileFor(quality));
    audio.volume = volumeRef.current;
    void audio.play().catch(() => {});
    setCurrentTime(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quality]);

  const playTrack = useCallback((track: TrackDetail) => {
    setQueue([track]);
    setCurrentIndex(0);
  }, []);

  const playAlbum = useCallback((tracks: TrackDetail[]) => {
    if (tracks.length === 0) return;
    setQueue(tracks);
    setCurrentIndex(0);
  }, []);

  const addToQueue = useCallback((track: TrackDetail) => {
    setQueue((q) => {
      const next = [...q, track];
      if (q.length === 0) setCurrentIndex(0);
      return next;
    });
  }, []);

  const removeFromQueue = useCallback((index: number) => {
    setQueue((q) => {
      if (index < 0 || index >= q.length) return q;
      const next = q.filter((_, i) => i !== index);
      const cur = indexRef.current;
      if (index === cur) {
        // Removed current: stop or shift.
        if (next.length === 0) {
          setCurrentIndex(-1);
          const audio = getActiveAudio();
          audio.pause(); audio.src = "";
          const standby = getStandbyAudio();
          standby.pause(); standby.src = "";
        } else if (index >= next.length) {
          setCurrentIndex(next.length - 1);
        } else {
          setCurrentIndex(index);
        }
      } else if (index < cur) {
        setCurrentIndex(cur - 1);
      }
      return next;
    });
  }, [getActiveAudio, getStandbyAudio]);

  const clearQueue = useCallback(() => {
    const audio = getActiveAudio();
    audio.pause(); audio.src = "";
    const standby = getStandbyAudio();
    standby.pause(); standby.src = "";
    setQueue([]);
    setCurrentIndex(-1);
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(0);
  }, [getActiveAudio, getStandbyAudio]);

  const toggle = useCallback(() => {
    const audio = getActiveAudio();
    if (!audio.src) return;
    if (audio.paused) void audio.play().catch(() => {});
    else audio.pause();
  }, [getActiveAudio]);

  const stop = useCallback(() => {
    const audio = getActiveAudio();
    audio.pause();
    audio.currentTime = 0;
    setIsPlaying(false);
  }, [getActiveAudio]);

  const next = useCallback(() => {
    const q = queueRef.current;
    const idx = indexRef.current;
    if (q.length === 0) return;
    if (shuffleRef.current && q.length > 1) {
      let n = idx;
      while (n === idx) n = Math.floor(Math.random() * q.length);
      setCurrentIndex(n);
      return;
    }
    if (idx + 1 < q.length) setCurrentIndex(idx + 1);
    else if (repeatRef.current === "all") setCurrentIndex(0);
  }, []);

  const previous = useCallback(() => {
    const audio = getActiveAudio();
    if (audio.currentTime > 3) {
      audio.currentTime = 0;
      return;
    }
    const q = queueRef.current;
    const idx = indexRef.current;
    if (q.length === 0) return;
    if (idx - 1 >= 0) setCurrentIndex(idx - 1);
    else if (repeatRef.current === "all") setCurrentIndex(q.length - 1);
  }, [getActiveAudio]);

  const seek = useCallback((time: number) => {
    const audio = getActiveAudio();
    audio.currentTime = time;
    setCurrentTime(time);
  }, [getActiveAudio]);

  const setVolume = useCallback((v: number) => {
    const clamped = Math.min(1, Math.max(0, v));
    setVolumeState(clamped);
    if (audioARef.current) audioARef.current.volume = clamped;
    if (audioBRef.current) audioBRef.current.volume = clamped;
  }, []);

  const toggleShuffle = useCallback(() => setShuffle((s) => !s), []);

  const cycleRepeat = useCallback(() => {
    setRepeat((r) => (r === "off" ? "all" : r === "all" ? "one" : "off"));
  }, []);

  const toggleGapless = useCallback(() => setGapless((g) => !g), []);

  const cycleReplayGain = useCallback(() => {
    setReplayGainMode((m) => (m === "off" ? "track" : m === "track" ? "album" : "off"));
  }, []);

  // Apply ReplayGain whenever the mode or gain value changes.
  useEffect(() => {
    if (replayGainMode !== "off") {
      _ensureAudioGraph();
    }
    // Even when turning RG off, make sure the context is resumed so
    // audio doesn't go silent (the graph stays connected once created).
    const ctx = audioContextRef.current;
    if (ctx && ctx.state === "suspended") {
      void ctx.resume();
    }
    _applyReplayGain();
  }, [replayGainMode, replayGainDb, _ensureAudioGraph, _applyReplayGain]);

  // Sync volume on mount.
  useEffect(() => {
    if (audioARef.current) audioARef.current.volume = volume;
    if (audioBRef.current) audioBRef.current.volume = volume;
  }, [volume]);

  // --- S6: Media Session API integration (background audio) ---
  useEffect(() => {
    if (!("mediaSession" in navigator)) return;
    const ms = navigator.mediaSession;
    if (current) {
      // Build artwork URLs for the now-playing notification.
      const artwork = current.album_id
        ? [
            { src: artworkCoverUrl(current.album_id, 96), sizes: "96x96", type: "image/jpeg" },
            { src: artworkCoverUrl(current.album_id, 256), sizes: "256x256", type: "image/jpeg" },
            { src: artworkCoverUrl(current.album_id, 512), sizes: "512x512", type: "image/jpeg" },
          ]
        : [];
      ms.metadata = new MediaMetadata({
        title: current.title,
        artist: current.artist ?? "",
        album: current.album ?? "",
        artwork,
      });
    } else {
      ms.metadata = null;
    }

    // Full action handler set for background audio controls.
    ms.setActionHandler("play", () => toggle());
    ms.setActionHandler("pause", () => toggle());
    ms.setActionHandler("nexttrack", () => next());
    ms.setActionHandler("previoustrack", () => previous());
    ms.setActionHandler("seekto", (details) => {
      if (details.seekTime != null) seek(details.seekTime);
    });
    ms.setActionHandler("seekbackward", (details) => {
      const audio = getActiveAudio();
      const offset = details.seekOffset ?? 10;
      audio.currentTime = Math.max(0, audio.currentTime - offset);
    });
    ms.setActionHandler("seekforward", (details) => {
      const audio = getActiveAudio();
      const offset = details.seekOffset ?? 10;
      audio.currentTime = Math.min(audio.duration || 0, audio.currentTime + offset);
    });
    ms.setActionHandler("stop", () => stop());

    // Update position state for the media session (progress bar in notification).
    const audio = getActiveAudio();
    if ("setPositionState" in ms && audio && audio.duration) {
      try {
        ms.setPositionState({
          duration: audio.duration,
          position: audio.currentTime,
          playbackRate: audio.playbackRate,
        });
      } catch {
        // setPositionState can throw if values are invalid; ignore.
      }
    }

    return () => {
      ms.setActionHandler("play", null);
      ms.setActionHandler("pause", null);
      ms.setActionHandler("nexttrack", null);
      ms.setActionHandler("previoustrack", null);
      ms.setActionHandler("seekto", null);
      ms.setActionHandler("seekbackward", null);
      ms.setActionHandler("seekforward", null);
      ms.setActionHandler("stop", null);
    };
  }, [current, toggle, next, previous, seek, stop, getActiveAudio]);

  // Update position state periodically for the media session notification.
  useEffect(() => {
    if (!("mediaSession" in navigator) || !("setPositionState" in navigator.mediaSession)) return;
    const interval = setInterval(() => {
      const audio = getActiveAudio();
      if (!isPlaying || !audio.duration) return;
      try {
        navigator.mediaSession.setPositionState({
          duration: audio.duration,
          position: audio.currentTime,
          playbackRate: audio.playbackRate,
        });
      } catch {
        // ignore
      }
    }, 1000);
    return () => clearInterval(interval);
  }, [isPlaying, getActiveAudio]);

  // --- S6: Offline audio caching via Cache API ---
  // Check if a track is available in the offline media cache.
  const _checkOfflineAvailable = useCallback(
    async (audioFileId: number, profile?: string): Promise<boolean> => {
      if (!("caches" in window)) return false;
      try {
        const cache = await caches.open(MEDIA_CACHE);
        const key = offlineCacheKey(audioFileId, profile);
        const match = await cache.match(key);
        return !!match;
      } catch {
        return false;
      }
    },
    [],
  );

  // Cache a track for offline playback. Fetches the audio blob and stores
  // it in the Cache API with the track's metadata.
  const cacheTrackForOffline = useCallback(
    async (track: TrackDetail): Promise<void> => {
      if (!track.audio_file_id || !("caches" in window)) return;
      const prof = profileFor(qualityRef.current);
      const url = streamUrl(track.audio_file_id, prof);
      const cache = await caches.open(MEDIA_CACHE);
      // Fetch the full audio file as a blob.
      const resp = await fetch(url);
      if (!resp.ok) throw new Error(`Failed to fetch audio: ${resp.status}`);
      const blob = await resp.blob();
      const key = offlineCacheKey(track.audio_file_id, prof);
      // Store as a Response with the blob body.
      const cachedResp = new Response(blob, {
        status: 200,
        headers: {
          "Content-Type": blob.type,
          "Content-Length": String(blob.size),
          "X-TrackHarbor-Track-Id": String(track.track_id),
          "X-TrackHarbor-Audio-File-Id": String(track.audio_file_id),
        },
      });
      await cache.put(key, cachedResp);
      if (current?.audio_file_id === track.audio_file_id) {
        setIsOfflineAvailable(true);
      }
    },
    [current],
  );

  const isTrackCachedOffline = useCallback(
    async (audioFileId: number): Promise<boolean> => {
      const prof = profileFor(qualityRef.current);
      return _checkOfflineAvailable(audioFileId, prof);
    },
    [_checkOfflineAvailable],
  );

  const value = useMemo<PlayerContextValue>(() => ({
    queue,
    currentIndex,
    current,
    isPlaying,
    currentTime,
    duration,
    volume,
    shuffle,
    repeat,
    quality,
    isRemote,
    gapless,
    replayGainMode,
    replayGainDb,
    isOfflineAvailable,
    playTrack,
    playAlbum,
    addToQueue,
    removeFromQueue,
    clearQueue,
    toggle,
    stop,
    next,
    previous,
    seek,
    setVolume,
    toggleShuffle,
    cycleRepeat,
    setQuality,
    toggleGapless,
    cycleReplayGain,
    cacheTrackForOffline,
    isTrackCachedOffline,
  }), [
    queue, currentIndex, current, isPlaying, currentTime, duration, volume,
    shuffle, repeat, quality, isRemote, gapless, replayGainMode, replayGainDb,
    isOfflineAvailable,
    playTrack, playAlbum, addToQueue, removeFromQueue,
    clearQueue, toggle, stop, next, previous, seek, setVolume, toggleShuffle,
    cycleRepeat, toggleGapless, cycleReplayGain,
    cacheTrackForOffline, isTrackCachedOffline,
  ]);

  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>;
}

export function usePlayer() {
  const ctx = useContext(PlayerContext);
  if (!ctx) throw new Error("usePlayer must be used within PlayerProvider");
  return ctx;
}

export { qualityLabel, MEDIA_CACHE, offlineCacheKey };
