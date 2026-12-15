import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./ClientDashboard.css";
import ClientLayout from "../components/ClientLayout";
import DefaultAvatar from "../components/DefaultAvatar";
import ProtectedImage from "../components/ProtectedImage";
import WatermarkedProfilePhoto from "../components/WatermarkedProfilePhoto";


export default function ClientDashboard() {
  const navigate = useNavigate();

  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [profileError, setProfileError] = useState("");

  const [photos, setPhotos] = useState(() => Array.from(
    { length: 4 },
    (_, index) => ({
      slot_index: index + 1,
      is_main: index === 0,
      status: "EMPTY",
      pending_delete: false,
      photo_url: null,
      pending_photo_url: null,
    }),
  ));
  const [photosLoading, setPhotosLoading] = useState(true);

  const [selectedPhoto, setSelectedPhoto] = useState(null);
  const [horoscopeBusy, setHoroscopeBusy] = useState(false);
  const [horoscopeMessage, setHoroscopeMessage] = useState("");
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

  const fetchPhotoSlots = useCallback(async () => {
    const response = await fetchWithTokenRefresh(`${API_URL}/registrations/photos/`);
    const data = await readApiResponse(response);
    if (!response.ok) {
      if (response.status === 401) {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        localStorage.removeItem("user");
        window.dispatchEvent(new Event("auth-change"));
        navigate("/login");
        return null;
      }
      throw new Error(data.detail || `Failed to load photos (HTTP ${response.status}).`);
    }
    if (!Array.isArray(data) || data.length !== 4) {
      throw new Error("The photo gallery response was invalid.");
    }
    return data;
  }, [navigate]);

  useEffect(() => {
    if (!token) {
      navigate("/login");
      return;
    }
    fetchPhotoSlots()
      .then((data) => {
        if (data) setPhotos(data);
      })
      .catch((error) => console.error("Photo gallery error:", error.message))
      .finally(() => setPhotosLoading(false));
  }, [token, navigate, fetchPhotoSlots]);

  /* =========================================================
     OPEN PHOTO
  ========================================================= */

  const handleOpenPhoto = (photo) => {
    if (!photo) return;

    setSelectedPhoto(photo);
  };

  /* =========================================================
     CLOSE PHOTO
  ========================================================= */

  const handleClosePhoto = () => {
    setSelectedPhoto(null);
  };

  const handleHoroscopeUpload = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    if (!/\.jpe?g$/i.test(file.name)) {
      setHoroscopeMessage("Choose a JPG or JPEG file.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setHoroscopeMessage("The JPG horoscope file must be smaller than 5 MB.");
      return;
    }

    const formData = new FormData();
    formData.append("horoscope_file", file);
    setHoroscopeBusy(true);
    setHoroscopeMessage("");
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/my-profile/horoscope/`,
        { method: "POST", body: formData },
      );
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(data.detail || "Unable to upload the horoscope file.");
      setProfile((currentProfile) => ({
        ...currentProfile,
        horoscope_file_url: `${data.horoscope_file_url}?updated=${Date.now()}`,
      }));
      setHoroscopeMessage("Horoscope file uploaded successfully.");
    } catch (error) {
      setHoroscopeMessage(error.message || "Unable to upload the horoscope file.");
    } finally {
      setHoroscopeBusy(false);
    }
  };

  const handleHoroscopeRemove = async () => {
    setHoroscopeBusy(true);
    setHoroscopeMessage("");
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/my-profile/horoscope/`,
        { method: "DELETE" },
      );
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(data.detail || "Unable to remove the horoscope file.");
      setProfile((currentProfile) => ({
        ...currentProfile,
        horoscope_file_url: null,
      }));
      setHoroscopeMessage("Horoscope file removed.");
    } catch (error) {
      setHoroscopeMessage(error.message || "Unable to remove the horoscope file.");
    } finally {
      setHoroscopeBusy(false);
    }
  };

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
     PROFILE COMPLETION
  ========================================================= */

  const calculateProfileCompletion = () => {
    if (!profile) return 0;

    const fields = [
      profile.full_name,
      profile.gender,
      profile.date_of_birth,
      profile.religion,
      profile.caste,
      profile.height,
      profile.education,
      profile.occupation,
      profile.city,
      profile.district,
      profile.about,
      profile.profile_photo_url,
    ];

    const completed = fields.filter(
      (field) => field
    ).length;

    return Math.round(
      (completed / fields.length) * 100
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

  const completion = calculateProfileCompletion();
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
              PHOTOS + HOROSCOPE
          ================================================= */}

          <div className="dashboard-two-column">

            {/* PHOTO PANEL */}

            <section className="dashboard-panel photo-panel">

              <div className="panel-header">

                <div>

                  <h3>
                    Profile Photos
                  </h3>

                  <p>
                    Manage your profile photos
                  </p>

                </div>

                <button
                  type="button"
                  className="panel-action"
                  onClick={() => navigate("/profile/edit#photos")}
                >
                  Manage Photos
                </button>

              </div>

              <div className="mini-photo-grid" aria-busy={photosLoading}>

                {photos.map((slot) => (

                  <PhotoBox
                    key={slot.slot_index}
                    slot={slot}
                    gender={profile?.gender}
                    onImageClick={handleOpenPhoto}
                  />

                ))}

              </div>

              <p className="photo-note">
                View all verification statuses and manage your four photos in Edit Profile.
              </p>

            </section>

            <section className="dashboard-panel horoscope-panel">

              <div className="panel-header">

                <div>

                  <h3>
                    Horoscope
                  </h3>

                  <p>
                    Your horoscope information
                  </p>

                </div>

              </div>

              <div className="horoscope-content">
                {profile.horoscope_file_url ? (
                  <ProtectedImage
                    src={profile.horoscope_file_url}
                    alt="Your horoscope"
                    className="horoscope-image"
                  />
                ) : (
                  <p className="horoscope-empty-message">
                    Upload your horoscope as a JPG or JPEG file.
                  </p>
                )}

                <div className="horoscope-actions">
                  <label className={`panel-action horoscope-upload-button ${horoscopeBusy ? "disabled" : ""}`}>
                    {profile.horoscope_file_url ? "Replace JPG" : "Upload JPG"}
                    <input
                      type="file"
                      accept=".jpg,.jpeg,image/jpeg"
                      hidden
                      onChange={handleHoroscopeUpload}
                      disabled={horoscopeBusy}
                    />
                  </label>
                  {profile.horoscope_file_url && (
                    <button
                      type="button"
                      className="panel-action horoscope-remove-button"
                      onClick={handleHoroscopeRemove}
                      disabled={horoscopeBusy}
                    >
                      Remove
                    </button>
                  )}
                  {horoscopeBusy && <span role="status">Saving...</span>}
                </div>
                {horoscopeMessage && (
                  <p className="horoscope-message" role="status">
                    {horoscopeMessage}
                  </p>
                )}
              </div>

            </section>

          </div>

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

      {/* =====================================================
          LARGE PHOTO MODAL
      ===================================================== */}

      {selectedPhoto && (

        <div
          className="photo-modal"
          onClick={handleClosePhoto}
        >

          <button
            type="button"
            className="photo-modal-close"
            onClick={handleClosePhoto}
          >
            ×
          </button>

          <WatermarkedProfilePhoto className="watermarked-profile-photo--modal">
            <img
              src={selectedPhoto}
              alt="Profile preview"
              className="photo-modal-image"
              onClick={(event) =>
                event.stopPropagation()
              }
            />
          </WatermarkedProfilePhoto>

        </div>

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

function PhotoBox({ slot, gender, onImageClick }) {
  const [failedPhotoUrl, setFailedPhotoUrl] = useState("");
  const isMain = slot.is_main;
  const photo = slot.pending_delete
    ? null
    : slot.pending_photo_url || slot.photo_url;
  const photoFailed = photo && failedPhotoUrl === photo;

  return (
    <div className={`photo-box ${isMain ? "main-photo" : ""}`}>
      {photo ? (
        <>
          {photoFailed ? (
            <div className="photo-box-fallback"><DefaultAvatar size={56} gender={gender} /></div>
          ) : slot.pending_photo_url ? (
            <ProtectedImage
              src={photo}
              alt={isMain ? "Main profile" : `Profile ${slot.slot_index}`}
              className="photo-box-image"
              fallback={<DefaultAvatar size={56} gender={gender} />}
              watermark
            />
          ) : (
            <WatermarkedProfilePhoto>
              <img
                src={photo}
                alt={isMain ? "Main profile" : `Profile ${slot.slot_index}`}
                onError={() => setFailedPhotoUrl(photo)}
                onClick={() => onImageClick(photo)}
                className="photo-box-image"
              />
            </WatermarkedProfilePhoto>
          )}
          {isMain && <span className="main-photo-label">Main</span>}
        </>
      ) : (
        <div className="photo-placeholder">
          <DefaultAvatar size={48} gender={gender} />
          <p>{isMain ? "Main Photo" : `Photo ${slot.slot_index}`}</p>
          <small>Manage in Edit Profile</small>
        </div>
      )}
    </div>
  );
}
