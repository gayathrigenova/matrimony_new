import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../../api.js";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import ProtectedImage from "../../components/ProtectedImage";
import ProtectedFileLink from "../../components/ProtectedFileLink";

const CHANGE_FIELD_LABELS = {
  full_name: "Full Name",
  gender: "Gender",
  date_of_birth: "Date of Birth",
  religion: "Religion",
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
  income: "Income",
  work_location: "Work Location",
  working_place: "Working Place",
  phone: "Phone",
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

export default function RegistrationReview() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [registration, setRegistration] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);

  const [reason, setReason] = useState("");
  const [holdReason, setHoldReason] = useState("");
  const [holdModalOpen, setHoldModalOpen] = useState(false);

  const token = localStorage.getItem("access_token");

  // ==========================================
  // FETCH REGISTRATION DETAILS
  // ==========================================
  const fetchRegistration = useCallback(async () => {
    try {
      setLoading(true);

      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${id}/`,
        {
          method: "GET",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          authRedirect: "/admin0005/login",
        }
      );

      if (response.status === 401) {
        // The shared refresh handler owns invalid-session cleanup.
        return;
      }

      const data = await readApiResponse(response);

      if (!response.ok) {
        console.error("Fetch Error:", data);
        alert(data.detail || "Unable to load registration details.");
        return;
      }

      setRegistration(data);
    } catch (error) {
      console.error("Connection Error:", error);
      alert("Unable to connect to backend server.");
    } finally {
      setLoading(false);
    }
  }, [id, token]);

  useEffect(() => {
    const timer = setTimeout(fetchRegistration, 0);
    return () => clearTimeout(timer);
  }, [fetchRegistration]);

  // ==========================================
  // ADMIN ACTION
  // ==========================================
  const handleAction = async (action) => {
    let message = "";

    if (action === "correction") {
      if (!reason.trim()) {
        alert("Please enter the correction reason.");
        return;
      }

      message = "Are you sure you want to request correction?";
    }

    if (action === "reject") {
      if (!reason.trim()) {
        alert("Please enter the rejection reason.");
        return;
      }

      message = "Are you sure you want to reject this registration?";
    }

    if (action === "approve") {  
      message = "Are you sure you want to approve this registration?";
    }

    if (action === "publish") {
      message = "Are you sure you want to publish this profile?";
    }

    const confirmed = window.confirm(message);

    if (!confirmed) {
      return;
    }

    try {
      setActionLoading(true);

      const url = `${API_URL}/adminpanel/registrations/${id}/${action}/`;

      const body =
        action === "correction"
          ? JSON.stringify({ correction_message: reason.trim() })
          : action === "reject"
          ? JSON.stringify({ rejection_reason: reason.trim() })
          : null;

      const response = await fetchWithTokenRefresh(url, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body,
        authRedirect: "/admin0005/login",
      });

      if (response.status === 401) {
        // The shared refresh handler owns invalid-session cleanup.
        return;
      }

      const data = await readApiResponse(response);

      if (!response.ok) {
        console.error("Action Error:", data);

        alert(
          data.detail ||
            data.message ||
            "Unable to complete this action."
        );

        return;
      }

      alert(
        data.message ||
          `Registration ${action} action completed successfully.`
      );

      setReason("");

      if (action === "approve") {
        const publishResponse = await fetchWithTokenRefresh(
          `${API_URL}/adminpanel/registrations/${id}/publish/`,
          {
            method: "POST",
            headers: {
              Authorization: `Bearer ${token}`,
              "Content-Type": "application/json",
            },
            authRedirect: "/admin0005/login",
          },
        );
        const publishData = await readApiResponse(publishResponse);
        if (!publishResponse.ok) {
          alert(publishData.detail || "Profile approved but publishing failed.");
        } else {
          alert(publishData.message || "Registration approved and published successfully.");
        }
      }

      await fetchRegistration();

    } catch (error) {
      console.error("Action Connection Error:", error);

      alert("Unable to connect to backend server.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleFieldReview = async (change, action) => {
    try {
      setActionLoading(true);
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${id}/review-field/`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            field_name: change.field_name,
            slot_index: change.slot_index ?? null,
            action,
          }),
          authRedirect: "/admin0005/login",
        }
      );
      const data = await readApiResponse(response);
      if (!response.ok) {
        alert(data.detail || "Unable to save the field decision.");
        return;
      }
      await fetchRegistration();
    } catch (error) {
      console.error("Field review failed:", error);
      alert("Unable to connect to the server.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleHold = async () => {
    if (!holdReason.trim()) {
      alert("Please enter the hold reason.");
      return;
    }
    try {
      setActionLoading(true);
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/${id}/hold/`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ hold_reason: holdReason.trim() }),
          authRedirect: "/admin0005/login",
        }
      );
      if (response.status === 401) return;
      const data = await readApiResponse(response);
      if (!response.ok) {
        alert(data.detail || "Unable to hold profile.");
        return;
      }
      setHoldModalOpen(false);
      setHoldReason("");
      await fetchRegistration();
      await fetchRegistration();
    } catch {
      alert("Unable to connect.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleReleaseHold = async () => {
    if (!window.confirm("Release hold?")) return;
    try {
      setActionLoading(true);
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/${id}/release-hold/`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          authRedirect: "/admin0005/login",
        }
      );
      const data = await readApiResponse(response);
      if (!response.ok) {
        alert(data.detail || "Unable to release hold.");
        return;
      }
      await fetchRegistration();
    } catch {
      alert("Unable to connect.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleRegenerateCredentials = async () => {
    if (!window.confirm(
      "Generate a new temporary password and email it to the registered address? The current password will stop working."
    )) return;
    try {
      setActionLoading(true);
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${id}/credentials/`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          authRedirect: "/admin0005/login",
        }
      );
      const data = await readApiResponse(response);
      if (!response.ok) {
        alert(data.detail || "Unable to email new login credentials.");
        return;
      }
      alert(data.message || "New login credentials were emailed.");
    } catch (error) {
      console.error("Credential regeneration failed:", error);
      alert("Unable to connect to backend server.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleRecover = async () => {
    if (!window.confirm(
      "Recover this profile for administrator review? It will not be published automatically."
    )) return;
    try {
      setActionLoading(true);
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${id}/recover/`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          authRedirect: "/admin0005/login",
        }
      );
      if (response.status === 401) return;
      const data = await readApiResponse(response);
      if (!response.ok) {
        alert(data.detail || "Unable to recover this profile.");
        return;
      }
      alert(data.message || "Profile recovered for administrator review.");
      await fetchRegistration();
    } catch (error) {
      console.error("Profile recovery failed:", error);
      alert("Unable to connect to backend server.");
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <div style={styles.center}>
        <h3>Loading registration details...</h3>
      </div>
    );
  }

  // ==========================================
  // ERROR
  // ==========================================
  if (!registration) {
    return (
      <div style={styles.center}>
        <h3>Registration not found.</h3>

        <button
          style={styles.backButton}
          onClick={() => navigate("/admin0005/dashboard")}
        >
          Back to Dashboard
        </button>
      </div>
    );
  }

  // ==========================================
  // SUPPORT BOTH RESPONSE FORMATS
  // ==========================================
  const data = registration.registration || registration;

  const verification =
    registration.verification || {};

  // ==========================================
  // STATUS
  // ==========================================
  const status = data.status === "ARCHIVED"
    ? "ARCHIVED"
    : !data.account_active
      ? "INACTIVE"
      : data.status === "PUBLISHED"
        ? "PUBLISHED"
        : data.status === "REJECTED"
          ? "REJECTED"
          : verification.status || data.status || "PENDING";
  const requiresRecovery = data.status === "ARCHIVED"
    || !data.account_active
    || data.status === "REJECTED";
  const canApproveProfile = !requiresRecovery
    && ["PENDING", "UNDER_REVIEW", "CORRECTION_REQUIRED"].includes(data.status);
  const changedFields = registration.pending_change?.changed_fields || [];
  const canReviewProfileChanges = !requiresRecovery
    && Boolean(registration.pending_change)
    && status !== "ON_HOLD";
  const profileChangeHistory = registration.profile_change_history || [];
  const hasProfileChangeAudit = profileChangeHistory.some((change) => (
    (change.submission_history || []).length > 1
    || (change.review_history || []).length > 0
    || change.status !== "PENDING_REVIEW"
  ));

  return (
    <div style={styles.page}>

      {/* ======================================
          HEADER
      ======================================= */}
      <div style={styles.header}>

        <div>
          <h1 style={styles.title}>
            Registration Review
          </h1>

          <p style={styles.subtitle}>
            Review client details before approval.
          </p>
        </div>

        <button
          style={styles.backButton}
          onClick={() => {
            if (window.history.state?.idx > 0) {
              navigate(-1);
              return;
            }
            navigate("/admin0005/dashboard");
          }}
        >
          ← Back
        </button>

      </div>

      {/* ======================================
          STATUS CARD
      ======================================= */}
      <div style={styles.statusCard}>

        <div>
          <span style={styles.statusLabel}>
            Matrimony ID
          </span>

          <strong style={styles.matrimonyId}>
            {data.matrimony_id || "N/A"}
          </strong>
        </div>

        <div>
          <span style={styles.statusLabel}>
            Current Status
          </span>

          <span
            style={{
              ...styles.status,
              ...getStatusStyle(status),
            }}
          >
            {formatStatus(status)}
          </span>
        </div>

        {status === "ON_HOLD" && data.hold_reason ? (
          <div>
            <span style={styles.statusLabel}>Hold Reason</span>
            <p style={{ margin: "6px 0 0", whiteSpace: "pre-wrap" }}>{data.hold_reason}</p>
          </div>
        ) : null}

      </div>

      {registration.lifecycle_events?.length > 0 && (
        <Section title="Profile Lifecycle History">
          <div style={styles.lifecycleHistory}>
            {registration.lifecycle_events.map((event, index) => (
              <div
                key={`${event.action}-${event.performed_at}-${index}`}
                style={styles.lifecycleEvent}
              >
                <strong>{formatStatus(event.action)}</strong>
                <span>
                  {event.performed_by} · {new Date(event.performed_at).toLocaleString()}
                </span>
                {event.reason && <p>{event.reason}</p>}
              </div>
            ))}
          </div>
        </Section>
      )}

      {changedFields.length > 0 && (
        <div style={styles.section}>
          <div style={styles.changeSectionHeader}>
            <div>
              <h2 style={styles.changeSectionTitle}>Profile Update Review</h2>
              <p style={styles.changeSubmissionTime}>
                Submitted: {new Date(
                  registration.pending_change.updated_at
                    || registration.pending_change.created_at
                ).toLocaleString()}
              </p>
            </div>
            <div style={styles.changeBulkActions}>
              <button
                type="button"
                style={styles.changeApproveButton}
                disabled={actionLoading || status === "ON_HOLD"}
                onClick={() => handleAction("approve")}
              >
                ✓ Approve All
              </button>
              <button
                type="button"
                style={styles.changeRejectButton}
                disabled={actionLoading || status === "ON_HOLD"}
                onClick={() => handleAction("reject")}
              >
                × Reject All
              </button>
            </div>
          </div>
          <div style={styles.changeNotice}>
            Review each change and approve or reject. You can also use Approve All or Reject All for bulk action.
          </div>
          <div style={styles.changeList}>
            {changedFields.map((change, index) => (
              <ChangeComparison
                key={`${change.field_name}-${change.slot_index ?? index}`}
                change={change}
                actionLoading={actionLoading || status === "ON_HOLD"}
                onApprove={() => handleFieldReview(change, "APPROVED")}
                onReject={() => handleFieldReview(change, "REJECTED")}
                registrationId={id}
                token={token}
                onPhotoReplaced={fetchRegistration}
              />
            ))}
          </div>
        </div>
      )}

      {hasProfileChangeAudit && (
        <Section title="Profile Change History">
          {profileChangeHistory.map((change) => (
            <details key={change.id} style={styles.profileChangeHistory}>
              <summary>
                {formatStatus(change.status)} · {new Date(change.created_at).toLocaleString()}
              </summary>
              {(change.submission_history || []).map((submission, index) => (
                <div key={`${change.id}-submission-${index}`}>
                  <strong>
                    Submitted {new Date(submission.submitted_at).toLocaleString()}
                  </strong>
                  <ul>
                    {(submission.changed_fields || []).map((field, fieldIndex) => (
                      <li key={`${field.field_name}-${fieldIndex}`}>
                        {(CHANGE_FIELD_LABELS[field.field_name] || field.field_name)}:{" "}
                        {field.old_value ?? "Not provided"} → {field.new_value ?? "Removed"}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {(change.review_history || []).map((review, index) => (
                <p key={`${change.id}-review-${index}`}>
                  {formatStatus(review.action)} · {new Date(review.reviewed_at).toLocaleString()}
                  {review.reason ? ` · ${review.reason}` : ""}
                </p>
              ))}
            </details>
          ))}
        </Section>
      )}

      {/* ======================================
          PERSONAL INFORMATION
      ======================================= */}
      <Section title="Personal Information">

        <Info label="Full Name" value={data.full_name} />
        <Info label="Gender" value={data.gender} />
        <Info
          label="Date of Birth"
          value={data.date_of_birth}
        />
        <Info label="Religion" value={data.religion} />
        <Info label="Caste" value={data.caste} />
        <Info label="Birth Star" value={data.birth_star} />
        <Info
          label="Marital Status"
          value={data.marital_status}
        />
        <Info label="Height" value={data.height} />
        <Info
          label="Disability"
          value={data.disability}
        />

      </Section>

      {/* ======================================
          LOCATION
      ======================================= */}
      <Section title="Current Location">

        <Info label="Address" value={data.address} />
        <Info label="City" value={data.city} />
        <Info label="District" value={data.district} />
        <Info label="State" value={data.state} />

      </Section>

      {/* ======================================
          EDUCATION
      ======================================= */}
      <Section title="Education">

        <Info
          label="Education Level"
          value={data.education_level}
        />

        <Info
          label="Education"
          value={data.education}
        />

        <Info
          label="Highest Education"
          value={data.highest_education}
        />

      </Section>

      {/* ======================================
          CAREER
      ======================================= */}
      <Section title="Occupation & Career">

        <Info
          label="Occupation Level"
          value={data.occupation_level}
        />

        <Info
          label="Occupation"
          value={data.occupation}
        />

        <Info
          label="Company"
          value={data.company}
        />

        <Info
          label="Income"
          value={data.income}
        />

        <Info
          label="Work Location"
          value={data.work_location}
        />

        <Info
          label="Working Place"
          value={data.working_place}
        />

      </Section>

      {/* ======================================
          CONTACT
      ======================================= */}
      <Section title="Contact Information">

        <Info
          label="Email Address"
          value={data.email}
        />

        <Info
          label="Phone"
          value={data.phone}
        />

        <Info
          label="Alternate Phone"
          value={data.alternate_phone}
        />

        <Info
          label="Contact Person"
          value={data.contact_name}
        />

        <Info
          label="Relationship"
          value={data.relationship}
        />

        <Info
          label="Country Code"
          value={data.country_code}
        />

        <Info
          label="Contact Phone"
          value={data.contact_phone}
        />

        <Info
          label="Additional Phone"
          value={data.extra_phone}
        />

      </Section>

      {/* ======================================
          FAMILY DETAILS
      ======================================= */}
      <Section title="Family Details">

        <Info
          label="Father's Name"
          value={data.father_name}
        />

        <Info
          label="Father's Occupation"
          value={data.father_occupation}
        />

        <Info
          label="Mother's Name"
          value={data.mother_name}
        />

        <Info
          label="Mother's Occupation"
          value={data.mother_occupation}
        />

        <Info
          label="Brothers"
          value={data.brothers}
        />

        <Info
          label="Married Brothers"
          value={data.married_brothers}
        />

        <Info
          label="Sisters"
          value={data.sisters}
        />

        <Info
          label="Married Sisters"
          value={data.married_sisters}
        />

        <Info
          label="Financial Level"
          value={data.financial_level}
        />

        <Info
          label="About Family"
          value={data.about_family}
          full
        />

      </Section>

      {/* ======================================
          PERMANENT ADDRESS
      ======================================= */}
      <Section title="Permanent / Native Address">

        <Info label="Place" value={data.place} />
        <Info
          label="House Name / Flat"
          value={data.house_name}
        />
        <Info
          label="Place / Bus Stop"
          value={data.bus_stop}
        />
        <Info
          label="Post Office / Pin Code"
          value={data.post_office}
        />
        <Info label="Taluk" value={data.taluk} />
        <Info label="Village" value={data.village} />

      </Section>

      {/* ======================================
          ADMIN VERIFICATION
      ======================================= */}
      <div style={styles.actionCard}>

        <h2 style={styles.actionTitle}>
          Admin Verification
        </h2>

        <p style={styles.actionDescription}>
          Check all client details and documents
          before taking an action.
        </p>

        {/* Reason */}
        <textarea
          value={reason}
          onChange={(e) =>
            setReason(e.target.value)
          }
          placeholder="Enter correction or rejection reason..."
          rows={4}
          style={styles.textarea}
        />

        {/* Buttons */}
        <div style={styles.actions}>

          {requiresRecovery ? (
            <button
              style={styles.approveButton}
              disabled={actionLoading}
              onClick={handleRecover}
            >
              Recover for Review
            </button>
          ) : (
            <>
              {status !== "REJECTED" && (
                <>
                  <button
                    type="button"
                    style={styles.correctionButton}
                    onClick={() => navigate(`/admin0005/edit/${id}`)}
                  >
                    Edit Profile
                  </button>
                  <button
                    style={styles.correctionButton}
                    disabled={actionLoading}
                    onClick={() => handleAction("correction")}
                  >
                    ✎ Request Correction
                  </button>

                  {(canReviewProfileChanges
                    || (status !== "APPROVED" && status !== "PUBLISHED")) && (
                    <button
                      style={styles.rejectButton}
                      disabled={actionLoading}
                      onClick={() => handleAction("reject")}
                    >
                      ✕ Reject
                    </button>
                  )}
                </>
              )}
            </>
          )}

          {data.status === "PUBLISHED" && data.account_active && (
            <button
              style={styles.publishButton}
              disabled={actionLoading}
              onClick={handleRegenerateCredentials}
            >
              Email New Login Credentials
            </button>
          )}

          {!requiresRecovery && status !== "ON_HOLD" && (
            <button
              style={{ ...styles.rejectButton, background: "#7c3aed" }}
              disabled={actionLoading}
              onClick={() => setHoldModalOpen(true)}
            >
              ⏸ Hold Profile
            </button>
          )}

          {(canApproveProfile || canReviewProfileChanges) && (
            <button
              style={styles.approveButton}
              disabled={actionLoading}
              onClick={() => handleAction("approve")}
            >
              {canReviewProfileChanges && !canApproveProfile
                ? "Approve Changes"
                : canReviewProfileChanges
                  ? "Approve Profile Changes"
                  : "Approve Profile"}
            </button>
          )}

          {status === "ON_HOLD" && (
            <button
              style={styles.approveButton}
              disabled={actionLoading}
              onClick={handleReleaseHold}
            >
              Release Hold
            </button>
          )}

        </div>

      </div>

      {holdModalOpen && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }}>
          <div style={{ background: "#fff", padding: 24, borderRadius: 10, width: 420, maxWidth: "90%" }}>
            <h3>Hold Profile</h3>
            <label>Reason for Holding Profile</label>
            <textarea
              value={holdReason}
              onChange={(e) => setHoldReason(e.target.value)}
              placeholder="Enter the reason for holding this profile..."
              rows={4}
              style={styles.textarea}
            />
            <div style={styles.actions}>
              <button style={styles.approveButton} disabled={actionLoading} onClick={handleHold}>Confirm Hold</button>
              <button style={styles.rejectButton} onClick={() => setHoldModalOpen(false)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}

/* ==========================================
   SECTION COMPONENT
========================================== */

function Section({ title, children }) {
  return (
    <div style={styles.section}>

      <h2 style={styles.sectionTitle}>
        {title}
      </h2>

      <div style={styles.grid}>
        {children}
      </div>

    </div>
  );
}

/* ==========================================
   INFO COMPONENT
========================================== */

function Info({ label, value, full = false }) {
  return (
    <div
      style={{
        ...styles.infoBox,
        ...(full ? styles.full : {}),
      }}
    >
      <span style={styles.infoLabel}>
        {label}
      </span>

      <span style={styles.infoValue}>
        {value !== null &&
        value !== undefined &&
        value !== ""
          ? String(value)
          : "Not provided"}
      </span>
    </div>
  );
}

function ChangeComparison({
  change,
  actionLoading,
  onApprove,
  onReject,
  registrationId,
  token,
  onPhotoReplaced,
}) {
  const fieldName = change.field_name;
  const label = fieldName === "gallery_photo"
    ? `${CHANGE_FIELD_LABELS.gallery_photo} ${change.slot_index}`
    : CHANGE_FIELD_LABELS[fieldName] || fieldName;
  const isImage = fieldName === "profile_photo" || fieldName === "gallery_photo";
  const isDocument = [
    "identity_document",
    "additional_document",
    "horoscope_file",
  ].includes(fieldName);
  const decision = change.review_status;

  const value = (side) => {
    const text = change[`${side}_value`];
    const url = change[`${side}_value_url`];
    if (url && isImage) {
      return <ProtectedImage src={url} alt={`${side} ${label}`} style={styles.changeImage} />;
    }
    if (url && isDocument) {
      return <ProtectedFileLink href={url}>{text || "View file"}</ProtectedFileLink>;
    }
    return text === null || text === undefined || text === ""
      ? (side === "new" ? "Removed / not provided" : "Not provided")
      : String(text);
  };

  return (
    <div style={styles.changeItem}>
      <div style={styles.changeFieldIdentity}>
        <span style={styles.changeFieldIcon} aria-hidden="true">◎</span>
        <strong style={styles.changeLabel}>{label}</strong>
      </div>
      <div style={styles.changeValues}>
        <div style={styles.changeValueBox}>
          <span style={styles.changeSideLabel}>Previous</span>
          <del>{value("old")}</del>
        </div>
        <span style={styles.changeArrow} aria-hidden="true">→</span>
        <div style={{ ...styles.changeValueBox, ...styles.changeProposedBox }}>
          <span style={styles.changeSideLabel}>Proposed</span>
          <strong style={styles.changeProposed}>{value("new")}</strong>
        </div>
      </div>
      <div style={styles.changeRowActions}>
        {isImage && change.new_value_url ? (
          <PendingPhotoEditor
            change={change}
            registrationId={registrationId}
            token={token}
            onReplaced={onPhotoReplaced}
            disabled={actionLoading}
          />
        ) : null}
        {decision ? (
          <span
            style={{
              ...styles.changeDecisionStatus,
              ...(decision === "APPROVED"
                ? styles.changeApprovedStatus
                : styles.changeRejectedStatus),
            }}
          >
            {decision === "APPROVED" ? "✓ Approved" : "× Rejected"}
          </span>
        ) : null}
        <button
          type="button"
          aria-label={`Approve ${label}`}
          title={`Approve ${label}`}
          style={{
            ...styles.changeApproveButton,
            ...(decision === "APPROVED" ? styles.changeDecisionSelected : {}),
          }}
          disabled={actionLoading || Boolean(decision)}
          onClick={onApprove}
        >
          ✓ Approve
        </button>
        <button
          type="button"
          aria-label={`Reject ${label}`}
          title={`Reject ${label}`}
          style={{
            ...styles.changeRejectButton,
            ...(decision === "REJECTED" ? styles.changeDecisionSelected : {}),
          }}
          disabled={actionLoading || Boolean(decision)}
          onClick={onReject}
        >
          × Reject
        </button>
      </div>
    </div>
  );
}

function PendingPhotoEditor({ change, registrationId, token, onReplaced, disabled }) {
  const canvasRef = useRef(null);
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState(null);
  const [sourceName, setSourceName] = useState("pending-photo.jpg");
  const [zoom, setZoom] = useState(1);
  const [offsetX, setOffsetX] = useState(0);
  const [offsetY, setOffsetY] = useState(0);
  const [outputWidth, setOutputWidth] = useState(800);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open || !source) return undefined;
    const image = new Image();
    image.onload = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const context = canvas.getContext("2d");
      const width = canvas.width;
      const height = canvas.height;
      const scale = Math.max(width / image.naturalWidth, height / image.naturalHeight) * zoom;
      const drawWidth = image.naturalWidth * scale;
      const drawHeight = image.naturalHeight * scale;
      const offsetWidth = (drawWidth - width) * (offsetX / 100);
      const offsetHeight = (drawHeight - height) * (offsetY / 100);
      context.clearRect(0, 0, width, height);
      context.drawImage(
        image,
        (width - drawWidth) / 2 - offsetWidth,
        (height - drawHeight) / 2 - offsetHeight,
        drawWidth,
        drawHeight,
      );
    };
    image.src = source;
    return () => {
      image.onload = null;
    };
  }, [open, source, zoom, offsetX, offsetY, outputWidth]);

  useEffect(() => () => {
    if (source?.startsWith("blob:")) URL.revokeObjectURL(source);
  }, [source]);

  const openEditor = async () => {
    setOpen(true);
    try {
      const response = await fetchWithTokenRefresh(change.new_value_url, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error("Unable to load the pending photo.");
      const blob = await response.blob();
      setSource(URL.createObjectURL(blob));
    } catch (error) {
      alert(error.message || "Unable to load the pending photo.");
      setOpen(false);
    }
  };

  const selectReplacement = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      alert("Choose a valid image file.");
      return;
    }
    setSource((current) => {
      if (current?.startsWith("blob:")) URL.revokeObjectURL(current);
      return URL.createObjectURL(file);
    });
    setSourceName(file.name);
  };

  const saveEditedPhoto = () => {
    const canvas = canvasRef.current;
    if (!canvas || !source) return;
    setSaving(true);
    canvas.toBlob(async (blob) => {
      if (!blob) {
        setSaving(false);
        alert("Unable to prepare the edited photo.");
        return;
      }
      try {
        const formData = new FormData();
        formData.append("field_name", change.field_name);
        formData.append("slot_index", change.slot_index ?? "");
        formData.append("photo", blob, sourceName.replace(/\.[^.]+$/, "") + ".jpg");
        const response = await fetchWithTokenRefresh(
          `${API_URL}/adminpanel/registrations/${registrationId}/replace-pending-photo/`,
          { method: "POST", body: formData },
        );
        const data = await readApiResponse(response);
        if (!response.ok) throw new Error(data.detail || "Unable to replace the pending photo.");
        setOpen(false);
        await onReplaced();
      } catch (error) {
        alert(error.message || "Unable to replace the pending photo.");
      } finally {
        setSaving(false);
      }
    }, "image/jpeg", 0.9);
  };

  return (
    <>
      <button type="button" style={styles.changeEditButton} disabled={disabled} onClick={openEditor}>
        Crop / Replace
      </button>
      {open ? (
        <div style={styles.photoEditorBackdrop} onClick={() => setOpen(false)}>
          <div style={styles.photoEditorModal} onClick={(event) => event.stopPropagation()}>
            <h3 style={{ margin: "0 0 12px" }}>Crop and Replace Pending Photo</h3>
            <canvas
              ref={canvasRef}
              width={outputWidth}
              height={Math.round(outputWidth * 0.7)}
              style={styles.photoEditorCanvas}
            />
            <label style={styles.photoEditorControl}>
              Output width ({outputWidth}px)
              <input
                type="range"
                min="400"
                max="1200"
                step="100"
                value={outputWidth}
                onChange={(event) => setOutputWidth(Number(event.target.value))}
              />
            </label>
            <label style={styles.photoEditorControl}>
              Zoom
              <input type="range" min="1" max="2.5" step="0.05" value={zoom} onChange={(event) => setZoom(Number(event.target.value))} />
            </label>
            <label style={styles.photoEditorControl}>
              Horizontal position
              <input type="range" min="-50" max="50" step="1" value={offsetX} onChange={(event) => setOffsetX(Number(event.target.value))} />
            </label>
            <label style={styles.photoEditorControl}>
              Vertical position
              <input type="range" min="-50" max="50" step="1" value={offsetY} onChange={(event) => setOffsetY(Number(event.target.value))} />
            </label>
            <label style={styles.changeEditButton}>
              Choose replacement
              <input type="file" accept="image/*" onChange={selectReplacement} style={{ display: "none" }} />
            </label>
            <div style={styles.photoEditorActions}>
              <button type="button" style={styles.changeRejectButton} onClick={() => setOpen(false)}>Cancel</button>
              <button type="button" style={styles.changeApproveButton} disabled={saving || !source} onClick={saveEditedPhoto}>
                {saving ? "Saving..." : "Apply Corrected Photo"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}

/* ==========================================
   STATUS HELPERS
========================================== */

function formatStatus(status) {
  return status
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/\b\w/g, (char) =>
      char.toUpperCase()
    );
}

function getStatusStyle(status) {
  switch (status) {
    case "APPROVED":
      return styles.approvedStatus;

    case "REJECTED":
      return styles.rejectedStatus;

    case "CORRECTION_REQUIRED":
      return styles.correctionStatus;

    case "PUBLISHED":
      return styles.publishedStatus;

    case "ON_HOLD":
      return { background: "#fef3c7", color: "#92400e" };

    case "ARCHIVED":
    case "INACTIVE":
      return { background: "#eeeeee", color: "#555555" };

    default:
      return styles.pendingStatus;
  }
}

/* ==========================================
   STYLES
========================================== */

const styles = {
  page: {
    minHeight: "100vh",
    background: "#f5f7fa",
    padding: "35px",
    boxSizing: "border-box",
  },

  header: {
    maxWidth: "1200px",
    margin: "0 auto 25px",
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    gap: "20px",
  },

  title: {
    margin: 0,
    fontSize: "30px",
    color: "#04273c",
  },

  subtitle: {
    marginTop: "8px",
    color: "#687580",
  },

  backButton: {
    border: "none",
    background: "#04273c",
    color: "#fff",
    padding: "11px 20px",
    borderRadius: "7px",
    cursor: "pointer",
    fontSize: "14px",
  },

  statusCard: {
    maxWidth: "1200px",
    margin: "0 auto 20px",
    background: "#fff",
    padding: "22px",
    borderRadius: "12px",
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    gap: "20px",
    boxShadow: "0 2px 10px rgba(0,0,0,0.06)",
  },

  statusLabel: {
    display: "block",
    fontSize: "12px",
    color: "#7a8790",
    marginBottom: "6px",
  },
  changeNotice: {
    padding: "11px 14px",
    marginBottom: 14,
    borderRadius: 8,
    background: "#f0fff7",
    color: "#075c35",
    fontSize: 13,
    lineHeight: 1.5,
  },
  lifecycleHistory: {
    gridColumn: "1 / -1",
    display: "grid",
    gap: "12px",
    width: "100%",
  },
  lifecycleEvent: {
    padding: "12px 14px",
    border: "1px solid #e5e7eb",
    borderRadius: "8px",
    background: "#f9fafb",
    display: "grid",
    gap: "5px",
  },
  changeItem: {
    display: "grid",
    gridTemplateColumns: "minmax(150px, 0.9fr) minmax(400px, 2fr) auto",
    alignItems: "center",
    gap: 14,
    padding: "14px 16px",
    border: "1px solid #dcebe2",
    borderRadius: 9,
    background: "#fff",
    boxShadow: "0 1px 4px rgba(15, 23, 42, 0.04)",
  },
  changeSectionHeader: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 16,
    marginBottom: 14,
  },
  changeSectionTitle: {
    margin: 0,
    color: "#04273c",
    fontSize: 20,
  },
  changeSubmissionTime: {
    margin: "5px 0 0",
    color: "#687580",
    fontSize: 12,
  },
  changeBulkActions: {
    display: "flex",
    gap: 10,
  },
  changeList: {
    display: "grid",
    gap: 10,
  },
  changeFieldIdentity: {
    display: "flex",
    alignItems: "center",
    gap: 10,
    minWidth: 0,
  },
  changeFieldIcon: {
    display: "grid",
    placeItems: "center",
    width: 30,
    height: 30,
    flex: "0 0 30px",
    borderRadius: "50%",
    background: "#eaf7ef",
    color: "#079455",
    fontSize: 18,
  },
  changeLabel: {
    color: "#243b2e",
    overflowWrap: "anywhere",
  },
  changeValues: {
    display: "grid",
    gridTemplateColumns: "minmax(0, 1fr) 20px minmax(0, 1fr)",
    alignItems: "center",
    gap: 10,
    overflowWrap: "anywhere",
  },
  changeValueBox: {
    minHeight: 58,
    padding: "9px 11px",
    borderRadius: 7,
    background: "#f8faf9",
    boxSizing: "border-box",
  },
  changeProposedBox: {
    background: "#effbf4",
  },
  changeSideLabel: {
    display: "block",
    marginBottom: 5,
    color: "#718096",
    fontSize: 10,
    textTransform: "uppercase",
  },
  changeArrow: {
    color: "#079455",
    fontWeight: 700,
  },
  changeProposed: {
    color: "#087442",
  },
  changeRowActions: {
    display: "flex",
    gap: 8,
    flexWrap: "wrap",
    justifyContent: "flex-end",
  },
  changeApproveButton: {
    border: "1px solid #198754",
    background: "#fff",
    color: "#087442",
    padding: "8px 12px",
    borderRadius: 6,
    cursor: "pointer",
    fontWeight: 600,
    whiteSpace: "nowrap",
  },
  changeRejectButton: {
    border: "1px solid #dc3545",
    background: "#fff",
    color: "#c82333",
    padding: "8px 12px",
    borderRadius: 6,
    cursor: "pointer",
    fontWeight: 600,
    whiteSpace: "nowrap",
  },
  changeDecisionSelected: {
    background: "#f3f4f6",
    cursor: "default",
    opacity: 0.75,
  },
  changeDecisionStatus: {
    display: "inline-flex",
    alignItems: "center",
    minHeight: 32,
    padding: "0 10px",
    borderRadius: 6,
    boxSizing: "border-box",
    fontSize: 12,
    fontWeight: 700,
  },
  changeApprovedStatus: {
    border: "1px solid #198754",
    background: "#edf8f1",
    color: "#087442",
  },
  changeRejectedStatus: {
    border: "1px solid #dc3545",
    background: "#fff1f2",
    color: "#c82333",
  },
  changeEditButton: {
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    border: "1px solid #4f46e5",
    background: "#fff",
    color: "#4338ca",
    padding: "8px 12px",
    borderRadius: 6,
    cursor: "pointer",
    fontWeight: 600,
    whiteSpace: "nowrap",
  },
  photoEditorBackdrop: {
    position: "fixed",
    inset: 0,
    zIndex: 1400,
    display: "grid",
    placeItems: "center",
    padding: 20,
    background: "rgba(15, 23, 42, 0.72)",
  },
  photoEditorModal: {
    width: "min(520px, 100%)",
    maxHeight: "90vh",
    overflowY: "auto",
    padding: 20,
    borderRadius: 12,
    background: "#fff",
    boxShadow: "0 24px 60px rgba(0, 0, 0, 0.28)",
  },
  photoEditorCanvas: {
    display: "block",
    width: "100%",
    maxHeight: 280,
    marginBottom: 14,
    borderRadius: 8,
    background: "#eef1ef",
    objectFit: "contain",
  },
  photoEditorControl: {
    display: "grid",
    gap: 6,
    marginBottom: 10,
    color: "#374151",
    fontSize: 13,
    fontWeight: 600,
  },
  photoEditorActions: {
    display: "flex",
    justifyContent: "flex-end",
    gap: 10,
    marginTop: 14,
  },
  changeImage: {
    display: "block",
    width: "min(100%, 220px)",
    height: 160,
    borderRadius: 5,
    objectFit: "cover",
  },

  matrimonyId: {
    fontSize: "20px",
    color: "#04273c",
  },

  status: {
    display: "inline-block",
    padding: "7px 13px",
    borderRadius: "20px",
    fontSize: "13px",
    fontWeight: "600",
  },

  pendingStatus: {
    background: "#fff3cd",
    color: "#856404",
  },

  reviewStatus: {
    background: "#dbeafe",
    color: "#1e40af",
  },

  approvedStatus: {
    background: "#dcfce7",
    color: "#166534",
  },

  rejectedStatus: {
    background: "#fee2e2",
    color: "#991b1b",
  },

  correctionStatus: {
    background: "#ffedd5",
    color: "#9a3412",
  },

  publishedStatus: {
    background: "#e0e7ff",
    color: "#3730a3",
  },

  section: {
    maxWidth: "1200px",
    margin: "0 auto 20px",
    background: "#fff",
    borderRadius: "12px",
    padding: "25px",
    boxSizing: "border-box",
    boxShadow: "0 2px 10px rgba(0,0,0,0.05)",
  },

  sectionTitle: {
    margin: "0 0 20px",
    color: "#04273c",
    fontSize: "20px",
    borderBottom: "1px solid #eee",
    paddingBottom: "12px",
  },

  grid: {
    display: "grid",
    gridTemplateColumns:
      "repeat(auto-fit, minmax(250px, 1fr))",
    gap: "15px",
  },

  infoBox: {
    background: "#f8fafc",
    borderRadius: "8px",
    padding: "13px",
    minHeight: "55px",
    boxSizing: "border-box",
  },

  full: {
    gridColumn: "1 / -1",
  },

  infoLabel: {
    display: "block",
    fontSize: "12px",
    color: "#7a8790",
    marginBottom: "5px",
  },

  infoValue: {
    display: "block",
    color: "#1f2933",
    fontSize: "14px",
    lineHeight: "1.5",
  },

  actionCard: {
    maxWidth: "1200px",
    margin: "0 auto",
    background: "#fff",
    borderRadius: "12px",
    padding: "25px",
    boxSizing: "border-box",
    boxShadow: "0 2px 10px rgba(0,0,0,0.06)",
  },

  actionTitle: {
    margin: "0 0 8px",
    color: "#04273c",
  },

  actionDescription: {
    color: "#687580",
    fontSize: "14px",
  },

  textarea: {
    width: "100%",
    boxSizing: "border-box",
    padding: "12px",
    border: "1px solid #d8dee4",
    borderRadius: "7px",
    resize: "vertical",
    fontFamily: "inherit",
    fontSize: "14px",
    marginTop: "10px",
    outline: "none",
  },

  actions: {
    display: "flex",
    flexWrap: "wrap",
    gap: "12px",
    marginTop: "18px",
  },

  approveButton: {
    border: "none",
    background: "#198754",
    color: "#fff",
    padding: "12px 20px",
    borderRadius: "7px",
    cursor: "pointer",
    fontWeight: "600",
  },

  correctionButton: {
    border: "none",
    background: "#f59e0b",
    color: "#fff",
    padding: "12px 20px",
    borderRadius: "7px",
    cursor: "pointer",
    fontWeight: "600",
  },

  rejectButton: {
    border: "none",
    background: "#dc3545",
    color: "#fff",
    padding: "12px 20px",
    borderRadius: "7px",
    cursor: "pointer",
    fontWeight: "600",
  },

  publishButton: {
    border: "none",
    background: "#4f46e5",
    color: "#fff",
    padding: "12px 20px",
    borderRadius: "7px",
    cursor: "pointer",
    fontWeight: "600",
  },

  center: {
    minHeight: "70vh",
    display: "flex",
    flexDirection: "column",
    justifyContent: "center",
    alignItems: "center",
    gap: "15px",
  },
};
