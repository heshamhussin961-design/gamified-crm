import { createContext, useContext, useEffect, useState } from 'react';

type Mode = 'dark' | 'light';
const Ctx = createContext<{ mode: Mode; toggle: () => void }>({ mode: 'dark', toggle: () => {} });

/** وضع فاتح/غامق — بيتحفظ على الجهاز. */
export function ThemeModeProvider({ children }: { children: React.ReactNode }) {
  const [mode, setMode] = useState<Mode>(() => {
    try { return (localStorage.getItem('barq-theme') as Mode) || 'dark'; } catch { return 'dark'; }
  });
  useEffect(() => {
    document.documentElement.dataset.theme = mode;
    try { localStorage.setItem('barq-theme', mode); } catch { /* مش مهم */ }
  }, [mode]);
  return <Ctx.Provider value={{ mode, toggle: () => setMode((m) => (m === 'dark' ? 'light' : 'dark')) }}>{children}</Ctx.Provider>;
}
export const useThemeMode = () => useContext(Ctx);
