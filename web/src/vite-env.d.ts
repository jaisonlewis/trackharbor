/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_TRACKHARBOR_SERVER_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
