import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import './Membership.css';
import '../components/CommonPageBanner.css';

const freePlan = {
  key: "free",
  name: "Free Plan",
  price: "\u20b90",
  period: "",
  features: ["Create Profile", "View Matches", "Basic Search"],
  btn: "Free Plan Subscribe",
  featured: false,
};

const planPresentation = {
  gold: { btn: "Subscribe", featured: true, badge: "Most Popular" },
  diamond: { btn: "Subscribe", featured: false, badge: "Premium" },
};

const featureLabels = {
  // unlimited_messaging: "Unlimited Messaging",
  highlight_profile: "Highlight Profile",
  priority_search: "Priority Search",
  dedicated_manager: "Dedicated Relationship Manager",
  top_priority_placement: "Top Priority Placement",
  premium_badge: "Premium Membership Badge",
  horoscope_access: "Horoscope Viewing Access",
};

function getPlanFeatures(plan) {
  const benefits = Array.isArray(plan.benefits) ? [...plan.benefits] : [];
  const normalizedBenefits = benefits.map((benefit) => benefit.toLowerCase());

  Object.entries(plan.features || {}).forEach(([key, enabled]) => {
    if (!enabled || !featureLabels[key]) return;
    const label = featureLabels[key];
    const benefitAlreadyListed = normalizedBenefits.some((benefit) => (
      benefit.includes(label.toLowerCase())
      || label.toLowerCase().includes(benefit)
    ));
    if (!benefitAlreadyListed) benefits.push(label);
  });

  return benefits;
}

