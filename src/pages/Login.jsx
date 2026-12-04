import { API_URL } from "../api.js";
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import "./Login.css";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState(null);

  const handleLogin = async (e) => {
    e.preventDefault();

    setLoading(true);
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("admin_user");

    try {
      const response = await fetch(
        `${API_URL}/accounts/login/`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            username: identifier,
            password: password,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        alert(data.detail || "Invalid email, Matrimony ID, or password");
        return;
      }

      localStorage.setItem("access_token", data.access);
      localStorage.setItem("refresh_token", data.refresh);
      localStorage.setItem("user", JSON.stringify(data.user));
      window.dispatchEvent(new Event("auth-change"));

      const requestedDestination = location.state?.returnTo;
      const clientDestination = typeof requestedDestination === "string"
        && requestedDestination.startsWith("/")
        && !requestedDestination.startsWith("//")
        ? requestedDestination
        : "/dashboard";
      const destination = data.user.role === "CLIENT"
        ? clientDestination
        : data.user.role === "ADMIN"
          ? "/admin/dashboard"
          : data.user.role === "BROKER"
            ? "/broker/dashboard"
            : "/";

      setNotice({ title: "Welcome back!", message: "You’re signed in successfully." });
      window.setTimeout(() => navigate(destination), 1200);
    } catch (error) {
      console.error("Login error:", error);
      alert("Unable to connect to backend server.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      {notice && (
        <div className="login-toast" role="status" aria-live="polite">
          <span className="login-toast-icon" aria-hidden="true">✓</span>
          <span className="login-toast-copy">
            <strong>{notice.title}</strong>
            <span>{notice.message}</span>
          </span>
          <span className="login-toast-progress" aria-hidden="true" />
        </div>
      )}

      {/* Banner */}
      <section className="login-banner">
        <div className="login-banner-overlay">
          <h1>Find Your Perfect Life Partner</h1>

          <p>
            Welcome back! Sign in to continue your search for a meaningful
            relationship.
          </p>
        </div>
      </section>

      {/* Login Card */}
      <div className="login-card">

        <div className="login-header">
          <h2>Welcome Back ❤️</h2>
          <p>Login to your account</p>
        </div>

        <form onSubmit={handleLogin}>

          {/* Login identifier */}
          <div className="login-form-group">
            <label htmlFor="login-identifier">Email Address / Matrimony ID</label>

            <input
              id="login-identifier"
              type="text"
              placeholder="Enter your email or Matrimony ID"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              required
            />
          </div>

          {/* Password */}
          <div className="login-form-group">
            <label htmlFor="login-password">Password</label>

            <input
              id="login-password"
              type="password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          {/* Login Button */}
          <button
            type="submit"
            className="login-submit-btn"
            disabled={loading}
          >
            {loading ? "Logging in..." : "Login"}
          </button>

          {/* Links */}
          <div className="login-links">
            <button
              type="button"
              className="login-forgot-btn"
              onClick={() => navigate('/forgot-password')}
            >
              Forgot Password?
            </button>

            <button
              type="button"
              className="login-create-btn"
              onClick={() => navigate("/registration")}
            >
              Create Account
            </button>
          </div>

        </form>
      </div>
    </div>
  );
}
