import { Routes, Route, useLocation, useNavigate, Navigate } from "react-router-dom";
import { lazy, Suspense, useEffect, useRef } from "react";

import Navbar from "./components/Navbar";
import Footer from "./components/Footer";

import Home from "./pages/Home";
const Search = lazy(() => import("./pages/Search"));
const Membership = lazy(() => import("./pages/Membership"));
const Registration = lazy(() => import("./pages/Registration"));
const Login = lazy(() => import("./pages/Login"));
const Contact = lazy(() => import("./pages/Contact"));
const FAQ = lazy(() => import("./pages/FAQ"));
const PublicProfileDetails = lazy(() => import("./pages/ProfileDetails"));
const RegistrationDetails = lazy(() => import("./pages/RegistrationDetails1"));
const RegistrationStep3 = lazy(() => import("./pages/RegistrationD3"));
const NotFound = lazy(() => import("./pages/NotFound"));
const ForgotPassword = lazy(() => import("./pages/ForgotPassword"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const AdminLogin = lazy(() => import("./pages/Admin/AdminLogin"));
const AdminDashboard = lazy(() => import("./pages/Admin/AdminDashboard"));
const RegistrationReview = lazy(() => import("./pages/Admin/RegistrationReview"));
const AdminProfileEdit = lazy(() => import("./pages/Admin/AdminProfileEdit"));
const FAQManagement = lazy(() => import("./pages/Admin/FAQManagement"));
const AdminReports = lazy(() => import("./pages/Admin/AdminReports"));
const ClientDashboard = lazy(() => import("./pages/ClientDashboard"));
const MyProfile = lazy(() => import("./pages/Client/MyProfile"));
const EditProfile = lazy(() => import("./pages/Client/EditProfile"));
const SearchMatches = lazy(() => import("./pages/Client/SearchMatches"));
const ClientProfileDetails = lazy(() => import("./pages/Client/ProfileDetails"));
const Interests = lazy(() => import("./pages/Client/Interests"));
const Shortlist = lazy(() => import("./pages/Client/Shortlist"));
const Settings = lazy(() => import("./pages/Client/Settings"));
import SeoManager from "./components/SeoManager";
import AnalyticsManager from "./components/AnalyticsManager";
import SeoLandingPage from "./pages/SeoLandingPage";
import { SEO_LANDING_PAGES } from "./data/seoLandingPages";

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

      <SeoManager />
      <AnalyticsManager />

      <main>
        <Suspense fallback={<div className="route-loading" role="status">Loading page…</div>}>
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
          {SEO_LANDING_PAGES.map((page) => (
            <Route key={page.path} path={page.path} element={<SeoLandingPage />} />
          ))}
          <Route path="/profiles" element={<Navigate to="/search" replace />} />
          <Route path="/profiles/:id" element={<PublicProfileDetails />} />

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
        </Suspense>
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
