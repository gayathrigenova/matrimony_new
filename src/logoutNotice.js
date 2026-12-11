export function showLogoutSuccess(onClose) {
  window.dispatchEvent(new CustomEvent("app-logout-success", {
    detail: { onClose },
  }));
}
