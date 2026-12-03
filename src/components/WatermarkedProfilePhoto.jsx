import "./WatermarkedProfilePhoto.css";

export default function WatermarkedProfilePhoto({ children, className = "", style }) {
  return (
    <span className={`watermarked-profile-photo ${className}`} style={style}>
      {children}
      <span className="watermarked-profile-photo__label" aria-hidden="true">
        Keralakkara Matrimony
      </span>
    </span>
  );
}
