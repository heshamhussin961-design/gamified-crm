import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { AppState, Platform } from "react-native";
import * as Notifications from "expo-notifications";
import { api, useSession } from "./context";
import { DEMO } from "./domain";
import { notificationRoute } from "./notificationRoute";
import {
  registerDevice,
  testDevicePush,
  PushStatus,
  beginPushSession,
} from "./pushDevice";

type Route = { kind: string; id?: string; nonce: number };
type State = {
  status: PushStatus;
  busy: boolean;
  received: boolean;
  accepted: boolean;
  route: Route | null;
  revision: number;
  enable: () => Promise<void>;
  test: () => Promise<void>;
};
const PushContext = createContext<State>(null!);
export const usePush = () => useContext(PushContext);
if (Platform.OS !== "web")
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: true,
      shouldSetBadge: false,
    }),
  });
export function PushProvider({ children }: { children: React.ReactNode }) {
  const { employee } = useSession();
  const [status, setStatus] = useState<PushStatus>("permission"),
    [busy, setBusy] = useState(false),
    [received, setReceived] = useState(false),
    [accepted, setAccepted] = useState(false),
    [route, setRoute] = useState<Route | null>(null);
  const epoch = useRef(0),
    last = useRef("");
  const [revision, setRevision] = useState(0);
  const register = useCallback(
    async (ask = false, token?: Notifications.DevicePushToken) => {
      const run = epoch.current;
      setBusy(true);
      try {
        const s = await registerDevice(api, ask, token);
        if (run === epoch.current) setStatus(s);
      } catch {
        if (run === epoch.current) setStatus("error");
      } finally {
        if (run === epoch.current) setBusy(false);
      }
    },
    [],
  );
  useEffect(() => {
    ++epoch.current;
    setRoute(null);
    setReceived(false);
    setAccepted(false);
    last.current = "";
    if (!employee || DEMO || Platform.OS === "web") {
      setStatus("unsupported");
      return;
    }
    beginPushSession();
    void register(false);
    const handle = (n: Notifications.Notification) => {
      const data = n.request.content.data || {};
      if (data.employee_id && data.employee_id !== employee.id) return;
      setRevision((value) => value + 1);
      if (data.kind === "self_test") setReceived(true);
    };
    const open = (r: Notifications.NotificationResponse) => {
      if (last.current === r.notification.request.identifier) return;
      last.current = r.notification.request.identifier;
      handle(r.notification);
      const target = notificationRoute(
        r.notification.request.content.data || {},
        String(employee.id),
      );
      if (target) setRoute({ ...target, nonce: Date.now() });
      void Notifications.clearLastNotificationResponseAsync();
    };
    const delivery = Notifications.addNotificationReceivedListener(handle);
    const responses =
      Notifications.addNotificationResponseReceivedListener(open);
    const tokens = Notifications.addPushTokenListener(
      (token) => void register(false, token),
    );
    let alive = true;
    void Notifications.getLastNotificationResponseAsync().then((r) => {
      if (alive && r) open(r);
    });
    const active = AppState.addEventListener("change", (s) => {
      if (s === "active") void register(false);
    });
    return () => {
      alive = false;
      ++epoch.current;
      delivery.remove();
      responses.remove();
      tokens.remove();
      active.remove();
    };
  }, [employee?.id, register]);
  return (
    <PushContext.Provider
      value={{
        status,
        busy,
        received,
        accepted,
        route,
        revision,
        enable: () => register(true),
        test: async () => {
          setBusy(true);
          setAccepted(false);
          setReceived(false);
          try {
            const r = await testDevicePush(api);
            setAccepted(r.accepted === true);
            if (!r.accepted) setStatus("error");
          } catch {
            setStatus("error");
          } finally {
            setBusy(false);
          }
        },
      }}
    >
      {children}
    </PushContext.Provider>
  );
}
