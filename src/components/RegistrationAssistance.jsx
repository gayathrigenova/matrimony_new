import { MessageCircle, UserRoundPlus } from "lucide-react";
import "./RegistrationAssistance.css";

export default function RegistrationAssistance({ variant = "default" }) {
  const isCompact = variant === "compact";
  const isInline = variant === "inline";

  return (
    <aside className={`registration-assistance${isCompact ? " registration-assistance--compact" : ""}${isInline ? " registration-assistance--inline" : ""}`}>
      <span className="registration-assistance-icon" aria-hidden="true">
        <UserRoundPlus size={24} strokeWidth={1.8} />
      </span>
      <div className="registration-assistance-content">
        <strong>Need Help with Registration?</strong>
        {isInline ? (
          <p>
            If you are facing any difficulty in registering, please send your Horoscope and Details to{" "}
            <a href="https://wa.me/917559080005" target="_blank" rel="noreferrer">
              <MessageCircle size={16} aria-hidden="true" />
              +91 75590 80005
            </a>
            . Our team will complete registration for you and share your User ID and Password.
          </p>
        ) : (
          <>
            <p>
              {isCompact
                ? "If you need help registering, send your horoscope and profile details on WhatsApp. Our team can complete your registration and share your User ID and password."
                : "Send your profile details and horoscope to WhatsApp. Our team can assist with registration and provide your User ID and secure password setup instructions."}
            </p>
            <a href="https://wa.me/917559080005" target="_blank" rel="noreferrer">
              <MessageCircle size={18} aria-hidden="true" />
              +91 75590 80005
            </a>
          </>
        )}
      </div>
    </aside>
  );
}
