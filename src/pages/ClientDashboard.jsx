import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./ClientDashboard.css";
import ClientLayout from "../components/ClientLayout";


export default function ClientDashboard() {
  const navigate = useNavigate();

  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [profileError, setProfileError] = useState("");

  const [membershipStatus, setMembershipStatus] = useState(null);
  const [interestCount, setInterestCount] = useState(0);
  const [shortlistCount, setShortlistCount] = useState(0);

  const token = localStorage.getItem("access_token");

  const fetchMembershipStatus = useCallback(async () => {
    if (!token) return null;
    const response = await fetchWithTokenRefresh(`${API_URL}/memberships/status/`);
    if (!response.ok) return null;
    const data = await readApiResponse(response);
    return data && typeof data === "object" ? data : null;
  }, [token]);

  /* =========================================================
     LOAD PROFILE
  ========================================================= */

  useEffect(() => {
    if (!token) {
      navigate("/login");
      return;
    }

    fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/`, {
      method: "GET",
    })
      .then(async (response) => {
        if (!response.ok) {
          if (response.status === 401) {
            localStorage.removeItem("access_token");
            localStorage.removeItem("refresh_token");
            localStorage.removeItem("user");
            window.dispatchEvent(new Event("auth-change"));

            navigate("/login");
            return;
          }

          const data = await readApiResponse(response);
          throw new Error(data.detail || `Failed to load profile (HTTP ${response.status}).`);
        }

        const data = await readApiResponse(response);
        setProfile(data);
        if (data?.membership) {
          setMembershipStatus(data.membership);
        }
      })
      .catch((error) => {
        console.error("Profile error:", error.message);
        setProfileError(error.message || "Unable to load your profile.");
      })
      .finally(() => {
        setLoading(false);
      });
  }, [token, navigate]);

  useEffect(() => {
    let active = true;
    fetchMembershipStatus()
      .then((data) => {
        if (active && data) setMembershipStatus(data);
      })
      .catch(() => {});

    const handleMembershipChange = (event) => {
      if (event?.detail) {
        setMembershipStatus(event.detail);
      } else {
        fetchMembershipStatus()
          .then((data) => {
            if (active && data) setMembershipStatus(data);
          })
          .catch(() => {});
      }
    };
    window.addEventListener("membership-change", handleMembershipChange);
    return () => {
      active = false;
      window.removeEventListener("membership-change", handleMembershipChange);
    };
  }, [fetchMembershipStatus]);

  useEffect(() => {
    let active = true;
    if (!token) return undefined;
    Promise.all([
      fetchWithTokenRefresh(`${API_URL}/registrations/interests/received/`),
      fetchWithTokenRefresh(`${API_URL}/registrations/shortlist/`),
    ])
      .then(async ([interestResponse, shortlistResponse]) => {
        const [interestData, shortlistData] = await Promise.all([
          readApiResponse(interestResponse),
          readApiResponse(shortlistResponse),
        ]);
        if (!active) return;
        const getResultCount = (data) => (
          Array.isArray(data)
            ? data.length
            : Number(data?.count ?? data?.results?.length ?? 0)
        );
        setInterestCount(interestResponse.ok ? getResultCount(interestData) : 0);
        setShortlistCount(shortlistResponse.ok ? getResultCount(shortlistData) : 0);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token]);


  /* =========================================================
     STATUS MESSAGE
  ========================================================= */

  const getStatusMessage = () => {
    switch (dashboardStatus) {
      case "PUBLISHED":
        return "Your profile is visible to other members.";

      case "APPROVED":
        return "Your profile has been approved by our team.";

      case "CORRECTION_REQUIRED":
        return "Please make the required corrections.";

      case "UNDER_REVIEW":
        return "Your profile is currently under review.";

      case "REJECTED":
        return "Your profile has been rejected. Please contact us.";

      case "ON_HOLD":
        return "Your profile is on hold pending further review.";

      default:
        return "Your profile is waiting for admin verification.";
    }
  };

  /* =========================================================
     STATUS CLASS
  ========================================================= */

  const getStatusClass = () => {
    return (
      dashboardStatus?.toLowerCase() || "pending"
    );
  };

  /* =========================================================
     LOADING
  ========================================================= */

  if (loading) {
    return (
      <ClientLayout>
        <div className="dashboard-loading">
          <div className="loading-spinner"></div>
          <p>Loading your dashboard...</p>
        </div>
      </ClientLayout>
    );
  }
  /* =========================================================
     ERROR
  ========================================================= */

  if (!profile) {
    return (
      <ClientLayout>
        <div className="dashboard-error">
          <div className="error-box">
            <h2>Unable to load profile</h2>

            <p>{profileError || "We couldn't load your profile details."}</p>

            <button type="button" onClick={() => navigate("/profile/edit")}>Open Profile Details</button>
          </div>
        </div>
      </ClientLayout>
    );
  }

  const completion = profile.profile_completion;
  const membership = membershipStatus || profile.membership || null;
  const dashboardStatus = profile.profile_change_status === "PENDING_REVIEW"
    ? "UNDER_REVIEW"
    : profile.profile_change_status === "CORRECTION_REQUIRED"
      ? "CORRECTION_REQUIRED"
      : profile.profile_change_status === "REJECTED"
        ? "REJECTED"
        : profile.status || "PENDING";

  return (
    <ClientLayout>


          {/* =================================================
              WELCOME
          ================================================= */}

          <div className="welcome-section dashboard-profile-banner">

            <div>

              <h2>
                Welcome back,{" "}
                {profile.full_name?.split(" ")[0]}!
              </h2>

              <p>
                Here's what's happening with your profile.
              </p>

            </div>

            <span className="profile-id">
              ID: {profile.matrimony_id || "Pending"}
            </span>

          </div>

          {/* =================================================
              OVERVIEW
          ================================================= */}

          <section className="overview-section">

            <div className="section-title">

              <h3>
                Profile Overview
              </h3>

              <p>
                Your account at a glance
              </p>

            </div>

            <div className="overview-grid">

              {/* PROFILE STATUS */}


              {/* PROFILE COMPLETION */}

              <div className="overview-card">

                <div className="overview-card-top">

                  {/* <div className="overview-icon completion-icon">
                    %
                  </div> */}

                  <span className="card-label">
                    Completion
                  </span>

                </div>

                <h4>
                  Profile Completion
                </h4>

                <strong>
                  {completion}%
                </strong>

                <div className="progress-bar">

                  <div
                    className="progress-fill"
                    style={{
                      width: `${completion}%`,
                    }}
                  />

                </div>

                <p>
                  Complete your profile to get better matches.
                </p>

              </div>

              {/* INTERESTS */}

              <div className="overview-card">

                <div className="overview-card-top">

                  {/* <div className="overview-icon interest-icon">
                    ♡
                  </div> */}

                  <span className="card-label">
                    Activity
                  </span>

                </div>

                <h4>
                  Interests
                </h4>

                <strong>
                  {interestCount}
                </strong>

                <p>
                  Interests received from other members.
                </p>

                <button
                  className="card-link"
                  onClick={() =>
                    navigate("/interests")
                  }
                >
                  View Interests →
                </button>

              </div>

              {/* SHORTLIST */}

              <div className="overview-card">

                <div className="overview-card-top">

                  {/* <div className="overview-icon shortlist-icon">
                    ☆
                  </div> */}

                  <span className="card-label">
                    Saved
                  </span>

                </div>

                <h4>
                  Shortlisted
                </h4>

                <strong>
                  {shortlistCount}
                </strong>

                <p>
                  Profiles you have saved for later.
                </p>

                <button
                  className="card-link"
                  onClick={() =>
                    navigate("/shortlist")
                  }
                >
                  View Shortlist →
                </button>

              </div>
                                <div className="overview-card">

                <div className="overview-card-top">


                  <span
                    className={`small-status ${getStatusClass()}`}
                  >
                    {dashboardStatus}
                  </span>

                </div>

                <h4>
                  Profile Status
                </h4>

                <strong>
                  {dashboardStatus === "PUBLISHED"
                    ? "Published"
                    : dashboardStatus === "APPROVED"
                    ? "Approved"
                    : dashboardStatus === "UNDER_REVIEW"
                    ? "Under Review"
                    : dashboardStatus === "CORRECTION_REQUIRED"
                    ? "Correction"
                    : dashboardStatus === "REJECTED"
                    ? "Rejected"
                    : dashboardStatus === "ON_HOLD"
                    ? "On Hold"
                    : "Pending"}
                </strong>

                <p>
                  {getStatusMessage()}
                </p>

              </div>

            </div>

          </section>

          {/* =================================================
              MEMBERSHIP STATUS
          ================================================= */}

          <section className="dashboard-panel membership-status-panel" aria-label="Membership status">
            <div className="panel-header">
              <div>
                <h3>
                  Membership Status
                  {membership?.features?.premium_badge ? (
                    <span className="dashboard-premium-badge">★ Premium Member</span>
                  ) : null}
                </h3>
                <p>
                  {membership?.has_active_membership
                    ? `${membership.plan_name} · Active until ${formatMembershipDate(membership.expires_at)}`
                    : membership?.status === "EXPIRED"
                      ? `Your ${membership.plan_name} expired on ${formatMembershipDate(membership.expires_at)}.`
                      : "Free Plan · Upgrade to unlock contacts and horoscopes."}
                </p>
              </div>
              <button
                type="button"
                className="panel-action"
                onClick={() => navigate("/membership")}
              >
                {membership?.has_active_membership ? "View Membership" : "Upgrade Plan"}
              </button>
            </div>

            <div className="membership-summary-grid">
              <div className="membership-summary-item">
                <span>Current Plan</span>
                <strong>{membership?.plan_name || "Free Plan"}</strong>
              </div>
              <div className="membership-summary-item">
                <span>Status</span>
                <strong className={`membership-state-${(membership?.status || "FREE").toLowerCase()}`}>
                  {membership?.status || "FREE"}
                </strong>
              </div>
              <div className="membership-summary-item">
                <span>Remaining Contact Views</span>
                <strong>
                  {membership?.has_active_membership
                    ? `${membership.contacts_remaining} / ${membership.contact_limit}`
                    : membership?.contacts_remaining ?? profile.contacts_remaining ?? 0}
                </strong>
              </div>
              <div className="membership-summary-item">
                <span>Horoscope Viewing</span>
                <strong>{membership?.horoscope_access ? "Available" : "Upgrade Required"}</strong>
              </div>
              {membership?.expires_at ? (
                <div className="membership-summary-item">
                  <span>{membership?.has_active_membership ? "Valid Until" : "Expired On"}</span>
                  <strong>{formatMembershipDate(membership.expires_at)}</strong>
                </div>
              ) : null}
            </div>

            {Array.isArray(membership?.benefits) && membership.benefits.length > 0 ? (
              <div className="membership-benefits-tags">
                {membership.benefits.map((benefit) => (
                  <span key={benefit} className="membership-benefit-chip">✓ {benefit}</span>
                ))}
              </div>
            ) : null}
          </section>

          {/* =================================================
              ABOUT
          ================================================= */}

          {profile.about && (

            <section className="dashboard-panel about-panel">

              <div className="panel-header">

                <div>

                  <h3>
                    About Me
                  </h3>

                  <p>
                    About your profile
                  </p>

                </div>

              </div>

              <p className="about-text">
                {profile.about}
              </p>

            </section>

          )}

          {/* =================================================
              CORRECTION
          ================================================= */}

          {profile.status === "CORRECTION_REQUIRED" &&
            profile.correction_reason && (

              <section className="correction-panel">

                <div className="correction-icon">
                  !
                </div>

                <div className="correction-content">

                  <h3>
                    Correction Required
                  </h3>

                  <p>
                    {profile.correction_reason}
                  </p>

                </div>

                <button
                  type="button"
                  onClick={() =>
                    navigate("/dashboard/edit")
                  }
                >
                  Make Corrections
                </button>

              </section>

            )}

    </ClientLayout>
  );
}


/* =========================================================
   PHOTO BOX
========================================================= */

function formatMembershipDate(isoString) {
  if (!isoString) return "";
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return "";
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

