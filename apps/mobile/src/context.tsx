import React, {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
} from "react";
import { AppState } from "react-native";
import { DEMO, Language, Row, ApiError } from "./domain";
import {
  accessToken,
  authClient,
  deviceId,
  factorRequired,
  signIn,
  signOut,
  verifyCode,
  readLanguage,
  writeLanguage,
} from "./auth";
import { makeClient } from "./client";
import { demoApi, demoEmployee } from "./demo";
const liveApi = makeClient({
  fetch: (...a) => fetch(...a),
  token: accessToken,
  device: deviceId,
});
export const api: typeof liveApi = DEMO ? demoApi : liveApi;
type State = {
  language: Language;
  setLanguage: (l: Language) => void;
  employee: Row | null;
  setEmployee: (e: Row) => void;
  loading: boolean;
  factor: boolean;
  error: unknown;
  login: (email: string, password: string) => Promise<void>;
  verify: (code: string) => Promise<void>;
  logout: () => Promise<void>;
  retry: () => Promise<void>;
};
const Context = createContext<State>(null!);
export const useSession = () => useContext(Context);
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [language, updateLanguage] = useState<Language>("ar"),
    [employee, setEmployee] = useState<Row | null>(null),
    [loading, setLoading] = useState(true),
    [factor, setFactor] = useState(false),
    [error, setError] = useState<unknown>();
  const setLanguage = (language: Language) => {
    updateLanguage(language);
    if (!DEMO) void writeLanguage(language).catch(() => {});
  };
  useEffect(() => {
    if (!DEMO)
      void readLanguage()
        .then(updateLanguage)
        .catch(() => {});
  }, []);
  const load = useCallback(async (quiet = false) => {
    setError(undefined);
    if (!quiet) setLoading(true);
    try {
      if (DEMO) {
        setEmployee({ ...demoEmployee });
        return;
      }
      if (!(await accessToken())) {
        setEmployee(null);
        return;
      }
      if (await factorRequired()) {
        setEmployee(null);
        setFactor(true);
        return;
      }
      const d = await api("/api/me");
      setEmployee(d.employee);
      setFactor(false);
    } catch (e) {
      setEmployee(null);
      setError(e);
    } finally {
      if (!quiet) setLoading(false);
    }
  }, []);
  useEffect(() => {
    void load();
    if (DEMO) return;
    let alive = true;
    let dispose: undefined | (() => void);
    void authClient()
      .then((c) => {
        if (!alive) return;
        const { data } = c.auth.onAuthStateChange((event) => {
          if (event === "SIGNED_OUT") {
            setEmployee(null);
            setFactor(false);
          }
        });
        dispose = () => data.subscription.unsubscribe();
      })
      .catch(setError);
    return () => {
      alive = false;
      dispose?.();
    };
  }, [load]);
  useEffect(() => {
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active" && employee && !DEMO) void load(true);
    });
    return () => sub.remove();
  }, [employee?.id, load]);
  const login = async (email: string, password: string) => {
    setError(undefined);
    if (await signIn(email, password)) {
      setFactor(true);
      return;
    }
    await load();
  };
  const verify = async (code: string) => {
    await verifyCode(code);
    await load();
  };
  const logout = async () => {
    if (!DEMO) await signOut();
    setEmployee(null);
    setFactor(false);
    setError(undefined);
  };
  return (
    <Context.Provider
      value={{
        language,
        setLanguage,
        employee,
        setEmployee,
        loading,
        factor,
        error,
        login,
        verify,
        logout,
        retry: load,
      }}
    >
      {children}
    </Context.Provider>
  );
}
