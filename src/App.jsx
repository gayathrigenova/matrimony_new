import { Routes, Route, useLocation, useNavigate, Navigate } from "react-router-dom";
import { useEffect, useRef } from "react";

import Navbar from "./components/Navbar";
import Footer from "./components/Footer";

import Home from "./pages/Home";
import Search from "./pages/Search";
import Membership from "./pages/Membership";
import Registration from "./pages/Registration";
import Login from "./pages/Login";
import Contact from "./pages/Contact";
import FAQ from "./pages/FAQ";
import Profiles from "./pages/Profile";
import PublicProfileDetails from "./pages/ProfileDetails";

import RegistrationDetails from "./pages/RegistrationDetails1";
import RegistrationStep3 from "./pages/RegistrationD3";

import NotFound from "./pages/NotFound";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";

// Admin
import AdminLogin from "./pages/Admin/AdminLogin";
import AdminDashboard from "./pages/Admin/AdminDashboard";
import RegistrationReview from "./pages/Admin/RegistrationReview";
import AdminProfileEdit from "./pages/Admin/AdminProfileEdit";
import FAQManagement from "./pages/Admin/FAQManagement";
import AdminReports from "./pages/Admin/AdminReports";

// Client
import ClientDashboard from "./pages/ClientDashboard";
import MyProfile from "./pages/Client/MyProfile";
import EditProfile from "./pages/Client/EditProfile";
import SearchMatches from "./pages/Client/SearchMatches";
import ClientProfileDetails from "./pages/Client/ProfileDetails";
import Interests from "./pages/Client/Interests";
import Shortlist from "./pages/Client/Shortlist";
import Messages from "./pages/Client/Messages";
import Settings from "./pages/Client/Settings";

import "./App.css";