function formatDate(isoString) {
  if (!isoString) return "";
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return "";
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export default function Membership() {
  const navigate = useNavigate();
  const [purchaseState, setPurchaseState] = useState({ type: "", message: "" });
  const [purchasing, setPurchasing] = useState(false);
  const [purchasingPlan, setPurchasingPlan] = useState("");
  const [membership, setMembership] = useState(null);
  const [catalogPlans, setCatalogPlans] = useState([]);
  const [plansLoading, setPlansLoading] = useState(true);
  const [plansError, setPlansError] = useState("");
  const isGuest = !localStorage.getItem("access_token");

  const fetchPlanCatalog = useCallback(async () => {
    setPlansLoading(true);
    setPlansError("");
    try {
      const response = await fetch(`${API_URL}/memberships/plans/`, {
        headers: { Accept: "application/json" },
      });
      const data = await readApiResponse(response);
      if (!response.ok) {
        throw new Error(data.detail || "Unable to load membership plans.");
      }
      const nextPlans = Array.isArray(data.plans) ? data.plans : [];
      if (!["gold", "diamond"].every((key) => nextPlans.some((plan) => plan.key === key))) {
        throw new Error("The membership plan response is incomplete.");
      }
      setCatalogPlans(nextPlans);
    } catch (error) {
      setCatalogPlans([]);
      setPlansError(error.message || "Unable to load membership plans.");
    } finally {
      setPlansLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPlanCatalog();
  }, [fetchPlanCatalog]);

  const plans = [
    freePlan,
    ...catalogPlans.map((plan) => ({
      ...plan,
      price: new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: plan.currency,
        maximumFractionDigits: 0,
      }).format(plan.price),
      period: `/${String(plan.duration_label).toLowerCase()}`,
      features: getPlanFeatures(plan),
      ...planPresentation[plan.key],
    })),
  ];

  const fetchMembershipStatus = useCallback(async () => {
    const token = localStorage.getItem("access_token");
    if (!token) return null;
    let role;
    try {
      role = JSON.parse(localStorage.getItem("user") || "null")?.role;
    } catch {
      return null;
    }
    if (role !== "CLIENT") return null;

    const response = await fetchWithTokenRefresh(`${API_URL}/memberships/status/`);
    if (!response.ok) return null;
    const data = await readApiResponse(response);
    return data && typeof data === "object" ? data : null;
  }, []);

  useEffect(() => {
    let active = true;
    fetchMembershipStatus()
      .then((data) => {
        if (active && data) setMembership(data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [fetchMembershipStatus]);

  const handlePlanPurchase = async (plan) => {
    if (!localStorage.getItem("access_token")) {
      navigate("/login", { state: { returnTo: "/membership" } });
      return;
    }

    const planKey = plan.key;
    setPurchasing(true);
    setPurchasingPlan(planKey);
    setPurchaseState({ type: "", message: "" });

    try {
      const orderResponse = await fetchWithTokenRefresh(
        `${API_URL}/memberships/razorpay/orders/`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ plan: planKey }),
        },
      );
      const order = await readApiResponse(orderResponse);
      if (!orderResponse.ok) {
        throw new Error(order.detail || "Unable to start membership checkout.");
      }

      await loadRazorpayCheckout();
      const checkout = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: "Keralakkara Matrimony",
        description: `${plan.name} — ${plan.duration_label} (${plan.contact_limit} contact credits)`,
        order_id: order.order_id,
        prefill: order.prefill || undefined,
        theme: { color: "#00ab5b" },
        handler: async (payment) => {
          try {
            const verifyResponse = await fetchWithTokenRefresh(
              `${API_URL}/memberships/razorpay/verify/`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payment),
              },
            );
            const result = await readApiResponse(verifyResponse);
            if (!verifyResponse.ok) {
              throw new Error(result.detail || "Payment could not be confirmed.");
            }
            if (result.membership) {
              setMembership(result.membership);
              window.dispatchEvent(
                new CustomEvent("membership-change", { detail: result.membership }),
              );
            } else {
              const refreshed = await fetchMembershipStatus().catch(() => null);
              if (refreshed) setMembership(refreshed);
            }
            setPurchaseState({
              type: "success",
              message: `${result.message} ${result.contacts_remaining} Contacts Remaining.`,
            });
          } catch (verificationError) {
            setPurchaseState({
              type: "error",
              message: verificationError.message || "Payment could not be confirmed. Contact support if you were charged.",
            });
          } finally {
            setPurchasing(false);
            setPurchasingPlan("");
          }
        },
        modal: {
          ondismiss: () => { setPurchasing(false); setPurchasingPlan(""); },
        },
      });

      checkout.on("payment.failed", (payment) => {
        setPurchaseState({
          type: "error",
          message: payment.error?.description || "Payment failed. Please try again.",
        });
        setPurchasing(false);
        setPurchasingPlan("");
      });
      checkout.open();
    } catch (purchaseError) {
      setPurchaseState({
        type: "error",
        message: purchaseError.message || "Unable to start membership checkout.",
      });
      setPurchasing(false);
      setPurchasingPlan("");
    }
  };

  const contactsRemaining = membership?.contacts_remaining ?? null;
  const activePlanKey = membership?.has_active_membership ? membership.plan : "free";

  return (
    <>
      {/* Banner */}
      <div className="mem-banner common-page-banner">
        <div className="mem-banner-content">
          <span className="mem-tag">Premium Membership</span>
          <h1>Choose Your Perfect Membership</h1>
          <p>Review membership options and the profile features available with each plan.</p>
        </div>
      </div>

      {/* Plans */}
      <div className="mem-plans-section">
        <h2>Upgrade Your Membership Plan</h2>
        <p className="mem-sub">Unlock direct contact numbers, horoscope access, and priority listing.</p>

        {membership?.has_active_membership ? (
          <section className="mem-active-summary" aria-label="Active membership summary">
            <div className="mem-active-header">
              <div>
                <span className="mem-active-pill">Active Membership</span>
                <h3>{membership.plan_name}</h3>
              </div>
              <button
                type="button"
                className="mem-dashboard-link"
                onClick={() => navigate("/dashboard")}
              >
                Go to Dashboard →
              </button>
            </div>
            <div className="mem-active-metrics">
              <div>
                <span>Status</span>
                <strong>{membership.status}</strong>
              </div>
              <div>
                <span>Expires On</span>
                <strong>{formatDate(membership.expires_at)}</strong>
              </div>
              <div>
                <span>Remaining Contacts</span>
                <strong>
                  {membership.contacts_remaining} / {membership.contact_limit}
                </strong>
              </div>
              <div>
                <span>Horoscope Access</span>
                <strong>{membership.horoscope_access ? "Enabled" : "Not Enabled"}</strong>
              </div>
            </div>
            {Array.isArray(membership.benefits) && membership.benefits.length > 0 ? (
              <ul className="mem-active-benefits">
                {membership.benefits.map((benefit) => (
                  <li key={benefit}>✓ {benefit}</li>
                ))}
              </ul>
            ) : null}
          </section>
        ) : membership?.status === "EXPIRED" ? (
          <p className="mem-expired-notice" role="status">
            Your previous {membership.plan_name} expired on {formatDate(membership.expires_at)}. Choose a plan below to reactivate your benefits.
          </p>
        ) : contactsRemaining !== null ? (
          <p className="mem-credits-pill" role="status">
            Current Balance: <strong>{contactsRemaining}</strong> Contact{contactsRemaining === 1 ? "" : "s"} Remaining
          </p>
        ) : null}

        {purchaseState.message ? (
          <p className={`mem-purchase-message ${purchaseState.type}`} role={purchaseState.type === "error" ? "alert" : "status"}>
            {purchaseState.message}
          </p>
        ) : null}

        {plansLoading && catalogPlans.length === 0 ? (
          <p className="mem-purchase-message" role="status">Loading membership plans...</p>
        ) : null}
        {plansError ? (
          <div className="mem-purchase-message error" role="alert">
            <p>{plansError}</p>
            <button type="button" className="mem-btn-outline" onClick={fetchPlanCatalog}>
              Try Again
            </button>
          </div>
        ) : null}

        <div className="mem-plans-grid">
          {plans.map((plan) => {
            const isCurrentActive = membership?.has_active_membership && activePlanKey === plan.key;
            const isFreeDisabled = !isGuest && plan.key === "free";
            const isBusyThisPlan = purchasing && purchasingPlan === plan.key;

            return (
              <div className={`mem-plan-card ${plan.featured ? 'mem-featured' : ''}`} key={plan.name}>
                {plan.badge && <span className="mem-badge">{plan.badge}</span>}
                <h3>{plan.name}</h3>
                <div className="mem-price">{plan.price}<span>{plan.period}</span></div>
                <ul>
                  {plan.features.map((f) => (
                    <li key={f} className={f.startsWith('✗') ? 'mem-no' : ''}>{f.startsWith('✗') ? f.slice(2) : `✓ ${f}`}</li>
                  ))}
                </ul>
                <button
                  type="button"
                  className={plan.featured ? 'mem-btn-primary' : 'mem-btn-outline'}
                  onClick={
                    isGuest ? () => navigate("/registration")
                    : plan.key === "gold" || plan.key === "diamond"
                      ? () => handlePlanPurchase(plan)
                    : undefined
                  }
                  disabled={isFreeDisabled || isCurrentActive || purchasing}
                >
                  {isGuest
                    ? plan.key === "free"
                      ? "Free Plan Subscribe"
                      : plan.btn
                    : isBusyThisPlan
                    ? "Starting checkout…"
                    : isCurrentActive
                      ? "Active Plan"
                      : plan.key === "free" && membership?.has_active_membership
                        ? "Free Tier"
                        : plan.btn}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
}

function loadRazorpayCheckout() {
  if (window.Razorpay) return Promise.resolve();

  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Unable to load secure payment checkout."));
    document.body.appendChild(script);
  });
}
