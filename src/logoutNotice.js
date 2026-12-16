export function showLogoutSuccess(afterLogout) {
  window.dispatchEvent(new CustomEvent("app-logout-success"));
  afterLogout?.();
}
