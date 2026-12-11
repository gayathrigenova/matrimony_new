import { Check } from "lucide-react";

export default function PremiumBadge() {
  return (
    <span className="premium-member-badge" title="Diamond Premium Member" aria-label="Diamond Premium Member">
      <span className="premium-member-badge__check" aria-hidden="true">
        <Check size={13} strokeWidth={3} />
      </span>
      <span>Premium Member</span>
    </span>
  );
}
