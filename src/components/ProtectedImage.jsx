import { useEffect, useState } from "react";
import { fetchWithTokenRefresh } from "../api.js";
import WatermarkedProfilePhoto from "./WatermarkedProfilePhoto.jsx";

export default function ProtectedImage({
  src,
  alt,
  className,
  style,
  fallback = null,
  watermark = false,
  watermarkClassName = "",
  watermarkStyle,
}) {
  const [image, setImage] = useState({ src: "", blobUrl: "", failed: false });

  useEffect(() => {
    if (!src) return undefined;
    let objectUrl = "";
    let active = true;
    fetchWithTokenRefresh(src)
      .then((response) => {
        if (!response.ok) throw new Error(`Image unavailable (HTTP ${response.status}).`);
        return response.blob();
      })
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setImage({ src, blobUrl: objectUrl, failed: false });
      })
      .catch(() => {
        if (active) setImage({ src, blobUrl: "", failed: true });
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src]);

  const currentImage = image.src === src ? image : null;
  if (currentImage?.failed) return fallback || <span role="status">Image unavailable</span>;
  if (!currentImage?.blobUrl) return null;
  const imageElement = (
    <img
      src={currentImage.blobUrl}
      alt={alt}
      className={className}
      style={style}
      onError={() => setImage((current) => (
        current.src === src ? { ...current, blobUrl: "", failed: true } : current
      ))}
    />
  );

  return watermark ? (
    <WatermarkedProfilePhoto className={watermarkClassName} style={watermarkStyle}>
      {imageElement}
    </WatermarkedProfilePhoto>
  ) : imageElement;
}
