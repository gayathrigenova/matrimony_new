import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Heart, Star } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import "./ProfileInterestActions.css";

export default function ProfileInterestActions({ profileId, className = "" }) {
  const navigate = useNavigate();
  const token = localStorage.getItem("access_token");
  const [profileState, setProfileState] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [retryKey, setRetryKey] = useState(0);
  const [busy, setBusy] = useState("");
  const [feedback, setFeedback] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [sendInterestConfirmOpen, setSendInterestConfirmOpen] = useState(false);
  const [shortlistConfirmOpen, setShortlistConfirmOpen] = useState(false);

  useEffect(() => {
    let active = true;
    if (!profileId || !token) return () => {
      active = false;
    };

    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetchWithTokenRefresh(`${API_URL}/registrations/${profileId}/interest/`, { headers }),
      fetchWithTokenRefresh(`${API_URL}/registrations/${profileId}/shortlist/`, { headers }),
    ])
      .then(async ([interestResponse, shortlistResponse]) => {
        const [interestData, shortlistData] = await Promise.all([
          readApiResponse(interestResponse),
          readApiResponse(shortlistResponse),
        ]);
        if (!interestResponse.ok || !shortlistResponse.ok) {
          throw new Error(
            interestData.detail ||
            shortlistData.detail ||
            "Could not load profile actions.",
          );
        }
        if (active) {
          setProfileState({
            profileId,
            interest: interestData.interest_id
              ? {
                  id: interestData.interest_id,
                  status: interestData.status,
                  is_read: interestData.is_read,
                }
              : null,
            isSelf: Boolean(interestData.is_self),
            shortlisted: Boolean(shortlistData.is_shortlisted),
          });
          setLoadError(null);
        }
      })
      .catch((error) => {
        if (active) setLoadError({ profileId, message: error.message || "Could not load profile actions." });
      });

    return () => {
      active = false;
    };
  }, [profileId, token, retryKey]);

  const currentState = profileState?.profileId === profileId ? profileState : null;
  const currentLoadError = loadError?.profileId === profileId ? loadError.message : "";
  const currentFeedback = feedback?.profileId === profileId ? feedback : null;
  const loading = Boolean(token) && !currentState && !currentLoadError;

  const updateState = (changes) => {
    setProfileState((previous) => ({
      profileId,
      interest: previous?.profileId === profileId ? previous.interest : null,
      isSelf: previous?.profileId === profileId ? previous.isSelf : false,
      shortlisted: previous?.profileId === profileId ? previous.shortlisted : false,
      ...changes,
    }));
  };

  const showFeedback = (type, text) => setFeedback({ profileId, type, text });
  const requireLogin = () => navigate("/login");

  const handleSendInterest = async () => {
    if (!token) return requireLogin();
    if (busy || !currentState || currentState.isSelf || currentState.interest) return;
    setBusy("interest");
    setFeedback(null);
    try {
      const response = await fetchWithTokenRefresh(`${API_URL}/registrations/${profileId}/interest/`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });
      const data = await readApiResponse(response);
      if (!response.ok) {
        if (data.interest_id && data.status) {
          updateState({
            interest: {
              id: data.interest_id,
              status: data.status,
              is_read: data.is_read,
            },
          });
        }
        throw new Error(data.detail || "Could not send interest.");
      }
      updateState({
        interest: {
          id: data.interest_id,
          status: data.status,
          is_read: data.is_read,
        },
      });
      showFeedback("success", "Interest sent successfully.");
    } catch (error) {
      showFeedback("error", error.message || "Could not send interest.");
    } finally {
      setBusy("");
    }
  };

  const handleInterestClick = () => {
    if (!token) return requireLogin();
    if (busy || !currentState) return;
    if (currentState.interest?.status === "PENDING") {
      setConfirmOpen(true);
    } else if (!currentState.interest) {
      setSendInterestConfirmOpen(true);
    }
  };

  const handleSendInterestConfirmed = async () => {
    setSendInterestConfirmOpen(false);
    await handleSendInterest();
  };

  const handleCancelInterest = async () => {
    const interest = currentState?.interest;
    if (!interest?.id || interest.status !== "PENDING" || busy) return;
    setBusy("cancel");
    setFeedback(null);
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/interest/${interest.id}/cancel/`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      const data = await readApiResponse(response);
      if (!response.ok) {
        if (data.status && data.status !== "PENDING") {
          updateState({
            interest: { ...interest, status: data.status, is_read: data.is_read },
          });
        }
        throw new Error(data.detail || "Could not cancel interest.");
      }
      updateState({ interest: null });
      setConfirmOpen(false);
      showFeedback("success", "Interest cancelled successfully.");
    } catch (error) {
      showFeedback("error", error.message || "Could not cancel interest.");
    } finally {
      setBusy("");
    }
  };

  const handleShortlistClick = () => {
    if (!token) return requireLogin();
    if (busy || !currentState || currentState.isSelf) return;
    if (!currentState.shortlisted) {
      setShortlistConfirmOpen(true);
    } else {
      handleShortlist();
    }
  };

  const handleShortlistConfirmed = async () => {
    setShortlistConfirmOpen(false);
    await handleShortlist();
  };

  const handleShortlist = async () => {
    if (!token) return requireLogin();
    if (busy || !currentState || currentState.isSelf) return;
    setBusy("shortlist");
    setFeedback(null);
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/${profileId}/shortlist${currentState.shortlisted ? "/remove" : ""}/`,
        {
          method: currentState.shortlisted ? "DELETE" : "POST",
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(data.detail || "Could not update shortlist.");
      updateState({ shortlisted: !currentState.shortlisted });
      showFeedback(
        "success",
        currentState.shortlisted ? "Profile removed from shortlist." : "Profile added to shortlist.",
      );
    } catch (error) {
      showFeedback("error", error.message || "Could not update shortlist.");
    } finally {
      setBusy("");
    }
  };

  if (currentState?.isSelf) return null;

  return (
    <>
      <div className={`profile-interest-actions ${className}`.trim()}>
        {!token ? (
          <button className="btn-action-primary" type="button" onClick={requireLogin}>
            Log in to manage interest
          </button>
        ) : loading ? (
          <>
            <button className="btn-action-primary" type="button" disabled>
              <span className="profile-action-button-content">
                Send Interest
                <Heart
                  className="profile-action-indicator profile-action-indicator--heart"
                  size={15}
                  aria-hidden="true"
                />
              </span>
            </button>
            <button className="btn-action-secondary" type="button" disabled>
              <span className="profile-action-button-content">
                Shortlist
                <Star
                  className="profile-action-indicator profile-action-indicator--star"
                  size={15}
                  aria-hidden="true"
                />
              </span>
            </button>
            <span className="profile-actions-status" role="status">Loading profile actions…</span>
          </>
        ) : currentLoadError ? (
          <div className="profile-actions-error" role="alert">
            <span>{currentLoadError}</span>
            <button
              type="button"
              onClick={() => {
                setLoadError(null);
                setRetryKey((current) => current + 1);
              }}
            >
              Retry
            </button>
          </div>
        ) : (
          <>
            <button
              className={`btn-action-primary${currentState.interest?.status === "PENDING" ? " is-selected" : ""}`}
              type="button"
              onClick={handleInterestClick}
              disabled={
                Boolean(busy) ||
                Boolean(currentState.interest && currentState.interest.status !== "PENDING")
              }
            >
              <span className="profile-action-button-content">
                {busy === "interest"
                  ? "Sending..."
                  : busy === "cancel"
                    ? "Cancelling..."
                    : currentState.interest?.status === "PENDING"
                      ? "Interest Sent"
                      : currentState.interest
                        ? `Interest ${currentState.interest.status.toLowerCase()}`
                        : "Send Interest"}
                <Heart
                  className={`profile-action-indicator profile-action-indicator--heart${currentState.interest ? " is-active" : ""}`}
                  size={15}
                  fill={currentState.interest ? "currentColor" : "none"}
                  aria-hidden="true"
                />
              </span>
            </button>
            <button
              className={`btn-action-secondary${currentState.shortlisted ? " is-selected" : ""}`}
              type="button"
              onClick={handleShortlistClick}
              disabled={Boolean(busy)}
            >
              <span className="profile-action-button-content">
                {busy === "shortlist"
                  ? "Updating..."
                  : currentState.shortlisted
                    ? "Shortlisted"
                    : "Shortlist"}
                <Star
                  className={`profile-action-indicator profile-action-indicator--star${currentState.shortlisted ? " is-active" : ""}`}
                  size={15}
                  fill={currentState.shortlisted ? "currentColor" : "none"}
                  aria-hidden="true"
                />
              </span>
            </button>
          </>
        )}
        {currentFeedback && (
          <p
            className={`profile-interest-feedback ${currentFeedback.type}`}
            role={currentFeedback.type === "error" ? "alert" : "status"}
          >
            {currentFeedback.text}
          </p>
        )}
      </div>
      {sendInterestConfirmOpen && createPortal(
        <div
          className="interest-confirm-overlay"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !busy) {
              setSendInterestConfirmOpen(false);
            }
          }}
        >
          <section
            className="interest-confirm-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="send-interest-title"
          >
            <h2 id="send-interest-title">Do you want to send interest? An SMS notification will be sent to the member.</h2>
            <div className="interest-confirm-actions">
              <button
                type="button"
                className="btn-action-secondary"
                onClick={() => setSendInterestConfirmOpen(false)}
                disabled={busy === "interest"}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn-action-primary"
                onClick={handleSendInterestConfirmed}
                disabled={busy === "interest"}
              >
                {busy === "interest" ? "Sending..." : "Confirm"}
              </button>
            </div>
          </section>
        </div>,
        document.body,
      )}
      {shortlistConfirmOpen && createPortal(
        <div
          className="interest-confirm-overlay"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && busy !== "shortlist") {
              setShortlistConfirmOpen(false);
            }
          }}
        >
          <section
            className="interest-confirm-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="shortlist-title"
          >
            <h2 id="shortlist-title">Do you want to shortlist this profile? An SMS notification will be sent to the member.</h2>
            <div className="interest-confirm-actions">
              <button
                type="button"
                className="btn-action-secondary"
                onClick={() => setShortlistConfirmOpen(false)}
                disabled={busy === "shortlist"}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn-action-primary"
                onClick={handleShortlistConfirmed}
                disabled={busy === "shortlist"}
              >
                {busy === "shortlist" ? "Updating..." : "Confirm"}
              </button>
            </div>
          </section>
        </div>,
        document.body,
      )}
      {sendInterestConfirmOpen && createPortal(
        <div className="interest-confirm-overlay" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget && busy !== 'interest') setSendInterestConfirmOpen(false); }}>
          <section className="interest-confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="si-title">
            <h2 id="si-title">Do you want to send interest? An SMS notification will be sent to the member.</h2>
            <div className="interest-confirm-actions">
              <button type="button" className="btn-action-secondary" onClick={() => setSendInterestConfirmOpen(false)} disabled={busy === 'interest'}>Cancel</button>
              <button type="button" className="btn-action-primary" onClick={handleSendInterestConfirmed} disabled={busy === 'interest'}>{busy === 'interest' ? 'Sending...' : 'Confirm'}</button>
            </div>
          </section>
        </div>,
        document.body,
      )}
      {shortlistConfirmOpen && createPortal(
        <div className="interest-confirm-overlay" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget && busy !== 'shortlist') setShortlistConfirmOpen(false); }}>
          <section className="interest-confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="sl-title">
            <h2 id="sl-title">Do you want to shortlist this profile? An SMS notification will be sent to the member.</h2>
            <div className="interest-confirm-actions">
              <button type="button" className="btn-action-secondary" onClick={() => setShortlistConfirmOpen(false)} disabled={busy === 'shortlist'}>Cancel</button>
              <button type="button" className="btn-action-primary" onClick={handleShortlistConfirmed} disabled={busy === 'shortlist'}>{busy === 'shortlist' ? 'Updating...' : 'Confirm'}</button>
            </div>
          </section>
        </div>,
        document.body,
      )}
    </>
  );
}
