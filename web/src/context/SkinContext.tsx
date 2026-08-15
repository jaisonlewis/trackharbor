import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

export type SkinPreset = "steel" | "midnight" | "paper" | "neon" | "nightwave";

interface SkinContextValue {
  skin: SkinPreset;
  setSkin: (s: SkinPreset) => void;
}

const SkinContext = createContext<SkinContextValue | null>(null);

const STORAGE_KEY = "trackharbor.skin";

export function SkinProvider({ children }: { children: ReactNode }) {
  const [skin, setSkinState] = useState<SkinPreset>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY) as SkinPreset | null;
      if (saved && ["steel", "midnight", "paper", "neon", "nightwave"].includes(saved)) {
        return saved;
      }
    } catch {
      // localStorage not available
    }
    return "nightwave"; // default to the original spec palette
  });

  const setSkin = (s: SkinPreset) => {
    setSkinState(s);
    try {
      localStorage.setItem(STORAGE_KEY, s);
    } catch {
      // ignore
    }
  };

  // Apply the skin class to the document body
  useEffect(() => {
    document.body.className = `th-skin ${skin !== "steel" ? skin : ""}`.trim();
  }, [skin]);

  return (
    <SkinContext.Provider value={{ skin, setSkin }}>
      {children}
    </SkinContext.Provider>
  );
}

export function useSkin() {
  const ctx = useContext(SkinContext);
  if (!ctx) throw new Error("useSkin must be used within SkinProvider");
  return ctx;
}
