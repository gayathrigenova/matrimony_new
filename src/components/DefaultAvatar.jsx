import maleProfilePlaceholder from "../assets/male.jpg";
import femaleProfilePlaceholder from "../assets/female.png";

export default function DefaultAvatar({ className = "", style, size = 64, gender }) {
  const normalizedGender = typeof gender === "string" ? gender.trim().toLowerCase() : "";
  const silhouette = normalizedGender === "male"
    ? "male"
    : normalizedGender === "female"
      ? "female"
      : "neutral";
  const labels = {
    male: "Male profile placeholder",
    female: "Female profile placeholder",
    neutral: "Profile placeholder",
  };
  const image = silhouette === "male"
    ? maleProfilePlaceholder
    : silhouette === "female"
      ? femaleProfilePlaceholder
      : null;

  return (
    <div
      className={`default-avatar ${className}`}
      style={{
        display: "grid",
        placeItems: "center",
        ...(!className ? { width: size, height: size } : {}),
        ...style,
      }}
      aria-label={labels[silhouette]}
      role="img"
    >
      {image ? (
        <img
          src={image}
          alt=""
          aria-hidden="true"
          style={{
            display: "block",
            width: "80%",
            height: "80%",
            objectFit: "contain",
            objectPosition: "center",
          }}
        />
      ) : (
        <svg
          width={size}
          height={size}
          viewBox="0 0 64 64"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <circle cx="32" cy="32" r="32" fill="#f1f1f1" />
          <circle cx="32" cy="23" r="11" fill="#111" />
          <path
            fill="#111"
            d="M7 64c1-13 11-22 25-22s24 9 25 22H7Z"
          />
        </svg>
      )}
    </div>
  );
}