function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const idleTimerRef = useRef(null);

  useEffect(() => {
    const hasSession = Boolean(localStorage.getItem("access_token"));
    if (!hasSession) return undefined;

    const resetIdleTimer = () => {
      if (idleTimerRef.current) window.clearTimeout(idleTimerRef.current);
      idleTimerRef.current = window.setTimeout(() => {
        const role = (() => {
          try {
            return JSON.parse(localStorage.getItem("user") || "null")?.role || "";
          } catch {
            return "";
          }
        })();
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        localStorage.removeItem("admin_user");
        localStorage.removeItem("user");
        window.dispatchEvent(new Event("auth-change"));
        navigate(role === "ADMIN" ? "/admin0005/login" : "/login", { replace: true });
      }, 30 * 60 * 1000);
    };

    const activityEvents = ["mousemove", "mousedown", "keydown", "touchstart", "scroll"];
    activityEvents.forEach((eventName) => window.addEventListener(eventName, resetIdleTimer, { passive: true }));
    resetIdleTimer();

    return () => {
      if (idleTimerRef.current) window.clearTimeout(idleTimerRef.current);
      activityEvents.forEach((eventName) => window.removeEventListener(eventName, resetIdleTimer));
    };
  }, [navigate, location.pathname]);

  const clientRoutes = [
    "/dashboard",
    "/profile",
    "/search-matches",
    "/interests",
    "/shortlist",
    "/settings"
  ];

  // Client subpages have their own dashboard layout
  const isClientDashboard = clientRoutes.some(
    route => location.pathname === route || location.pathname.startsWith(route + "/")
  );

  // Public profile view page (/profiles/:id)
  const isProfileViewPage = /^\/profiles\/[^/]+/.test(location.pathname);

  // Admin pages have their own layout
  const isAdminPage = location.pathname.startsWith("/admin");

  const hideMainNavbar = isAdminPage;
  const hideFooter = isClientDashboard || isAdminPage;

  return (
    <div className={`App${location.pathname === "/" ? " home-page" : ""}${isClientDashboard ? " client-dashboard-page" : ""}${isProfileViewPage ? " profile-view-page" : ""}`}>

      {/* Normal website Navbar */}
      {!hideMainNavbar && <Navbar />}

      <main>
        <Routes>

          {/* =========================
              PUBLIC PAGES
          ========================= */}

          <Route path="/" element={<Home />} />
          <Route path="/search" element={<Search />} />
          <Route path="/membership" element={<Membership />} />
          <Route path="/registration" element={<Registration />} />
          <Route path="/login" element={<Login />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/faq" element={<FAQ />} />
          <Route path="/profiles" element={<ClientOnlyRoute><Profiles /></ClientOnlyRoute>} />
          <Route path="/profiles/:id" element={<ClientOnlyRoute><PublicProfileDetails /></ClientOnlyRoute>} />

          {/* Registration Steps */}
          <Route path="/registration-details" element={<RegistrationDetails />} />
          <Route path="/registration-details3" element={<RegistrationStep3 />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password/:uid/:token" element={<ResetPassword />} />

          {/* =========================
              ADMIN 
          ========================= */}

          <Route path="/admin0005/login" element={<AdminLogin />} />
          <Route path="/admin0005/dashboard" element={<AdminOnlyRoute><AdminDashboard /></AdminOnlyRoute>} />
          <Route path="/admin0005/faqs" element={<AdminOnlyRoute><FAQManagement /></AdminOnlyRoute>} />
          <Route path="/admin0005/reports" element={<AdminOnlyRoute><AdminReports /></AdminOnlyRoute>} />
          <Route path="/admin0005/view/:id" element={<AdminOnlyRoute><RegistrationReview /></AdminOnlyRoute>} />
          <Route path="/admin0005/edit/:id" element={<AdminOnlyRoute><AdminProfileEdit /></AdminOnlyRoute>} />

          {/* =========================
              CLIENT
          ========================= */}

          <Route path="/dashboard" element={<ClientOnlyRoute><ClientDashboard /></ClientOnlyRoute>} />
          <Route path="/profile" element={<ClientOnlyRoute><MyProfile /></ClientOnlyRoute>} />
          <Route path="/profile/edit" element={<ClientOnlyRoute><EditProfile /></ClientOnlyRoute>} />
          <Route path="/search-matches" element={<ClientOnlyRoute><SearchMatches /></ClientOnlyRoute>} />
          <Route path="/search-matches/:id" element={<ClientOnlyRoute><ClientProfileDetails /></ClientOnlyRoute>} />
          <Route path="/interests" element={<ClientOnlyRoute><Interests /></ClientOnlyRoute>} />
          <Route path="/shortlist" element={<ClientOnlyRoute><Shortlist /></ClientOnlyRoute>} />
          <Route path="/messages" element={<Navigate to="/" replace />} />
          <Route path="/messages/*" element={<Navigate to="/" replace />} />
          <Route path="/photos" element={<Navigate to="/profile/edit#photos" replace />} />
          <Route path="/settings" element={<ClientOnlyRoute><Settings /></ClientOnlyRoute>} />

          {/* =========================
              404 (MUST BE LAST)
          ========================= */}

          <Route path="*" element={<NotFound />} />

        </Routes>
      </main>

      {/* Normal website Footer */}
      {!hideFooter && <Footer />}

    </div>
  );
}

function ClientOnlyRoute({ children }) {
  const location = useLocation();
  const returnTo = `${location.pathname}${location.search}${location.hash}`;
  if (!localStorage.getItem("access_token")) {
    return <Navigate to="/login" state={{ returnTo }} replace />;
  }

  let role;
  try {
    role = JSON.parse(localStorage.getItem("user") || "null")?.role;
  } catch {
    return <Navigate to="/login" state={{ returnTo }} replace />;
  }

  if (role === "CLIENT") return children;
  if (role === "ADMIN") return <Navigate to="/admin/dashboard" replace />;
  if (role === "BROKER") return <Navigate to="/broker/dashboard" replace />;
  return <Navigate to="/login" state={{ returnTo }} replace />;
}

function AdminOnlyRoute({ children }) {
  if (!localStorage.getItem("access_token")) {
    return <Navigate to="/admin/login" replace />;
  }

  try {
    const storedUser = JSON.parse(
      localStorage.getItem("admin_user") || localStorage.getItem("user") || "null",
    );
    if (storedUser?.role === "ADMIN") return children;
  } catch {
    return <Navigate to="/admin/login" replace />;
  }

  return <Navigate to="/admin/login" replace />;
}


export default function App() {
  return <AppLayout />;
}
