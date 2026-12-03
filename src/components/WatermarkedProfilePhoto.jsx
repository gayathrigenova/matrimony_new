import "./WatermarkedProfilePhoto.css";
import kmLogo from "../assets/logo1.png";

export default function WatermarkedProfilePhoto({ children, className = "", style }) {
  return (
    <span className={`watermarked-profile-photo ${className}`} style={style}>
      {children}
      <img
        className="watermarked-profile-photo__logo"
        src={kmLogo}
        alt=""
        aria-hidden="true"
        draggable="false"
      />
    </span>
  );
}
