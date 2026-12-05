const configuredApiUrl = import.meta.env.VITE_API_URL?.trim();
const API_ROOT = (configuredApiUrl || "https://keralakkaramatrimony.com")
  .replace(/\/+$/, "")
  .replace(/\/api$/i, "");

export const API_URL = `${API_ROOT}/api`;

export function hasAuthenticatedSession() {
  const token = localStorage.getItem("access_token");
  if (!token) return false;
  try {
    const user = JSON.parse(localStorage.getItem("user") || "null");
    if (!user || typeof user !== "object" || !user.role) return false;
    // Validate JWT expiry client-side to avoid stale sessions
    const parts = token.split(".");
    if (parts.length === 3) {
      const payload = JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")));
      if (payload.exp && payload.exp * 1000 < Date.now()) {
        if (localStorage.getItem("refresh_token")) return true;
        clearAuthentication("/login");
        return false;
      }
    }
    return true;
  } catch {
    return false;
  }
}

export async function readApiResponse(response) {
  try {
    return await response.json();
  } catch {
    return {
      detail: response.status === 404
        ? "The API route was not found (404). Deploy the latest backend version and try again."
        : `The API returned a non-JSON response (HTTP ${response.status}). Please try again later.`,
    };
  }
}

export async function fetchWithTokenRefresh(url, options = {}) {
  const { authRedirect = "/login", ...requestOptions } = options;
  const sendRequest = (token) => fetch(url, {
    ...requestOptions,
    headers: {
      ...requestOptions.headers,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });

  const response = await sendRequest(localStorage.getItem("access_token"));
  if (response.status !== 401) return response;

  const refreshToken = localStorage.getItem("refresh_token");
  if (!refreshToken) {
    clearAuthentication(authRedirect);
    return response;
  }

  try {
    const refreshResponse = await fetch(`${API_URL}/accounts/token/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: refreshToken }),
    });
    const refreshed = await readApiResponse(refreshResponse);
    if (!refreshResponse.ok || !refreshed?.access) {
      // Temporary failures do not make the stored refresh token invalid.
      if (
        refreshResponse.status === 408
        || refreshResponse.status === 429
        || refreshResponse.status >= 500
      ) {
        return refreshResponse;
      }
      clearAuthentication(authRedirect);
      return response;
    }

    localStorage.setItem("access_token", refreshed.access);
    const retriedResponse = await sendRequest(refreshed.access);
    if (retriedResponse.status === 401) {
      clearAuthentication(authRedirect);
    }
    return retriedResponse;
  } catch (error) {
    // Preserve credentials during network failures; only a rejected refresh
    // token should end the session.
    throw error;
  }
}

function clearAuthentication(redirectPath) {
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("user");
  localStorage.removeItem("admin_user");
  window.dispatchEvent(new Event("auth-change"));
  if (window.location.pathname !== redirectPath) {
    window.location.assign(redirectPath);
  }
}
