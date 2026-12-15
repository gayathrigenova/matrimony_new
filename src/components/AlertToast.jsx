import { useEffect, useState } from "react";
import "./AlertToast.css";

const ALERT_EVENT = "app-alert";

export default function AlertToast() {
  const [notice, setNotice] = useState(null);
  const [isFadingOut, setIsFadingOut] = useState(false);

  useEffect(() => {
    const originalAlert = window.alert;
    const showAlert = (value) => {
      window.dispatchEvent(new CustomEvent(ALERT_EVENT, {
        detail: String(value ?? ""),
      }));
    };
    const receiveAlert = (event) => setNotice({ message: event.detail });
    const receiveLogoutSuccess = (event) => {
      setNotice({
        message: "Logged out successfully!",
        onClose: event.detail?.onClose,
        isLogoutSuccess: true,
      });
    };

    window.alert = showAlert;
    window.addEventListener(ALERT_EVENT, receiveAlert);
    window.addEventListener("app-logout-success", receiveLogoutSuccess);

    return () => {
      window.alert = originalAlert;
      window.removeEventListener(ALERT_EVENT, receiveAlert);
      window.removeEventListener("app-logout-success", receiveLogoutSuccess);
    };
  }, []);

  useEffect(() => {
    if (!notice) {
      setIsFadingOut(false);
      return undefined;
    }
    if (notice.isLogoutSuccess) {
      const fadeTimer = window.setTimeout(() => setIsFadingOut(true), 2700);
      const removeTimer = window.setTimeout(() => {
        setNotice(null);
        setIsFadingOut(false);
        notice.onClose?.();
      }, 3000);
      return () => {
        window.clearTimeout(fadeTimer);
        window.clearTimeout(removeTimer);
      };
    }
    if (notice.waitForClose) return undefined;
    const timeout = window.setTimeout(() => setNotice(null), notice.message.length > 220 ? 9000 : 6000);
    return () => window.clearTimeout(timeout);
  }, [notice]);

  if (!notice) return null;

  const duration = notice.isLogoutSuccess ? 3000 : (notice.message.length > 220 ? 9000 : 6000);
  const [title, ...details] = notice.message.split("\n").filter((line) => line.trim());
  const isError = /failed|unable|error|invalid|please/i.test(title);
  const closeNotice = () => {
    setNotice(null);
    notice.onClose?.();
  };

  return (
    <div className={`app-alert-toast ${isError ? "is-error" : "is-success"}${isFadingOut ? " is-fading-out" : ""}`} style={{ "--alert-duration": `${duration}ms` }} role="alert" aria-live="assertive">
      <span className="app-alert-icon" aria-hidden="true">{isError ? "!" : "✓"}</span>
      <div className="app-alert-content">
        <strong>{title || "Notice"}</strong>
        {details.length > 0 && <pre>{details.join("\n")}</pre>}
      </div>
      <button className="app-alert-close" type="button" aria-label="Close message" onClick={closeNotice}>
        ×
      </button>
      {!notice.waitForClose && <span key={notice.message} className="app-alert-progress" aria-hidden="true" />}
    </div>
  );
}
