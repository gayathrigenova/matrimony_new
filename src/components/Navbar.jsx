
import { useEffect, useRef, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import './Navbar.css';
import logo from '../assets/logo1.png';
import { API_URL, fetchWithTokenRefresh, hasAuthenticatedSession, readApiResponse } from '../api.js';
import { showLogoutSuccess } from '../logoutNotice.js';
import { Bell } from "lucide-react";

export default function Navbar() {
  const [isOpen, setIsOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchState, setSearchState] = useState({ status: "idle", profile: null, message: "" });
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [profileAvatar, setProfileAvatar] = useState("");
  const [profileName, setProfileName] = useState("");
  const searchRequestRef = useRef(0);
  const profileMenuRef = useRef(null);
  const navigate = useNavigate();
  const [isLoggedIn, setIsLoggedIn] = useState(hasAuthenticatedSession);
  const [isClientLoggedIn, setIsClientLoggedIn] = useState(hasClientSession);

  useEffect(() => {
    const refreshAuthStatus = () => {
      const clientSession = hasClientSession();
      setIsLoggedIn(hasAuthenticatedSession());
      setIsClientLoggedIn(clientSession);
      if (!clientSession) {
        searchRequestRef.current += 1;
        setSearchState({ status: "idle", profile: null, message: "" });
      }
    };
    window.addEventListener('auth-change', refreshAuthStatus);
    window.addEventListener('storage', refreshAuthStatus);
    return () => {
      window.removeEventListener('auth-change', refreshAuthStatus);
      window.removeEventListener('storage', refreshAuthStatus);
    };
  }, []);

  useEffect(() => {
    if (!profileMenuOpen) return undefined;
    const closeOnOutsideClick = (event) => {
      if (!profileMenuRef.current?.contains(event.target)) {
        setProfileMenuOpen(false);
      }
    };
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setProfileMenuOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [profileMenuOpen]);

  useEffect(() => {
    if (!isClientLoggedIn) {
      setNotifications([]);
      setUnreadCount(0);
      setProfileAvatar("");
      setProfileName("");
      return undefined;
    }
    let active = true;
    const loadNotifications = async () => {
      try {
        const [interestResponse, shortlistResponse, profileResponse, unreadResponse] = await Promise.all([
          fetchWithTokenRefresh(`${API_URL}/registrations/interests/received/`),
          fetchWithTokenRefresh(`${API_URL}/registrations/shortlist/`),
          fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/`),
          fetchWithTokenRefresh(`${API_URL}/registrations/interests/unread-count/`),
        ]);
        const [interestData, shortlistData, profileData, unreadData] = await Promise.all([
          readApiResponse(interestResponse),
          readApiResponse(shortlistResponse),
          readApiResponse(profileResponse),
          readApiResponse(unreadResponse),
        ]);
        if (!active) return;
        setProfileAvatar(profileResponse.ok ? (profileData.profile_photo_url || "") : "");
        setProfileName(profileResponse.ok ? (profileData.full_name || "") : "");
        const interests = Array.isArray(interestData) ? interestData : (interestData.results || []);
        const shortlists = Array.isArray(shortlistData) ? shortlistData : (shortlistData.results || []);
        const unread = interests.filter((item) => item.status === "PENDING" && !item.is_read);
        setUnreadCount(
          unreadResponse.ok && Number.isInteger(unreadData.unread_count)
            ? Math.max(0, unreadData.unread_count)
            : unread.length,
        );
        setNotifications([
          ...unread.slice(0, 4).map((item) => ({
            id: `interest-${item.id}`,
            type: "Interest",
            name: item.sender_name || item.profile_name || "A member",
            matrimonyId: item.sender_matrimony_id || item.matrimony_id || "",
            photo: item.sender_profile_photo_url || item.profile_photo_url || null,
            to: item.profile_id ? `/profiles/${item.profile_id}` : "/interests",
          })),
          ...shortlists.slice(0, 2).map((item, index) => ({
            id: `shortlist-${item.id || index}`,
            type: "Shortlist",
            name: item.profile_name || "A member",
            matrimonyId: item.matrimony_id || "",
            photo: item.profile_photo_url || null,
            to: item.profile_id ? `/profiles/${item.profile_id}` : "/shortlist",
          })),
        ]);
      } catch {
        if (active) setNotifications([]);
      }
    };
    loadNotifications();
    const intervalId = window.setInterval(loadNotifications, 15000);
    window.addEventListener("interests-updated", loadNotifications);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener("interests-updated", loadNotifications);
    };
  }, [isClientLoggedIn]);

  const pages = [
    { name: 'Home', path: '/' },
    { name: 'Search', path: '/search' },
    ...(isClientLoggedIn ? [{ name: 'My Profile', path: '/profile' }] : []),
    { name: 'Membership', path: '/membership' },
    ...(isClientLoggedIn ? [{ name: 'Messages', path: '/messages' }] : []),
    { name: 'Contact Us', path: '/contact' },
  ];

  const handleNavClick = () => {
    setIsOpen(false);
  };

  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const handleLogout = () => {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    localStorage.removeItem('admin_user');
    window.dispatchEvent(new Event('auth-change'));
    handleNavClick();
    showLogoutSuccess(() => {
      setIsLoggingOut(false);
      navigate('/', { replace: true });
    });
  };

  const handleSearchSubmit = async (e) => {
    e.preventDefault();
    const requestId = ++searchRequestRef.current;
    const matrimonyId = searchQuery.replace(/\s+/g, "");
    if (!matrimonyId) {
      setSearchState({
        status: "error",
        profile: null,
        message: "Enter a Matrimony ID to search.",
      });
      return;
    }

    if (!hasClientSession()) {
      const returnTo = `/profiles?matrimony_id=${encodeURIComponent(matrimonyId)}`;
      setSearchOpen(false);
      navigate("/login", { state: { returnTo } });
      return;
    }

    setSearchState({ status: "loading", profile: null, message: "" });
    try {
      const query = new URLSearchParams({ matrimony_id: matrimonyId });
      const response = await fetchWithTokenRefresh(
        `${API_URL}/registrations/published/by-matrimony-id/?${query.toString()}`,
      );
      const data = await readApiResponse(response);
      if (!response.ok) {
        throw new Error(data.detail || "Unable to search profiles.");
      }
      if (requestId !== searchRequestRef.current) return;
      setSearchState({ status: "success", profile: data, message: "" });
    } catch (error) {
      if (requestId !== searchRequestRef.current) return;
      setSearchState({
        status: "error",
        profile: null,
        message: error.message || "Unable to search profiles.",
      });
    }
  };

  const handleSearchInputChange = (event) => {
    searchRequestRef.current += 1;
    setSearchQuery(event.target.value);
    setSearchState({ status: "idle", profile: null, message: "" });
  };

  const openSearchedProfile = (profileId) => {
    searchRequestRef.current += 1;
    navigate(`/profiles/${profileId}`);
    setSearchOpen(false);
    setSearchState({ status: "idle", profile: null, message: "" });
  };

  return (
    <nav className="wn-navbar">
      {/* Left: Brand Logo & Name */}
      <div className="wn-nav-brand">
        <NavLink to="/" className="wn-brand-link">
          <div className="wn-logo-graphic">
  <img
    src={logo}
    alt="Wedding Nest Logo"
    className="wn-logo-img"
  />
</div>
         
        </NavLink>
      </div>

      {/* Mobile Search Bar Dropdown */}
      {searchOpen && (
        <div id="mobile-profile-search" className="wn-mobile-search-bar">
          <form onSubmit={handleSearchSubmit}>
            <input
              type="text"
              placeholder="Search Matrimony ID"
              value={searchQuery}
              onChange={handleSearchInputChange}
              autoFocus
            />
            <button type="submit">⌕</button>
            <ProfileIdSearchResult state={searchState} onOpen={openSearchedProfile} />
          </form>
        </div>
      )}

      {/* Hamburger Toggle Button for Mobile */}
      <button
        type="button"
        className="wn-menu-toggle"
        aria-label={isOpen ? "Close navigation menu" : "Open navigation menu"}
        aria-expanded={isOpen}
        aria-controls="mobile-navigation"
        onClick={() => {
          setIsOpen(!isOpen);
          setSearchOpen(false);
        }}
      >
        {isOpen ? '✕' : '☰'}
      </button>

      {/* Center: Navigation Links */}
      <ul id="mobile-navigation" className={`wn-nav-links ${isOpen ? 'open' : ''}`}>
        <li className="wn-mobile-search-item">
          <button
            type="button"
            className="wn-mobile-search-icon"
            aria-label="Search profiles"
            aria-expanded={searchOpen}
            aria-controls="mobile-profile-search"
            onClick={() => {
              setSearchOpen(!searchOpen);
              setIsOpen(false);
            }}
          >
            ⌕ Search profiles
          </button>
        </li>
        {pages.map((page) => (
          <li key={page.path}>
            <NavLink
              to={page.path}
              className={({ isActive }) => (isActive ? 'wn-nav-link wn-active-link' : 'wn-nav-link')}
              onClick={handleNavClick}
            >
              {page.name}
            </NavLink>
          </li>
        ))}
        <li className="wn-mobile-login-item">
          {isLoggedIn ? (
            isClientLoggedIn ? (
              <button
                type="button"
                className="wn-nav-link wn-mobile-login-link wn-mobile-profile-link"
                onClick={() => navigate("/profile")}
              >
                {profileAvatar ? <img src={profileAvatar} alt="" /> : <span>KM</span>}
                My Profile
              </button>
            ) : (
              <button type="button" className="wn-nav-link wn-mobile-login-link" onClick={handleLogout}>
                Logout
              </button>
            )
          ) : (
            <NavLink to="/login" className="wn-nav-link wn-mobile-login-link" onClick={handleNavClick}>
              👤 Login
            </NavLink>
          )}
        </li>
      </ul>

      {/* Right: Search Input & Login Button */}
      <div className={`wn-nav-actions ${isOpen ? 'open' : ''}`}>
        <form onSubmit={handleSearchSubmit} className="wn-search-form wn-desktop-search">
          <span className="wn-search-icon">
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="11" cy="11" r="8"></circle>
    <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
  </svg>
</span>
          <input
            type="text"
            placeholder="Search Matrimony ID"
            value={searchQuery}
            onChange={handleSearchInputChange}
          />
          <ProfileIdSearchResult state={searchState} onOpen={openSearchedProfile} />
        </form>
        {isClientLoggedIn ? (
          <div className="wn-notification-wrap">
            <button
              type="button"
              className="wn-notification-button"
              aria-label={`${unreadCount} unread notifications`}
              aria-expanded={notificationOpen}
              onClick={() => {
                setNotificationOpen((open) => !open);
                setProfileMenuOpen(false);
              }}
            >
              <Bell size={19} aria-hidden="true" />
              {unreadCount > 0 ? <span className="wn-notification-count">{unreadCount}</span> : null}
            </button>
            {notificationOpen ? (
              <div className="wn-notification-menu" role="menu">
                <div className="wn-notification-header">
                  <strong>Notifications</strong>
                  <button type="button" onClick={() => setNotificationOpen(false)}>×</button>
                </div>
                {notifications.length ? notifications.map((notification) => (
                  <button
                    type="button"
                    className="wn-notification-item"
                    role="menuitem"
                    key={notification.id}
                    onClick={() => {
                      setNotificationOpen(false);
                      if (notification.type === "Interest") {
                        fetchWithTokenRefresh(`${API_URL}/registrations/interests/received/mark-read/`, { method: "POST" })
                          .catch(() => {});
                        setUnreadCount(0);
                        window.dispatchEvent(new Event("interests-updated"));
                      }
                      navigate(notification.to);
                    }}
                  >
                    {notification.photo ? (
                      <img src={notification.photo} alt="" />
                    ) : (
                      <span className="wn-notification-avatar" aria-hidden="true">KM</span>
                    )}
                    <span>
                      <strong>{notification.name}</strong>
                      <span>{notification.type}{notification.matrimonyId ? ` · ${notification.matrimonyId}` : ""}</span>
                    </span>
                  </button>
                )) : (
                  <p className="wn-notification-empty">No new notifications.</p>
                )}
              </div>
            ) : null}
          </div>
        ) : null}
        {isLoggedIn ? (
          isClientLoggedIn ? (
            <div className="wn-profile-menu-wrap" ref={profileMenuRef}>
              <button
                type="button"
                className="wn-profile-avatar-button"
                onClick={() => {
                  setProfileMenuOpen((open) => !open);
                  setNotificationOpen(false);
                }}
                aria-label={`Open account menu for ${profileName || "logged-in member"}`}
                aria-expanded={profileMenuOpen}
                title={profileName || "My Account"}
              >
                <span className="wn-profile-avatar-image">
                  {profileAvatar ? (
                    <img src={profileAvatar} alt="" />
                  ) : (
                    <span>{profileName?.trim().charAt(0)?.toUpperCase() || "KM"}</span>
                  )}
                </span>
                <span className="wn-profile-greeting">
                  Hi, {profileName?.trim().split(/\s+/)[0] || "Member"}
                </span>
              </button>
              {profileMenuOpen ? (
                <div className="wn-profile-menu" role="menu">
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      navigate("/profile");
                    }}
                  >
                    My Profile
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      handleLogout();
                    }}
                    className="wn-profile-menu-logout"
                  >
                    Logout
                  </button>
                </div>
              ) : null}
            </div>
          ) : (
            <button type="button" className="wn-login-btn" onClick={handleLogout}>
              Logout
            </button>
          )
        ) : (
          <NavLink to="/login" className="wn-login-btn" onClick={handleNavClick}>
            <span className="wn-login-icon">👤</span> Login
          </NavLink>
        )}
      </div>
    </nav>
  );
}

function ProfileIdSearchResult({ state, onOpen }) {
  if (state.status === "idle") return null;

  return (
    <div className="wn-profile-search-result" aria-live="polite">
      {state.status === "loading" ? (
        <p role="status">Searching profiles…</p>
      ) : state.status === "error" ? (
        <p role="alert">{state.message}</p>
      ) : (
        <button
          type="button"
          className="wn-profile-search-match"
          onClick={() => onOpen(state.profile.id)}
        >
          <strong>
            {state.profile.full_name}
            {state.profile.matrimony_id ? ` (${state.profile.matrimony_id})` : ""}
          </strong>
          <span>
            {[
              state.profile.age != null ? `${state.profile.age} Yrs` : "",
              state.profile.occupation || state.profile.occupation_level,
              state.profile.caste,
            ].filter(Boolean).join(", ")}
          </span>
          <span>
            {[state.profile.district, state.profile.state].filter(Boolean).join(", ")}
          </span>
          <span className="wn-profile-search-open">View Profile</span>
        </button>
      )}
    </div>
  );
}

function hasClientSession() {
  if (!hasAuthenticatedSession()) return false;
  try {
    return JSON.parse(localStorage.getItem('user') || 'null')?.role === 'CLIENT';
  } catch {
    return false;
  }
}
