import { Crown } from "lucide-react";

export default function PremiumBadge() {
  return (
    <span className="premium-member-badge" title="Diamond Premium Member" aria-label="Diamond Premium Member">
      <Crown size={13} strokeWidth={2.5} aria-hidden="true" />
      <span>PM</span>
    </span>
  );
}
