import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import "../pages/ClientDashboard.css";


export default function ClientLayout({ children }) {
  const navigate = useNavigate();
  const location = useLocation();

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [loading, setLoading] = useState(true);
  const [unreadInterestCount, setUnreadInterestCount] = useState(0);

  const token = localStorage.getItem("access_token");

  useEffect(() => {
    // 1. Auth check
    if (!token) {
      navigate("/login");
      return;
    }

    // 2. Client Role protection check
    const userString = localStorage.getItem("user");
    if (userString) {
      try {
        const userObj = JSON.parse(userString);
        if (userObj.role === "ADMIN") {
          navigate("/admin0005/dashboard");
          return;
        } else if (userObj.role === "BROKER") {
          navigate("/broker/dashboard");
          return;
        }
      } catch (err) {
        console.error("Failed to parse user string from localStorage", err);
      }
    }

    // Load profile header summary
    fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/`, {
      method: "GET",
    })
      .then(async (res) => {
        if (!res.ok) {
          if (res.status === 401) {
            localStorage.removeItem("access_token");
            localStorage.removeItem("refresh_token");
            localStorage.removeItem("user");
            window.dispatchEvent(new Event("auth-change"));
            navigate("/login");
            return;
          }
          const data = await readApiResponse(res);
          throw new Error(data.detail || `Failed to load profile (HTTP ${res.status}).`);
        }
        await readApiResponse(res);
      })
      .catch((err) => {
        console.error("ClientLayout profile error:", err.message);
        setProfileError(err.message || "Unable to load your profile.");
      })
      .finally(() => {
        setLoading(false);
      });
  }, [token, navigate]);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    let active = true;
    let requestInProgress = false;
    const fetchUnreadInterestCount = async () => {
      if (requestInProgress) return;
      requestInProgress = true;
      try {
        const response = await fetchWithTokenRefresh(
          `${API_URL}/registrations/interests/unread-count/`,
        );
        const data = await readApiResponse(response);
        if (!response.ok) {
          throw new Error(data.detail || "Unable to load unread interests.");
        }
        if (active && Number.isInteger(data.unread_count)) {
          setUnreadInterestCount(Math.max(0, data.unread_count));
        }
      } catch (error) {
        if (active) {
          console.error("Unread interests error:", error.message);
        }
      } finally {
        requestInProgress = false;
      }
    };

    fetchUnreadInterestCount();
    const intervalId = window.setInterval(fetchUnreadInterestCount, 15000);
    window.addEventListener("focus", fetchUnreadInterestCount);
    window.addEventListener("interests-updated", fetchUnreadInterestCount);

    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener("focus", fetchUnreadInterestCount);
      window.removeEventListener("interests-updated", fetchUnreadInterestCount);
    };
  }, [token]);

  const isActive = (path) => {
    if (path === "/dashboard" && location.pathname === "/dashboard") return true;
    if (path !== "/dashboard" && location.pathname.startsWith(path)) return true;
    return false;
  };

  if (loading) {
    return (
      <div className="dashboard-loading">
        <div className="loading-spinner"></div>
        <p>Loading dashboard...</p>
      </div>
    );
  }

  return (
    <div className="client-dashboard">
      {/* MOBILE SIDEBAR OVERLAY */}
      {sidebarOpen && (
        <div
          className="sidebar-overlay"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* SIDEBAR */}
      <aside className={`dashboard-sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <nav className="sidebar-nav">
          <p className="nav-heading">MAIN MENU</p>

          <button
            className={`nav-item ${isActive("/dashboard") ? "active" : ""}`}
            onClick={() => {
              navigate("/dashboard");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">▦</span>
            <span>Dashboard</span>
          </button>

          <button
            className={`nav-item ${isActive("/profile") ? "active" : ""}`}
            onClick={() => {
              navigate("/profile");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">◎</span>
            <span>My Profile</span>
          </button>

          <button
            className={`nav-item ${location.pathname === "/profile/edit" && location.hash === "#photos" ? "active" : ""}`}
            onClick={() => {
              navigate("/profile/edit#photos");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">▧</span>
            <span>Manage Photos</span>
          </button>

          <button
            className={`nav-item ${isActive("/interests") ? "active" : ""}`}
            onClick={() => {
              navigate("/interests");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">♡</span>
            <span>Interests</span>
            {Boolean(token) && unreadInterestCount > 0 && (
              <span
                className="nav-notification-badge"
                aria-label={`${unreadInterestCount} unread incoming interests`}
              >
                {unreadInterestCount}
              </span>
            )}
          </button>

          <button
            className={`nav-item ${isActive("/shortlist") ? "active" : ""}`}
            onClick={() => {
              navigate("/shortlist");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">☆</span>
            <span>Shortlist</span>
          </button>

          <button
            className={`nav-item ${isActive("/membership") ? "active" : ""}`}
            onClick={() => {
              navigate("/membership");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">★</span>
            <span>Membership</span>
          </button>

          <p className="nav-heading second-heading">ACCOUNT</p>

          <button
            className={`nav-item ${isActive("/settings") ? "active" : ""}`}
            onClick={() => {
              navigate("/settings");
              setSidebarOpen(false);
            }}
          >
            <span className="nav-icon">⚙</span>
            <span>Settings</span>
          </button>
        </nav>
      </aside>

      {/* MAIN AREA */}
      <div className="dashboard-main">
        {/* MOBILE MENU BUTTON */}
        <button
          type="button"
          className="dashboard-mobile-menu"
          onClick={() => setSidebarOpen(true)}
        >
          ☰
        </button>

        {/* CONTENT */}
        <main className="dashboard-content">
          {profileError && (
            <div className="alert-message error" role="alert">
              Your profile could not be loaded: {profileError}
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
