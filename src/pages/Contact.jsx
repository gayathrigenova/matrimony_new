import { useRef, useState } from 'react';
import './Contact.css';
import { API_URL, readApiResponse } from '../api.js';
import { Headphones, Mail, MapPin, Phone } from 'lucide-react';
import RegistrationAssistance from "../components/RegistrationAssistance";
import { Link } from "react-router-dom";
import { sanitizeDigits } from "../utils/numericInput.js";

export default function Contact() {
  const [formData, setFormData] = useState({ name: '', email: '', phone: '', subject: '', message: '' });
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const submissionInProgress = useRef(false);

  const handleChange = (e) => {
    const value = e.target.name === "phone"
      ? sanitizeDigits(e.target.value, 10)
      : e.target.value;
    setFormData({ ...formData, [e.target.name]: value });
    setSubmitError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submissionInProgress.current) return;
    if (!/^[0-9]{10}$/.test(formData.phone)) {
      setSubmitError("Enter a valid 10-digit mobile number.");
      return;
    }

    submissionInProgress.current = true;
    setSubmitting(true);
    setSubmitError('');
    try {
      const response = await fetch(`${API_URL}/enquiries/contact/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData),
      });
      const result = await readApiResponse(response);
      if (!response.ok) {
        throw new Error(result.detail || 'We could not send your message right now. Please try again.');
      }
      setSubmitted(true);
    } catch {
      setSubmitError('We could not send your message right now. Please try again.');
    } finally {
      submissionInProgress.current = false;
      setSubmitting(false);
    }
  };

  return (
    <>
      <div className="contact-banner">
        <div className="contact-banner-layout">
          <div className="contact-banner-content">
            <span className="contact-banner-icon" aria-hidden="true">
              <Headphones size={34} strokeWidth={1.8} />
            </span>
            <div>
              <h1>Contact Us</h1>
              <p>We're here to help you.</p>
            </div>
          </div>

          <div className="contact-direct-details">
            <a href="tel:+917559080005">
              <span><Phone size={18} aria-hidden="true" /></span>
              +91 75590 80005
            </a>
            <a href="mailto:support@keralakkaramatrimony.com">
              <span><Mail size={18} aria-hidden="true" /></span>
              support@keralakkaramatrimony.com
            </a>
            <p>
              <span><MapPin size={18} aria-hidden="true" /></span>
              Kozhikode, Kerala, India
            </p>
          </div>

          <RegistrationAssistance variant="compact" />
        </div>

        <Link className="contact-register-button" to="/registration">
          Register Now
        </Link>
      </div>

      {/* Contact Form */}
      <div className="contact-main-section">
        <div className="contact-form-card">
          <h2>Send Us a Message</h2>
          <p>Fill out the form and our team will get back to you shortly.</p>

          {submitted ? (
            <div className="contact-success">
              <div className="contact-success-icon">✓</div>
              <h3>Thank You, {formData.name}!</h3>
              <p>Your message has been received. We'll contact you soon.</p>
              <button onClick={() => { setSubmitted(false); setSubmitError(''); setFormData({ name: '', email: '', phone: '', subject: '', message: '' }); }}>
                Send Another Message
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit}>
              <div className="cf-row">
                <div className="cf-group">
                  <label>Full Name</label>
                  <input type="text" name="name" placeholder="Your full name" value={formData.name} onChange={handleChange} required />
                </div>
                <div className="cf-group">
                  <label>Mobile Number</label>
                  <input
                    type="tel"
                    inputMode="numeric"
                    pattern="[0-9]{10}"
                    maxLength={10}
                    name="phone"
                    placeholder="Your mobile number"
                    value={formData.phone}
                    onChange={handleChange}
                    required
                  />
                </div>
              </div>
              <div className="cf-group">
                <label>Email Address</label>
                <input type="email" name="email" placeholder="Your email address" value={formData.email} onChange={handleChange} required />
              </div>
              <div className="cf-group">
                <label>Subject</label>
                <input type="text" name="subject" placeholder="e.g. Membership, Profile Verification" value={formData.subject} onChange={handleChange} required />
              </div>
              <div className="cf-group">
                <label>Message</label>
                <textarea name="message" rows="5" placeholder="Write your message here..." value={formData.message} onChange={handleChange} required />
              </div>
              {submitError && <p className="contact-submit-error" role="alert">{submitError}</p>}
              <button type="submit" className="cf-submit-btn" disabled={submitting}>
                {submitting ? 'Sending...' : 'Send Message →'}
              </button>
            </form>
          )}
        </div>

      </div>

    </>
  );
}
