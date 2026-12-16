import { MessageCircle, UserRoundPlus } from "lucide-react";
import "./RegistrationAssistance.css";

export default function RegistrationAssistance({ variant = "default" }) {
  return (
    <aside className={`registration-assistance${variant === "compact" ? " registration-assistance--compact" : ""}`}>
      <span className="registration-assistance-icon" aria-hidden="true">
        <UserRoundPlus size={24} strokeWidth={1.8} />
      </span>
      <div className="registration-assistance-content">
        <strong>Need Help with Registration?</strong>
        <p>
          Send your profile details and horoscope to WhatsApp. Our team can assist with
          registration and provide your User ID and secure password setup instructions.
        </p>
        <a href="https://wa.me/917559080005" target="_blank" rel="noreferrer">
          <MessageCircle size={18} aria-hidden="true" />
          +91 75590 80005
        </a>
      </div>
    </aside>
  );
}
