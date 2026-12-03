/* Default profile avatar — shown when no photo is available.
   Renders a light-grey box with a centred SVG person silhouette.
   Props:
     className  – extra CSS class(es) forwarded to the wrapper div
     style      – inline styles forwarded to the wrapper div
     size       – icon size in px (default 64)
*/
export default function DefaultAvatar({ className = "", style, size = 64 }) {
  return (
    <div className={`default-avatar ${className}`} style={style} aria-label="No profile photo" role="img">
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        {/* Head */}
        <circle cx="32" cy="22" r="12" fill="#b0bec5" />
        {/* Body / shoulders */}
        <path
          d="M8 56c0-13.255 10.745-24 24-24s24 10.745 24 24"
          fill="#b0bec5"
        />
      </svg>
    </div>
  );
}
