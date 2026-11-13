import React, {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  useRef,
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
import { detachDevice } from "./pushDevice";
let sessionExpired: (() => void) | undefined;
const liveApi = makeClient({
  fetch: (...a) => fetch(...a),
  token: accessToken,
  device: deviceId,
  expired: () => sessionExpired?.(),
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
  const epoch = useRef(0);
  const [language, updateLanguage] = useState<Language>("ar"),
    [employee, setEmployee] = useState<Row | null>(null),
    [loading, setLoading] = useState(true),
    [factor, setFactor] = useState(false),
    [error, setError] = useState<unknown>();
  const setLanguage = (language: Language) => {
    updateLanguage(language);
    if (!DEMO) void writeLanguage(language).catch(() => {});
    if (!DEMO && employee)
      void api("/api/me/language", { lang: language }).catch(setError);
  };
  useEffect(() => {
    if (!DEMO)
      void readLanguage()
        .then(updateLanguage)
        .catch(() => {});
  }, []);
  const load = useCallback(async (quiet = false) => {
    const requestEpoch = ++epoch.current;
    setError(undefined);
    if (!quiet) setLoading(true);
    try {
      if (DEMO) {
        setEmployee({ ...demoEmployee });
        return;
      }
      const token = await accessToken();
      if (requestEpoch !== epoch.current) return;
      if (!token) {
        setEmployee(null);
        return;
      }
      const needsFactor = await factorRequired();
      if (requestEpoch !== epoch.current) return;
      if (needsFactor) {
        setEmployee(null);
        setFactor(true);
        return;
      }
      const d = await api("/api/me");
      if (requestEpoch !== epoch.current) return;
      setEmployee(d.employee);
      setFactor(false);
    } catch (e) {
      if (requestEpoch !== epoch.current) return;
      setEmployee(null);
      setError(e);
    } finally {
      if (!quiet && requestEpoch === epoch.current) setLoading(false);
    }
  }, []);
  useEffect(() => {
    sessionExpired = () => {
      ++epoch.current;
      setEmployee(null);
      setFactor(false);
      setLoading(false);
      setError(new ApiError(401));
    };
    void load();
    if (DEMO) return;
    let alive = true;
    let dispose: undefined | (() => void);
    void authClient()
      .then((c) => {
        if (!alive) return;
        const { data } = c.auth.onAuthStateChange((event) => {
          if (event === "SIGNED_OUT") {
            ++epoch.current;
            setEmployee(null);
            setFactor(false);
            setLoading(false);
          }
        });
        dispose = () => data.subscription.unsubscribe();
      })
      .catch(setError);
    return () => {
      alive = false;
      ++epoch.current;
      sessionExpired = undefined;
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
    ++epoch.current;
    // Revoke this device before ending its authenticated session. A failure is
    // visible, so the user can retry instead of silently leaving it subscribed.
    if (!DEMO) {
      await detachDevice(api);
      await signOut();
    }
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
        setEmployee: (next) =>
          setEmployee((current) =>
            current && current.id === next.id ? next : current,
          ),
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
