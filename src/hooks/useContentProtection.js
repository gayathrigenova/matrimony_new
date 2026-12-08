import { useEffect } from "react";

const isEditableTarget = (target) => {
  if (!target) return false;
  const tag = target.tagName?.toLowerCase();
  if (["input", "textarea", "select"].includes(tag)) return true;
  if (target.isContentEditable) return true;
  if (target.closest("input, textarea, select, [contenteditable]")) return true;
  return false;
};

export function useContentProtection({ enabled = true } = {}) {
  useEffect(() => {
    if (!enabled) return;

    const handleContextMenu = (e) => {
      if (!isEditableTarget(e.target)) {
        e.preventDefault();
      }
    };

    const handleCopy = (e) => {
      if (!isEditableTarget(e.target)) {
        e.preventDefault();
      }
    };

    const handleCut = (e) => {
      if (!isEditableTarget(e.target)) {
        e.preventDefault();
      }
    };

    const handleDragStart = (e) => {
      if (!isEditableTarget(e.target)) {
        e.preventDefault();
      }
    };

    const handleSelectStart = (e) => {
      if (!isEditableTarget(e.target)) {
        e.preventDefault();
      }
    };

    const handleKeyDown = (e) => {
      if (isEditableTarget(e.target)) return;

      const isCtrlOrMeta = e.ctrlKey || e.metaKey;
      if (!isCtrlOrMeta) return;

      const blockedKeys = new Set(["c", "x", "a", "u", "s"]);
      if (blockedKeys.has(e.key.toLowerCase())) {
        e.preventDefault();
      }
    };

    document.addEventListener("contextmenu", handleContextMenu, { passive: false });
    document.addEventListener("copy", handleCopy, { passive: false });
    document.addEventListener("cut", handleCut, { passive: false });
    document.addEventListener("dragstart", handleDragStart, { passive: false });
    document.addEventListener("selectstart", handleSelectStart, { passive: false });
    document.addEventListener("keydown", handleKeyDown, { passive: false });

    return () => {
      document.removeEventListener("contextmenu", handleContextMenu);
      document.removeEventListener("copy", handleCopy);
      document.removeEventListener("cut", handleCut);
      document.removeEventListener("dragstart", handleDragStart);
      document.removeEventListener("selectstart", handleSelectStart);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [enabled]);
}