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
        ? "The requested API endpoint or resource was not found (404)."
        : `The API returned a non-JSON response (HTTP ${response.status}). Please try again later.`,
    };
  }
}

let inFlightTokenRefresh = null;

function accessTokenNeedsRefresh(token) {
  if (!token) return true;
  const payloadSegment = token.split(".")[1];
  if (!payloadSegment) return false;

  try {
    const base64 = payloadSegment.replace(/-/g, "+").replace(/_/g, "/");
    const paddedBase64 = base64.padEnd(Math.ceil(base64.length / 4) * 4, "=");
    const payload = JSON.parse(atob(paddedBase64));
    return Number.isFinite(payload.exp) && payload.exp * 1000 <= Date.now() + 30_000;
  } catch {
    return false;
  }
}

function refreshAccessToken(refreshToken) {
  if (inFlightTokenRefresh?.refreshToken === refreshToken) {
    return inFlightTokenRefresh.promise;
  }

  const promise = (async () => {
    const response = await fetch(`${API_URL}/accounts/token/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: refreshToken }),
    });
    const data = await readApiResponse(response);

    if (!response.ok || !data?.access) {
      return { response, accessToken: null };
    }

    // Don't let a late response from a previous session replace a newer login.
    if (localStorage.getItem("refresh_token") !== refreshToken) {
      return {
        response,
        accessToken: localStorage.getItem("access_token"),
      };
    }

    localStorage.setItem("access_token", data.access);
    if (data.refresh) localStorage.setItem("refresh_token", data.refresh);
    return { response, accessToken: data.access };
  })();

  const refreshRequest = { refreshToken, promise };
  inFlightTokenRefresh = refreshRequest;
  const clearRefreshRequest = () => {
    if (inFlightTokenRefresh === refreshRequest) inFlightTokenRefresh = null;
  };
  promise.then(clearRefreshRequest, clearRefreshRequest);
  return promise;
}

function isTemporaryRefreshFailure(response) {
  return response.status === 408
    || response.status === 429
    || response.status >= 500;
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

  let accessToken = localStorage.getItem("access_token");
  const savedRefreshToken = localStorage.getItem("refresh_token");

  if (savedRefreshToken && accessTokenNeedsRefresh(accessToken)) {
    const refreshed = await refreshAccessToken(savedRefreshToken);
    if (refreshed.accessToken) {
      accessToken = refreshed.accessToken;
    } else if (isTemporaryRefreshFailure(refreshed.response)) {
      return refreshed.response;
    } else {
      clearAuthentication(authRedirect);
      return refreshed.response;
    }
  }

  const response = await sendRequest(accessToken);
  if (response.status !== 401) return response;

  const refreshToken = localStorage.getItem("refresh_token");
  if (!refreshToken) {
    clearAuthentication(authRedirect);
    return response;
  }

  const refreshed = await refreshAccessToken(refreshToken);
  if (!refreshed.accessToken) {
    if (isTemporaryRefreshFailure(refreshed.response)) {
      return refreshed.response;
    }
    clearAuthentication(authRedirect);
    return response;
  }

  const retriedResponse = await sendRequest(refreshed.accessToken);
  if (retriedResponse.status === 401) clearAuthentication(authRedirect);
  return retriedResponse;
}

export async function logoutCurrentSession() {
  const refreshToken = localStorage.getItem("refresh_token");
  let serverLogoutSucceeded = false;
  let timeoutId;

  const sendLogoutRequest = (accessToken, token) => fetch(`${API_URL}/accounts/logout/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify({ refresh: token }),
  });

  try {
    const requestServerLogout = async () => {
      if (!refreshToken) return false;

      let response = await sendLogoutRequest(
        localStorage.getItem("access_token"),
        refreshToken,
      );

      if (response.status === 401) {
        const refreshed = await refreshAccessToken(refreshToken);
        if (refreshed.accessToken) {
          const currentRefreshToken = localStorage.getItem("refresh_token") || refreshToken;
          response = await sendLogoutRequest(
            refreshed.accessToken,
            currentRefreshToken,
          );
        }
      }

      if (!response.ok) console.warn(`Logout API returned HTTP ${response.status}.`);
      return response.ok;
    };

    const timeout = new Promise((resolve) => {
      timeoutId = window.setTimeout(() => resolve(false), 8000);
    });
    serverLogoutSucceeded = await Promise.race([requestServerLogout(), timeout]);
    if (!refreshToken) {
      console.warn("Logout API was not called because no refresh token is stored.");
    } else if (!serverLogoutSucceeded) {
      console.warn("Logout API did not confirm server-side token revocation.");
    }
  } catch (error) {
    console.error("Logout API request failed; clearing local authentication.", error);
  } finally {
    if (timeoutId) window.clearTimeout(timeoutId);
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    localStorage.removeItem("admin_user");
    window.dispatchEvent(new Event("auth-change"));
  }

  return serverLogoutSucceeded;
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
