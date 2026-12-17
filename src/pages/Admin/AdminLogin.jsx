import { API_URL } from "../../api.js";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import "./AdminLogin.css";

export default function AdminLogin() {
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);


const handleSubmit = async (e) => {
  e.preventDefault();
  setLoading(true);
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("user");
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
          username: email,
          password: password,
        }),
      }
    );

    const data = await response.json();

    if (!response.ok) {
      alert(
        data.detail ||
        data.non_field_errors?.[0] ||
        "Invalid email or password"
      );
      return;
    }

    // Admin only
    if (data.user?.role !== "ADMIN") {
      alert("You are not authorized to access the Admin Panel.");
      return;
    }

    // Save JWT
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);

    // Save admin user
    localStorage.setItem(
      "admin_user",
      JSON.stringify(data.user)
    );
    localStorage.setItem("user", JSON.stringify(data.user));
    window.dispatchEvent(new Event("auth-change"));

    alert("Admin login successful!");

    navigate("/admin0005/dashboard");

  } catch (error) {
    console.error("Login Error:", error);
    alert("Unable to connect to backend server.");
  } finally {
    setLoading(false);
  }
};

  return (
    <div className="admin-login-page">

      <div className="admin-login-card">

        <h1>Admin Login</h1>

        <p>Owner / Admin Panel</p>

        <form onSubmit={handleSubmit}>

          <div className="form-group">
            <label>Email</label>

            <input
              type="email"
              style={{ border: "2px solid #000000" }}
              placeholder="Enter admin email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label>Password</label>

            <input
              type="password"
              style={{ border: "2px solid #000000" }}
              placeholder="Enter password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="admin-login-btn"
            disabled={loading}
          >
            {loading ? "Logging in..." : "LOGIN"}
          </button>

        </form>

      </div>

    </div>
  );
}
