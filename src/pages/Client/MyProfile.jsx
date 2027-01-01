import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../../api.js";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import ClientLayout from "../../components/ClientLayout";
import DefaultAvatar from "../../components/DefaultAvatar";
import ProtectedImage from "../../components/ProtectedImage";
import ProtectedFileLink from "../../components/ProtectedFileLink";
import "./MyProfile.css";


export default function MyProfile() {
  const navigate = useNavigate();
  const location = useLocation();
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [cancelPendingBusy, setCancelPendingBusy] = useState(false);

  const token = localStorage.getItem("access_token");

  useEffect(() => {
    if (!token) {
      navigate("/login");
      return;
    }

    fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/`, {
      method: "GET",
    })
      .then(async (res) => {
        if (!res.ok) {
          if (res.status === 401) {
            localStorage.clear();
            window.dispatchEvent(new Event("auth-change"));
            navigate("/login");
            return;
          }
          const errData = await readApiResponse(res);
          throw new Error(errData.detail || `Unable to load profile information (HTTP ${res.status}).`);
        }
        return readApiResponse(res);
      })
      .then((data) => {
        setProfile(data);
      })
      .catch((err) => {
        setError(err.message || "Failed to load profile.");
      })
      .finally(() => {
        setLoading(false);
      });
  }, [token, navigate]);

  if (loading) {
    return (
      <ClientLayout>
        <div className="dashboard-loading">
          <div className="loading-spinner"></div>
          <p>Loading your profile details...</p>
        </div>
      </ClientLayout>
    );
  }

  if (error || !profile) {
    return (
      <ClientLayout>
        <div className="dashboard-error">
          <div className="error-box">
            <h2>Unable to Load Profile</h2>
            <p>{error || "Profile information is currently unavailable."}</p>
            <button onClick={() => window.location.reload()}>Retry</button>
          </div>
        </div>
      </ClientLayout>
    );
  }

  const getStatusClass = (status) => {
    return (status || "pending").toLowerCase();
  };

  const formatStatus = (status) => {
    switch (status) {
      case "PUBLISHED": return "Published";
      case "APPROVED": return "Approved";
      case "UNDER_REVIEW": return "Under Review";
      case "CORRECTION_REQUIRED": return "Correction Required";
      case "REJECTED": return "Rejected";
      default: return "Pending Verification";
    }
  };

  const formatProfileChangeStatus = (status) => {
    switch (status) {
      case "PENDING_REVIEW": return "Pending Verification";
      case "APPROVED": return "Verified";
      case "CORRECTION_REQUIRED": return "Correction Required";
      case "REJECTED": return "Rejected";
      default: return "";
    }
  };

  const getProfileChangeStatusClass = (status) => (
    status === "PENDING_REVIEW" ? "under_review" : status?.toLowerCase()
  );

  const cancelPendingChanges = async () => {
    if (!window.confirm("Cancel your pending profile changes? Your approved profile will remain unchanged.")) return;
    setCancelPendingBusy(true);
    try {
      const response = await fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/cancel-pending-changes/`, { method: "POST" });
      const result = await readApiResponse(response);
      if (!response.ok) throw new Error(result.detail || "Unable to cancel pending changes.");
      window.location.reload();
    } catch (err) {
      setError(err.message || "Unable to cancel pending changes.");
      setCancelPendingBusy(false);
    }
  };

  const fieldLabels = {
    full_name: "Full Name",
    gender: "Gender",
    date_of_birth: "Date of Birth",
    caste: "Caste",
    birth_star: "Birth Star",
    marital_status: "Marital Status",
    height: "Height",
    disability: "Disability",
    address: "Address",
    city: "City",
    district: "District",
    state: "State",
    education_level: "Education Level",
    education: "Education",
    highest_education: "Highest Education",
    occupation_level: "Occupation Level",
    occupation: "Occupation",
    company: "Company",
    income: "Annual Income",
    work_location: "Work Location",
    working_place: "Working Place",
    phone: "Phone Number",
    alternate_phone: "Alternate Phone",
    email: "Email Address",
    about: "About",
    father_name: "Father's Name",
    father_occupation: "Father's Occupation",
    mother_name: "Mother's Name",
    mother_occupation: "Mother's Occupation",
    brothers: "Brothers",
    married_brothers: "Married Brothers",
    sisters: "Sisters",
    married_sisters: "Married Sisters",
    financial_level: "Financial Level",
    about_family: "About Family",
    place: "Native Place",
    house_name: "House Name",
    bus_stop: "Bus Stop",
    post_office: "Post Office",
    taluk: "Taluk",
    village: "Village",
    contact_name: "Contact Person",
    relationship: "Relationship",
    country_code: "Country Code",
    contact_phone: "Contact Phone",
    extra_phone: "Additional Phone",
    profile_photo: "Profile Photo",
    identity_document: "Identity Document",
    additional_document: "Additional Document",
    horoscope_file: "Horoscope",
    gallery_photo: "Gallery Photo",
  };
  const changedFields = profile.changed_fields || [];
  const profileChangeStatus = profile.profile_change_status;
  const isChangePending = profileChangeStatus === "PENDING_REVIEW";
  const isChangeCorrectionRequired = profileChangeStatus === "CORRECTION_REQUIRED";
  const isChangeRejected = profileChangeStatus === "REJECTED";

  return (
    <ClientLayout>
      <div className="my-profile-container">
        {location.state?.success && (
          <div className="alert-message success" role="status">{location.state.success}</div>
        )}
        {/* HEADER CARD */}
        <div className="profile-header-card">
          <div className="profile-header-left">
            <div className="profile-header-avatar">
              {profile.profile_photo_url ? (
                <ProtectedImage
                  src={profile.profile_photo_url}
                  alt={profile.full_name}
                  fallback={<DefaultAvatar size={64} gender={profile.gender} />}
                  watermark
                />
              ) : (
                <DefaultAvatar size={64} gender={profile.gender} />
              )}
            </div>
            <div className="profile-header-info">
              <h1>{profile.full_name}</h1>
              <div className="profile-matrimony-id">
                Matrimony ID: <strong>{profile.matrimony_id || "Pending Assignment"}</strong>
              </div>
              <div className="profile-badges">
                <span className={`badge-status ${getStatusClass(profile.status)}`}>
                  {formatStatus(profile.status)}
                </span>
                {profileChangeStatus && (
                  <span
                    className={`badge-status ${getProfileChangeStatusClass(profileChangeStatus)}`}
                    title="Status of your most recent profile changes"
                  >
                    Profile edits: {formatProfileChangeStatus(profileChangeStatus)}
                  </span>
                )}
                <span className="contact-credit-balance" role="status">
                  <strong>{profile.contacts_remaining ?? 0}</strong> Contacts Remaining
                </span>
              </div>
            </div>
          </div>
          <button
            className="edit-profile-btn"
            onClick={() => navigate("/profile/edit")}
          >
            <span>✎</span> Edit Profile
          </button>
        </div>

        {isChangePending && (
          <button className="edit-profile-btn" type="button" disabled={cancelPendingBusy} onClick={cancelPendingChanges}>
            {cancelPendingBusy ? "Cancelling…" : "Cancel Pending Changes"}
          </button>
        )}

        {/* CORRECTION REQUIRED ALERT BOX */}
        {isChangeCorrectionRequired && (
          <div className="correction-alert-box">
            <div className="correction-alert-title">
              <span>⚠️</span> Action Required: Admin Correction Message
            </div>
            <div className="correction-alert-message">
              {profile.profile_change_correction_message || "The admin team requested corrections to your profile information before approval."}
            </div>
          </div>
        )}

        {changedFields.length > 0 && (
          <section className={`profile-change-summary ${isChangeRejected ? "rejected" : ""}`}>
            <h2>
              {isChangeRejected
                ? "Last profile changes were rejected"
                : isChangeCorrectionRequired
                  ? "Changes requiring correction"
                  : "Profile changes awaiting admin approval"}
            </h2>
            <p>
              {isChangePending
                ? "Your approved profile remains unchanged until the admin approves these updates."
                : isChangeRejected
                  ? `The previous approved information is still active. ${profile.profile_change_rejection_reason || ""}`
                  : "Review the previous and proposed values below."}
            </p>
            <div className="profile-change-list">
              {changedFields.some(c => c.field_name === "gallery_photo") && (
                <div className="pc-gallery-change-grid">
                  {changedFields.filter(c => c.field_name === "gallery_photo").map((change, index) => (
                    <GalleryPhotoChangeCard key={`gallery_photo-${change.slot_index ?? index}`} change={change} />
                  ))}
                </div>
              )}
              {changedFields.map((change, index) => {
                if (change.field_name === "gallery_photo") return null;
                return (
                  <div
                    className="profile-change-item"
                    key={`${change.field_name}-${change.slot_index ?? index}`}
                  >
                    <strong className="profile-change-label">
                      {fieldLabels[change.field_name] || change.field_name}
                    </strong>
                    <div className="profile-change-values">
                      <ChangeValue change={change} side="old" />
                      <span className="profile-change-arrow" aria-hidden="true">→</span>
                      <ChangeValue change={change} side="new" />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* PERSONAL DETAILS */}
        <div className="profile-section-card">
          <h3 className="section-card-title">👤 Personal Details</h3>
          <div className="details-grid">
            <DetailItem label="Full Name" value={profile.full_name} />
            <DetailItem label="Matrimony ID" value={profile.matrimony_id} />
            <DetailItem label="Age" value={profile.age ? `${profile.age} Years` : null} />
            <DetailItem label="Gender" value={profile.gender} />
            <DetailItem label="Date of Birth" value={profile.date_of_birth} />
            <DetailItem label="Caste" value={profile.caste} />
            <DetailItem label="Birth Star" value={profile.birth_star} />
            <DetailItem label="Marital Status" value={profile.marital_status} />
            <DetailItem label="Height" value={profile.height} />
            <DetailItem label="Disability" value={profile.disability} />
          </div>
        </div>

        {/* ABOUT ME */}
        {profile.about && (
          <div className="profile-section-card">
            <h3 className="section-card-title">✍️ About Profile</h3>
            <div className="about-text">{profile.about}</div>
          </div>
        )}

        {/* LOCATION & ADDRESS */}
        <div className="profile-section-card">
          <h3 className="section-card-title">📍 Location Details</h3>
          <div className="details-grid">
            <DetailItem label="City" value={profile.city} />
            <DetailItem label="District" value={profile.district} />
            <DetailItem label="State" value={profile.state} />
            <DetailItem
              label="Address"
              value={profile.address || [profile.house_name, profile.bus_stop, profile.post_office].filter(Boolean).join(", ")}
            />
            <DetailItem label="Native Place" value={profile.place} />
            <DetailItem label="House Name" value={profile.house_name} />
          </div>
        </div>

        {/* EDUCATION & CAREER */}
        <div className="profile-section-card">
          <h3 className="section-card-title">🎓 Education & Occupation</h3>
          <div className="details-grid">
            <DetailItem label="Education Level" value={profile.education_level} />
            <DetailItem label="Education" value={profile.education} />
            <DetailItem label="Highest Education" value={profile.highest_education} />
            <DetailItem label="Occupation Level" value={profile.occupation_level} />
            <DetailItem label="Occupation" value={profile.occupation} />
            <DetailItem label="Annual Income" value={profile.income} />
            <DetailItem label="Work Location" value={profile.work_location || profile.working_place} />
          </div>
        </div>

        {/* FAMILY DETAILS */}
        <div className="profile-section-card">
          <h3 className="section-card-title">👨‍👩‍👧‍👦 Family Details</h3>
          <div className="details-grid">
            <DetailItem label="Father's Name" value={profile.father_name} />
            <DetailItem label="Father's Occupation" value={profile.father_occupation} />
            <DetailItem label="Mother's Name" value={profile.mother_name} />
            <DetailItem label="Mother's Occupation" value={profile.mother_occupation} />
            <DetailItem label="Brothers" value={profile.brothers !== undefined ? `${profile.brothers} (Married: ${profile.married_brothers || 0})` : null} />
            <DetailItem label="Sisters" value={profile.sisters !== undefined ? `${profile.sisters} (Married: ${profile.married_sisters || 0})` : null} />
            <DetailItem label="Financial Level" value={profile.financial_level} />
          </div>
          {profile.about_family && (
            <div style={{ marginTop: "16px" }}>
              <DetailItem label="About Family" value={profile.about_family} />
            </div>
          )}
        </div>

        {/* CONTACT INFORMATION */}
        <div className="profile-section-card">
          <h3 className="section-card-title">📞 Contact Details</h3>
          <div className="details-grid">
            <VerifiedDetailItem
              label="Phone Number"
              value={profile.phone}
              verified={Boolean(profile.phone_verified)}
            />
            <DetailItem label="Contact Person Name" value={profile.contact_name} />
            <DetailItem label="Relationship" value={profile.relationship} />
            <DetailItem label="Contact Person Phone" value={profile.contact_phone ? `${profile.country_code || '+91'} ${profile.contact_phone}` : null} />
            <VerifiedDetailItem
              label="Email Address"
              value={profile.email}
              verified={Boolean(profile.email_verified)}
            />
          </div>
        </div>
      </div>
    </ClientLayout>
  );
}

function GalleryPhotoChangeCard({ change }) {
  const slotIndex = change.slot_index;
  const photoUrl = change.new_value_url;
  return (
    <div className="pc-photo-slot-card">
      <div className="pc-photo-slot-header">
        <span className="pc-slot-title">Photo {slotIndex}</span>
      </div>
      <div className="pc-photo-display-area">
        {photoUrl ? (
          <ProtectedImage
            src={photoUrl}
            alt={`Proposed photo for slot ${slotIndex}`}
            watermark
          />
        ) : (
          <div className="pc-empty-slot-placeholder">
            <div className="pc-empty-slot-icon">📷</div>
            <span>No preview available</span>
          </div>
        )}
        <div className="pc-pending-photo-overlay">Proposed photo pending admin review</div>
      </div>
      <div className="pc-photo-verification-status">
        <span className="pc-photo-status-badge pending">⏳ Pending Verification</span>
        <p className="pc-photo-verification-message">
          Your photo has been uploaded successfully and is waiting for admin verification.
        </p>
      </div>
    </div>
  );
}

function ChangeValue({ change, side }) {
  const value = change[`${side}_value`];
  const url = change[`${side}_value_url`];
  const fieldName = change.field_name;
  const isImage = fieldName === "profile_photo" || fieldName === "gallery_photo";
  const isDocument = [
    "identity_document",
    "additional_document",
    "horoscope_file",
  ].includes(fieldName);

  return (
    <div className={`profile-change-value ${side}`}>
      <span>{side === "old" ? "Previous" : "Proposed"}</span>
      {url && isImage ? (
        <ProtectedImage
          src={url}
          alt={`${side} ${fieldName.replaceAll("_", " ")}`}
          watermark
          watermarkClassName="watermarked-profile-photo--change-value"
        />
      ) : url && isDocument ? (
        <ProtectedFileLink href={url}>{value || "View file"}</ProtectedFileLink>
      ) : side === "old" ? (
        <del>{value === null || value === "" ? "Not provided" : String(value)}</del>
      ) : (
        <strong>{value === null || value === "" ? "Removed" : String(value)}</strong>
      )}
    </div>
  );
}

function DetailItem({ label, value }) {
  return (
    <div className="detail-item">
      <span>{label}</span>
      <strong>{value || "Not Specified"}</strong>
    </div>
  );
}

function VerifiedDetailItem({ label, value, verified }) {
  return (
    <div className="detail-item verified-detail-item">
      <span className="verified-detail-label">
        {label}
        {verified && (
          <span className="verified-detail-badge" title={`Verified ${label.toLowerCase()}`}>
            <span aria-hidden="true">✓</span> Verified
          </span>
        )}
      </span>
      <strong className="verified-detail-value">{value || "Not Specified"}</strong>
    </div>
  );
}
