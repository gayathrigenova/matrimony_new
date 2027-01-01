import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../../api.js";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./AdminDashboard.css";
import { showLogoutSuccess } from "../../logoutNotice.js";


export default function AdminDashboard() {
  const navigate = useNavigate();

  const [registrations, setRegistrations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("PENDING");
  const [searchTerm, setSearchTerm] = useState("");
  const [error, setError] = useState("");
  const [archivingRegistrationId, setArchivingRegistrationId] = useState(null);

  // =====================================================
  // NORMALIZE STATUS
  // =====================================================

  const normalizeStatus = useCallback((status) => {
    if (!status) return "PENDING";

    const value = String(status).trim().toUpperCase();

    switch (value) {
      case "PENDING":
        return "PENDING";

      case "UNDER_REVIEW":
      case "UNDER REVIEW":
        return "UNDER_REVIEW";

      case "APPROVED":
      case "PUBLISHED":
        return "APPROVED";

      case "REJECTED":
        return "REJECTED";

      case "CORRECTION_REQUIRED":
      case "CORRECTION REQUIRED":
        return "CORRECTION_REQUIRED";

      case "ARCHIVED":
        return "ARCHIVED";

      default:
        return value;
    }
  }, []);

  // =====================================================
  // FETCH REGISTRATIONS
  // =====================================================

  const fetchRegistrations = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const token = localStorage.getItem("access_token");

      if (!token) {
        navigate("/admin0005/login");
        return;
      }

      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/`,
        {
          method: "GET",
          headers: { "Content-Type": "application/json" },
          authRedirect: "/admin0005/login",
        }
      );

      const data = await readApiResponse(response);

      // =================================================
      // TOKEN ERROR
      // =================================================

      if (response.status === 401) {
        // fetchWithTokenRefresh already redirects when refresh authentication
        // fails. Keep the current page state for other 401 causes.
        return;
      }

      if (!response.ok) {
        throw new Error(
          data?.detail ||
            data?.message ||
            "Unable to load registrations."
        );
      }

      // =================================================
      // HANDLE DIFFERENT API RESPONSE FORMATS
      // =================================================

      let registrationList = [];

      if (Array.isArray(data)) {
        registrationList = data;
      } else if (Array.isArray(data.results)) {
        registrationList = data.results;
      } else if (Array.isArray(data.registrations)) {
        registrationList = data.registrations;
      } else {
        registrationList = [];
      }

      // =================================================
      // FORMAT DATA
      // =================================================

      const formattedData = registrationList.map((item) => {
        const registration = item.registration || item;
        const verification = item.verification || {};

        /*
          IMPORTANT:

          Backend may have status in:
          registration.status
          OR
          verification.status

          Verification status is preferred.
        */

        const rawStatus = registration.status === "ARCHIVED"
          ? "ARCHIVED"
          : verification.status || registration.status || "PENDING";

        const normalizedStatus = normalizeStatus(rawStatus);

        return {
          ...registration,

          verification,
          has_pending_changes: Boolean(item.has_pending_changes),
          pending_change_submitted_at: item.pending_change_submitted_at,
          pending_photo_count: Number(item.pending_photo_count || 0),

          verification_status: normalizedStatus,

          // Use normalized status for dashboard
          dashboard_status: normalizedStatus,
        };
      });

      setRegistrations(formattedData);
    } catch (error) {
      console.error("Admin Dashboard Error:", error);

      setError(
        error.message || "Failed to load registrations."
      );

      setRegistrations([]);
    } finally {
      setLoading(false);
    }
  }, [navigate, normalizeStatus]);

  // =====================================================
  // INITIAL LOAD
  // =====================================================

  useEffect(() => {
    const timer = setTimeout(fetchRegistrations, 0);
    return () => clearTimeout(timer);
  }, [fetchRegistrations]);

  // =====================================================
  // COUNTS
  // =====================================================

  const totalCount = registrations.length;

  const pendingCount = registrations.filter(
    (item) => item.dashboard_status === "PENDING"
  ).length;

  const reviewCount = registrations.filter(
    (item) => item.dashboard_status === "UNDER_REVIEW"
  ).length;

  const approvedCount = registrations.filter(
    (item) => item.dashboard_status === "APPROVED"
  ).length;

  const rejectedCount = registrations.filter(
    (item) => item.dashboard_status === "REJECTED"
  ).length;

  const pendingProfileChangesCount = registrations.filter(
    (item) => item.has_pending_changes
  ).length;
  const pendingPhotoCount = registrations.reduce(
    (total, item) => total + item.pending_photo_count,
    0,
  );
  const pendingDeactivationCount = registrations.filter(
    (item) => item.deactivation_requested
  ).length;

  // =====================================================
  // FILTER
  // =====================================================

  const filteredRegistrations = registrations.filter((registration) => {
    const matchesFilter = filter === "ALL"
      || (filter === "INACTIVE" && !registration.account_active)
      || (filter === "ARCHIVED" && registration.status === "ARCHIVED")
      || (filter === "PENDING_PROFILE_CHANGES" && registration.has_pending_changes)
      || (filter === "PENDING_PHOTOS" && registration.pending_photo_count > 0)
      || (filter === "PENDING_DEACTIVATION" && registration.deactivation_requested)
      || registration.dashboard_status === filter;
    const query = searchTerm.trim().toLowerCase();
    const matchesSearch = !query || [
      registration.matrimony_id,
      registration.full_name,
      registration.email,
      registration.phone,
      registration.city,
      registration.district,
    ].some((value) => String(value || "").toLowerCase().includes(query));
    return matchesFilter && matchesSearch;
  });

  // =====================================================
  // LOGOUT
  // =====================================================

  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const logout = () => {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("admin_user");
    localStorage.removeItem("user");
    window.dispatchEvent(new Event("auth-change"));

    showLogoutSuccess(() => {
      setIsLoggingOut(false);
      navigate("/admin0005/login", { replace: true });
    });
  };

  // =====================================================
  // VIEW REGISTRATION
  // =====================================================

  const handleApprovePublish = async (registration) => {
    if (!window.confirm("Approve and publish this profile?")) return;
    try {
      const approveRes = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${registration.id}/approve/`,
        { method: "POST", headers: { "Content-Type": "application/json" }, authRedirect: "/admin0005/login" }
      );
      if (!approveRes.ok) {
        const d = await readApiResponse(approveRes);
        alert(d.detail || "Approve failed");
        return;
      }
      const publishRes = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${registration.id}/publish/`,
        { method: "POST", headers: { "Content-Type": "application/json" }, authRedirect: "/admin0005/login" }
      );
      if (!publishRes.ok) {
        const d = await readApiResponse(publishRes);
        alert(d.detail || "Publish failed");
        return;
      }
      await fetchRegistrations();
    } catch {
      alert("Unable to connect.");
    }
  };

  const handleView = (registration) => {
    if (!registration.id) {
      console.error("Registration ID missing:", registration);
      return;
    }
    navigate(`/admin0005/view/${registration.id}`);
  };

  const handleArchive = async (registration) => {
    const profileName = registration.full_name || registration.name || "this profile";
    if (!window.confirm(
      `Archive ${profileName}'s profile? Its Matrimony ID, account, profile data, documents, photos, and related records will be retained.`
    )) {
      return;
    }

    setArchivingRegistrationId(registration.id);
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${registration.id}/`,
        {
          method: "DELETE",
          headers: { "Content-Type": "application/json" },
          authRedirect: "/admin0005/login",
        }
      );
      const data = await readApiResponse(response);

      if (!response.ok) {
        throw new Error(data.detail || "Unable to archive this profile.");
      }

      alert(data.message || "Profile archived; its data was retained.");
      await fetchRegistrations();
    } catch (archiveError) {
      console.error("Admin profile archive error:", archiveError);
      alert(archiveError.message || "Unable to archive this profile.");
    } finally {
      setArchivingRegistrationId(null);
    }
  };

  const handleRecover = async (registration) => {
    if (!window.confirm(
      `Recover ${registration.full_name || "this profile"} for admin review? It will not be published automatically.`
    )) return;
    try {
      setArchivingRegistrationId(registration.id);
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${registration.id}/recover/`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          authRedirect: "/admin0005/login",
        }
      );
      if (response.status === 401) return;
      const data = await readApiResponse(response);
      if (!response.ok) {
        throw new Error(data.detail || "Unable to recover this profile.");
      }
      alert(data.message || "Profile recovered for admin review.");
      await fetchRegistrations();
    } catch (recoverError) {
      console.error("Admin profile recovery error:", recoverError);
      alert(recoverError.message || "Unable to recover this profile.");
    } finally {
      setArchivingRegistrationId(null);
    }
  };

  const handleDeactivationDecision = async (registration, decision) => {
    const label = registration.full_name || "this client";
    const approved = decision === "approve";
    if (!window.confirm(
      `${approved ? "Approve" : "Reject"} the account deactivation request for ${label}?`
    )) return;

    setArchivingRegistrationId(registration.id);
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/deactivation/${registration.id}/${decision}/`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          authRedirect: "/admin0005/login",
        },
      );
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(data.detail || `Unable to ${decision} deactivation request.`);
      alert(data.message || `Deactivation request ${decision}d.`);
      await fetchRegistrations();
    } catch (error) {
      alert(error.message || `Unable to ${decision} deactivation request.`);
    } finally {
      setArchivingRegistrationId(null);
    }
  };

  // =====================================================
  // STATUS TEXT
  // =====================================================

  const getStatusText = (status) => {
    switch (status) {
      case "PENDING":
        return "PENDING";

      case "UNDER_REVIEW":
        return "UNDER REVIEW";

      case "APPROVED":
        return "APPROVED";

      case "REJECTED":
        return "REJECTED";

      case "CORRECTION_REQUIRED":
        return "CORRECTION REQUIRED";

      case "ON_HOLD":
        return "ON HOLD";

      case "ARCHIVED":
        return "ARCHIVED";

      case "ALL":
        return "ALL";

      case "INACTIVE":
        return "INACTIVE";

      case "PENDING_PROFILE_CHANGES":
        return "PENDING PROFILE CHANGES";

      default:
        return status || "-";
    }
  };

  // =====================================================
  // STATUS CLASS
  // =====================================================

  const getStatusClass = (status) => {
    switch (status) {
      case "PENDING":
        return "pending";

      case "UNDER_REVIEW":
        return "under-review";

      case "APPROVED":
        return "approved";

      case "REJECTED":
        return "rejected";

      case "CORRECTION_REQUIRED":
        return "correction-required";

      case "ARCHIVED":
        return "archived";

      default:
        return "";
    }
  };

  // =====================================================
  // RENDER
  // =====================================================

  return (
    <div className="admin-dashboard">

      {/* =================================================
          HEADER
      ================================================= */}

      <header className="admin-header">
        <div>
          <h1>Admin Dashboard</h1>
          <p>Registration Checking Panel</p>
        </div>

        <button
          type="button"
          onClick={() => navigate("/admin0005/faqs")}
          className="faq-management-link"
        >
          Manage FAQs
        </button>
        <button
  type="button"
  onClick={() => navigate("/admin0005/reports")}
  className="faq-management-link"
>
  Reports
</button>
        <button
          type="button"
          onClick={logout}
          className="logout-btn"
        >
          Logout
        </button>
      </header>

      {/* =================================================
          STATISTICS
      ================================================= */}

      <div className="admin-stats">

        {/* TOTAL */}

        <div className="stat-card">
          <h3>Total</h3>
          <strong>{totalCount}</strong>
        </div>

        {/* PENDING */}

        <div className="stat-card pending">
          <h3>Pending</h3>
          <strong>{pendingCount}</strong>
        </div>

        {/* UNDER REVIEW */}

        <div className="stat-card review">
          <h3>Under Review</h3>
          <strong>{reviewCount}</strong>
        </div>

        {/* APPROVED */}

        <div className="stat-card approved">
          <h3>Approved</h3>
          <strong>{approvedCount}</strong>
        </div>

        {/* REJECTED */}

        <div className="stat-card rejected">
          <h3>Rejected</h3>
          <strong>{rejectedCount}</strong>
        </div>

      </div>

      {/* =================================================
          CONTENT
      ================================================= */}

      <div className="admin-content">

        {/* =================================================
            FILTER BUTTONS
        ================================================= */}

        <div className="filter-buttons">

          <button
            type="button"
            className={filter === "ALL" ? "active" : ""}
            onClick={() => setFilter("ALL")}
          >
            All Profiles
          </button>

          <button
            type="button"
            className={
              filter === "PENDING"
                ? "active"
                : ""
            }
            onClick={() => setFilter("PENDING")}
          >
            Pending
          </button>

          <button
            type="button"
            className={
              filter === "UNDER_REVIEW"
                ? "active"
                : ""
            }
            onClick={() =>
              setFilter("UNDER_REVIEW")
            }
          >
            Under Review
          </button>

          <button
            type="button"
            className={filter === "PENDING_PROFILE_CHANGES" ? "active" : ""}
            onClick={() => setFilter("PENDING_PROFILE_CHANGES")}
          >
            Pending Profile Changes ({pendingProfileChangesCount})
          </button>
          <button
            type="button"
            className={filter === "PENDING_PHOTOS" ? "active" : ""}
            onClick={() => setFilter("PENDING_PHOTOS")}
          >
            Pending Photos ({pendingPhotoCount})
          </button>
          <button
            type="button"
            className={filter === "PENDING_DEACTIVATION" ? "active" : ""}
            onClick={() => setFilter("PENDING_DEACTIVATION")}
          >
            Pending Deactivation ({pendingDeactivationCount})
          </button>

          <button
            type="button"
            className={
              filter === "APPROVED"
                ? "active"
                : ""
            }
            onClick={() => setFilter("APPROVED")}
          >
            Approved
          </button>

          <button
            type="button"
            className={
              filter === "REJECTED"
                ? "active"
                : ""
            }
            onClick={() => setFilter("REJECTED")}
          >
            Rejected
          </button>

          <button
            type="button"
            className={filter === "CORRECTION_REQUIRED" ? "active" : ""}
            onClick={() => setFilter("CORRECTION_REQUIRED")}
          >
            Correction Required
          </button>

          <button
            type="button"
            className={filter === "ON_HOLD" ? "active" : ""}
            onClick={() => setFilter("ON_HOLD")}
          >
            On Hold
          </button>

          <button
            type="button"
            className={filter === "ARCHIVED" ? "active" : ""}
            onClick={() => setFilter("ARCHIVED")}
          >
            Archived
          </button>

          <button
            type="button"
            className={filter === "INACTIVE" ? "active" : ""}
            onClick={() => setFilter("INACTIVE")}
          >
            Inactive Accounts
          </button>

        </div>

        <input
          type="search"
          value={searchTerm}
          onChange={(event) => setSearchTerm(event.target.value)}
          placeholder="Search Matrimony ID, name, email, phone, or location"
          aria-label="Search profiles by Matrimony ID or registered details"
          className="admin-registration-search"
        />

        {/* =================================================
            ERROR
        ================================================= */}

        {error && (
          <div className="empty-state">
            <h3>Unable to load registrations</h3>
            <p>{error}</p>

            <button
              type="button"
              className="view-btn"
              onClick={fetchRegistrations}
              style={{ marginTop: "15px" }}
            >
              Try Again
            </button>
          </div>
        )}

        {/* =================================================
            LOADING
        ================================================= */}

        {!error && loading && (
          <p className="loading-text">
            Loading registrations...
          </p>
        )}

        {/* =================================================
            EMPTY
        ================================================= */}

        {!error &&
          !loading &&
          filteredRegistrations.length === 0 && (
            <div className="empty-state">

              <h3>No registrations found</h3>

              <p>
                There are no{" "}
                {getStatusText(filter).toLowerCase()}{" "}
                registrations.
              </p>

            </div>
          )}

        {/* =================================================
            TABLE
        ================================================= */}

        {!error &&
          !loading &&
          filteredRegistrations.length > 0 && (

            <div className="registration-table-wrapper">

              <table className="registration-table">

                <thead>
                  <tr>
                    <th>Matrimony ID</th>
                    <th>Name</th>
                    <th>Gender</th>
                    <th>DOB</th>
                    <th>Caste</th>
                    <th>Change Submitted</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>

                <tbody>

                  {filteredRegistrations.map(
                    (registration) => (

                      <tr
                        key={
                          registration.id ||
                          registration.matrimony_id
                        }
                      >

                        {/* MATRIMONY ID */}

                        <td>
                          {registration.matrimony_id ||
                            "Not Generated"}
                        </td>

                        {/* NAME */}

                        <td>
                          {registration.full_name ||
                            registration.name ||
                            "-"}
                        </td>

                        {/* GENDER */}

                        <td>
                          {registration.gender || "-"}
                        </td>

                        {/* DOB */}

                        <td>
                          {registration.date_of_birth ||
                            registration.dob ||
                            "-"}
                        </td>

                        {/* CASTE */}

                        <td>
                          {registration.caste || "-"}
                        </td>

                        <td>
                          {registration.pending_change_submitted_at
                            ? new Date(registration.pending_change_submitted_at).toLocaleString()
                            : "-"}
                        </td>

                        {/* STATUS */}

                        <td>

                          <span
                            className={`status ${getStatusClass(
                              registration.dashboard_status
                            )}`}
                          >
                            {getStatusText(
                              registration.dashboard_status
                            )}
                          </span>
                          {registration.has_pending_changes && (
                            <span className="profile-updated-indicator">
                              Updated
                            </span>
                          )}
                          {!registration.account_active && (
                            <span className="profile-updated-indicator">
                              Account inactive
                            </span>
                          )}
                          {registration.deactivation_requested && (
                            <span className="profile-updated-indicator">
                              Deactivation requested
                              {registration.deactivation_requested_at
                                ? ` · ${new Date(registration.deactivation_requested_at).toLocaleString()}`
                                : ""}
                            </span>
                          )}

                        </td>

                        {/* ACTION */}

                        <td className="admin-action-buttons">

                          <button
                            type="button"
                            className="view-btn"
                            onClick={() =>
                              handleView(
                                registration
                              )
                            }
                          >
                            View
                          </button>
                          <button
                            type="button"
                            className="view-btn"
                            onClick={() => navigate(`/admin0005/edit/${registration.id}`)}
                          >
                            Edit
                          </button>
                          {registration.deactivation_requested && (
                            <>
                              <button
                                type="button"
                                className="approve-btn approve-profile-btn"
                                onClick={() => handleDeactivationDecision(registration, "approve")}
                                disabled={archivingRegistrationId === registration.id}
                              >
                                Approve Deactivation
                              </button>
                              <button
                                type="button"
                                className="remove-profile-btn"
                                onClick={() => handleDeactivationDecision(registration, "reject")}
                                disabled={archivingRegistrationId === registration.id}
                              >
                                Reject Request
                              </button>
                            </>
                          )}
                          {registration.status !== "ARCHIVED"
                            && registration.account_active
                            && registration.status !== "PUBLISHED"
                            && registration.status !== "ON_HOLD"
                            && registration.status !== "REJECTED" && (
                            <button
                              type="button"
                              className="approve-btn approve-profile-btn"
                              onClick={() => handleApprovePublish(registration)}
                            >
                              Approve
                            </button>
                          )}
                          {(registration.status === "ARCHIVED"
                            || !registration.account_active
                            || registration.status === "REJECTED") && (
                            <button
                              type="button"
                              className="approve-btn"
                              onClick={() => handleRecover(registration)}
                              disabled={archivingRegistrationId === registration.id}
                            >
                              Recover
                            </button>
                          )}
                          <button
                            type="button"
                            className="remove-profile-btn"
                            onClick={() => handleArchive(registration)}
                            disabled={
                              archivingRegistrationId === registration.id
                              || registration.status === "ARCHIVED"
                            }
                          >
                            {archivingRegistrationId === registration.id
                              ? "Working..."
                              : registration.status === "ARCHIVED"
                                ? "Archived"
                                : "Archive"}
                          </button>

                        </td>

                      </tr>

                    )
                  )}

                </tbody>

              </table>

            </div>

          )}

      </div>

    </div>
  );
}
