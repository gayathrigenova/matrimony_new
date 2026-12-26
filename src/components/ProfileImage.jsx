import { useState } from "react";
import DefaultAvatar from "./DefaultAvatar";
import WatermarkedProfilePhoto from "./WatermarkedProfilePhoto";

export default function ProfileImage({
  url,
  gender,
  alt = "Profile photo",
  size = 64,
  className = "",
  imageClassName = "",
  watermarkClassName = "",
}) {
  const [failedUrl, setFailedUrl] = useState(null);
  const hasFailed = url && failedUrl === url;

  if (!url || hasFailed) {
    return <DefaultAvatar className={className} gender={gender} size={size} />;
  }

  return (
    <WatermarkedProfilePhoto className={watermarkClassName}>
      <img
        src={url}
        alt={alt}
        loading="lazy"
        decoding="async"
        className={imageClassName}
        onError={() => setFailedUrl(url)}
      />
    </WatermarkedProfilePhoto>
  );
}
