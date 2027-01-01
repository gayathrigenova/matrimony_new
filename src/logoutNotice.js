import { logoutCurrentSession } from "./api.js";

export function showLogoutSuccess(afterLogout) {
  window.dispatchEvent(new CustomEvent("app-logout-success"));
  afterLogout?.();
}

export async function logoutAndNavigate(navigate, destination) {
  const serverLogoutSucceeded = await logoutCurrentSession();
  if (!serverLogoutSucceeded) {
    window.alert("Logout failed on the server. Your local authentication data was cleared.");
    navigate(destination, { replace: true });
    return false;
  }

  showLogoutSuccess(() => navigate(destination, { replace: true }));
  return true;
}
