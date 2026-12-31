import { API_URL, fetchWithTokenRefresh as fetchAuthenticatedRequest } from "../../api.js";
import { BIRTH_STAR_OPTIONS, CASTE_OPTIONS, EDUCATION_LEVEL_OPTIONS } from "../../constants.js";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import ClientLayout from "../../components/ClientLayout";
import ProtectedFileLink from "../../components/ProtectedFileLink";
import ProtectedImage from "../../components/ProtectedImage";
import PhotoManagement from "../../components/PhotoManagement";
import { sanitizeDigits } from "../../utils/numericInput.js";
import "./EditProfile.css";


export default function EditProfile() {
  const navigate = useNavigate();
  const location = useLocation();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState({ type: "", text: "" });
  const [review, setReview] = useState({
    status: "PENDING",
    correction: "",
    rejection: "",
    profilePhotoMissing: false,
    identityDocument: "",
    additionalDocument: "",
    phoneVerified: false,
    emailVerified: false,
  });
  const [horoscope, setHoroscope] = useState({
    uploadedUrl: "",
    pendingUrl: "",
  });
  const [horoscopeBusy, setHoroscopeBusy] = useState(false);

  useEffect(() => {
    if (location.hash !== "#photos" || loading) return;
    const frame = window.requestAnimationFrame(() => {
      document.getElementById("photos")?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [location.hash, loading]);

  const [formData, setFormData] = useState({
    email: "",
    full_name: "",
    gender: "",
    date_of_birth: "",
    caste: "",
    birth_star: "",
    marital_status: "",
    height: "",
    disability: "No",
    address: "",
    city: "",
    district: "",
    state: "Kerala",
    education_level: "",
    education: "",
    highest_education: "",
    occupation_level: "",
    occupation: "",
    company: "",
    income: "",
    work_location: "",
    working_place: "",
    phone: "",
    alternate_phone: "",
    about: "",
    father_name: "",
    father_occupation: "",
    mother_name: "",
    mother_occupation: "",
    brothers: 0,
    married_brothers: 0,
    sisters: 0,
    married_sisters: 0,
    financial_level: "",
    about_family: "",
    place: "",
    house_name: "",
    bus_stop: "",
    post_office: "",
    taluk: "",
    village: "",
    contact_name: "",
    relationship: "",
    country_code: "+91",
    contact_phone: "",
    extra_phone: "",
  });

  const token = localStorage.getItem("access_token");

  useEffect(() => {
    if (!token) {
      navigate("/login");
      return;
    }

    fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/`, {
      method: "GET",
    })
      .then(async (res) => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          if (res.status === 401) {
            localStorage.removeItem("access_token");
            localStorage.removeItem("refresh_token");
            localStorage.removeItem("user");
            window.dispatchEvent(new Event("auth-change"));
            navigate("/login");
            return;
          }
          if (res.status === 404) {
            setMessage({
              type: "info",
              text: "No saved profile was found. Complete these details and click Save Changes to create your profile for this account.",
            });
            return null;
          }
          throw new Error(data.detail || "Failed to fetch profile");
        }
        return data;
      })
      .then((data) => {
        if (!data) return;
        setReview({
          status: data.status || "PENDING",
          correction: data.correction_reason || "",
          rejection: data.rejection_reason || "",
          profilePhotoMissing: Boolean(data.profile_photo_missing),
          identityDocument: data.pending_identity_document_url || data.identity_document_url || "",
          additionalDocument: data.pending_additional_document_url || data.additional_document_url || "",
          phoneVerified: Boolean(data.phone_verified),
          emailVerified: Boolean(data.email_verified),
        });
        setHoroscope({
          uploadedUrl: data.horoscope_file_url || "",
          pendingUrl: data.pending_horoscope_file_url || "",
        });
        setFormData((current) => ({
          ...current,
          email: data.email || "",
          full_name: data.full_name || "",
          gender: data.gender || "",
          date_of_birth: data.date_of_birth || "",
          caste: data.caste || "",
          birth_star: data.birth_star || "",
          marital_status: data.marital_status || "",
          height: data.height || "",
          disability: data.disability || "No",
          address: data.address || "",
          city: data.city || "",
          district: data.district || "",
          state: data.state || "Kerala",
          education_level: data.education_level || "",
          education: data.education || "",
          highest_education: data.highest_education || "",
          occupation_level: data.occupation_level || "",
          occupation: data.occupation || "",
          company: data.company || "",
          income: data.income || "",
          work_location: data.work_location || "",
          working_place: data.working_place || "",
          phone: data.phone || "",
          alternate_phone: data.alternate_phone || "",
          about: data.about || "",
          father_name: data.father_name || "",
          father_occupation: data.father_occupation || "",
          mother_name: data.mother_name || "",
          mother_occupation: data.mother_occupation || "",
          brothers: data.brothers ?? 0,
          married_brothers: data.married_brothers ?? 0,
          sisters: data.sisters ?? 0,
          married_sisters: data.married_sisters ?? 0,
          financial_level: data.financial_level || "",
          about_family: data.about_family || "",
          place: data.place || "",
          house_name: data.house_name || "",
          bus_stop: data.bus_stop || "",
          post_office: data.post_office || "",
          taluk: data.taluk || "",
          village: data.village || "",
          contact_name: data.contact_name || "",
          relationship: data.relationship || "",
          country_code: data.country_code || "+91",
          contact_phone: data.contact_phone || "",
          extra_phone: data.extra_phone || "",
          ...Object.fromEntries(Object.entries(data.pending_data || {}).filter(([key]) => key in current)),
        }));
      })
      .catch((err) => {
        setMessage({ type: "error", text: err.message || "Error loading profile data." });
      })
      .finally(() => {
        setLoading(false);
      });
  }, [token, navigate]);

  const handleHoroscopeUpload = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    if (!/\.(pdf|jpe?g|png)$/i.test(file.name)) {
      setMessage({ type: "error", text: "Choose a PDF, JPG, JPEG, or PNG horoscope file." });
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setMessage({ type: "error", text: "The horoscope file must be 5 MB or smaller." });
      return;
    }

    const formData = new FormData();
    formData.append("horoscope_file", file);
    setHoroscopeBusy(true);
    setMessage({ type: "", text: "" });
    try {
      const response = await fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/horoscope/`, {
        method: "POST",
        body: formData,
      });
      const data = await readApiResponse(response);
      if (data?.nonJsonResponse || !response.ok) {
        throw new Error(getApiErrorMessage(data, response.status));
      }
      setHoroscope((current) => ({
        uploadedUrl: data.horoscope_file_url || current.uploadedUrl,
        pendingUrl: "",
      }));
      setMessage({ type: "success", text: "Horoscope uploaded successfully." });
    } catch (error) {
      setMessage({ type: "error", text: error.message || "Unable to upload the horoscope file." });
    } finally {
      setHoroscopeBusy(false);
    }
  };

  const handleHoroscopeDelete = async () => {
    if (!window.confirm("Delete this horoscope file?")) return;

    setHoroscopeBusy(true);
    setMessage({ type: "", text: "" });
    try {
      const response = await fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/horoscope/`, {
        method: "DELETE",
      });
      const data = await readApiResponse(response);
      if (data?.nonJsonResponse || !response.ok) {
        throw new Error(getApiErrorMessage(data, response.status));
      }
      setHoroscope({ uploadedUrl: "", pendingUrl: "" });
      setMessage({ type: "success", text: "Horoscope deletion was submitted for admin review." });
    } catch (error) {
      setMessage({ type: "error", text: error.message || "Unable to delete the horoscope file." });
    } finally {
      setHoroscopeBusy(false);
    }
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    const numericFields = new Set([
      "alternate_phone",
      "contact_phone",
      "brothers",
      "married_brothers",
      "sisters",
      "married_sisters",
    ]);
    if (numericFields.has(name)) {
      setFormData((prev) => ({
        ...prev,
        [name]: sanitizeDigits(value, name.includes("phone") ? 10 : 2),
      }));
      setMessage({ type: "", text: "" });
      return;
    }
    if (name === "about" || name === "about_family") {
      const words = value.trim().split(/\s+/).filter(Boolean);
      if (/[0-9]/.test(value)) {
        setMessage({
          type: "error",
          text: "Numbers are not allowed in this field. Please enter text only.",
        });
        return;
      }
      if (words.length > 150) return;
      setMessage({ type: "", text: "" });
    }
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (formData.alternate_phone && !/^[0-9]{10}$/.test(formData.alternate_phone)) {
      setMessage({ type: "error", text: "Alternate Phone must contain exactly 10 digits." });
      return;
    }
    if (formData.contact_phone && !/^[0-9]{10}$/.test(formData.contact_phone)) {
      setMessage({ type: "error", text: "Contact Person Phone must contain exactly 10 digits." });
      return;
    }
    if (/[0-9]/.test(formData.about) || /[0-9]/.test(formData.about_family)) {
      setMessage({
        type: "error",
        text: "Numbers are not allowed in this field. Please enter text only.",
      });
      return;
    }
    setSaving(true);
    setMessage({ type: "", text: "" });

    const payload = new FormData();
    Object.entries(formData).forEach(([key, value]) => {
      if (key !== "phone" && key !== "email") payload.append(key, value);
    });
    try {
      const response = await fetchWithTokenRefresh(`${API_URL}/registrations/my-profile/`, {
        method: "PATCH",
        headers: {},
        body: payload,
      });
      const result = await readApiResponse(response);
      if (result?.nonJsonResponse) {
        throw new Error(getApiErrorMessage(result, response.status));
      }
      if (!response.ok) {
        if (response.status === 401) {
          throw new Error("Your login session has expired. Please sign in again, then upload the image once more.");
        }
        throw new Error(getApiErrorMessage(result, response.status));
      }
      navigate("/profile?view=1", {
        state: {
          success: result?.profile_change_status === "PENDING_REVIEW"
            ? "Your profile changes were submitted for admin review. Previously approved information remains active until approval."
            : "No profile changes were detected.",
        },
      });
    } catch (err) {
      setMessage({ type: "error", text: err.message || "Failed to update profile." });
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <ClientLayout>
        <div className="dashboard-loading">
          <div className="loading-spinner"></div>
          <p>Loading profile form...</p>
        </div>
      </ClientLayout>
    );
  }

  return (
    <ClientLayout>
      <div className="edit-profile-container">
        <div className="edit-profile-header">
          <div>
            <h1>Edit Profile</h1>
            <p>Update your personal, educational, family and contact information.</p>
          </div>
          <button className="btn-cancel" type="button" onClick={() => navigate("/profile?view=1")}>
            View Profile
          </button>
        </div>

        <div className="workflow-notice">
          ℹ️ <strong>Admin Verification Rule:</strong> Profile edits and uploaded files are submitted for admin review. Your previously approved information remains active until the changes are approved.
        </div>

        <div className="workflow-notice" role="status">
          Verification status: <strong>{review.status.replaceAll("_", " ")}</strong>
          {review.correction && <p>Correction requested: {review.correction}</p>}
          {review.rejection && <p>Admin decision: {review.rejection}</p>}
        </div>

        {review.profilePhotoMissing && (
          <div className="alert-message error" role="alert">
            Your saved profile photo is missing from storage. Upload it again in Photo 1. Admin review cannot continue until the replacement photo is available.
          </div>
        )}

        {message.text && (
          <div className={`alert-message ${message.type}`}>
            {message.text}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="edit-form-card" id="photos">
            <h3 className="edit-form-title">Profile photo and documents</h3>
            <div className="details-grid">
              {review.identityDocument && <p>Identity document saved: <ProtectedFileLink href={review.identityDocument}>View document</ProtectedFileLink></p>}
              {review.additionalDocument && <p>Additional document saved: <ProtectedFileLink href={review.additionalDocument}>View document</ProtectedFileLink></p>}
            </div>
            <PhotoManagement gender={formData.gender} />
          </div>
          <div className="edit-horoscope-card">
            <div className="horoscope-card-content">
              <div className="horoscope-card-visual" aria-label="Horoscope document">
                {horoscope.pendingUrl || horoscope.uploadedUrl ? (
                  <ProtectedImage
                    src={horoscope.pendingUrl || horoscope.uploadedUrl}
                    alt="Uploaded horoscope"
                    className="horoscope-card-preview"
                    fallback={<span className="horoscope-card-symbol" aria-hidden="true">♈</span>}
                  />
                ) : (
                  <span className="horoscope-card-symbol" aria-hidden="true">♈</span>
                )}
              </div>
              <div className="horoscope-card-details">
                <h3 className="horoscope-card-title">Horoscope</h3>
                <div className="horoscope-card-meta">
                  <span className={`horoscope-card-status ${horoscope.pendingUrl ? "under-review" : horoscope.uploadedUrl ? "uploaded" : "empty"}`}>
                    {horoscope.pendingUrl ? "Pending Admin Review" : horoscope.uploadedUrl ? "Uploaded" : "Not Uploaded"}
                  </span>
                  <span className="horoscope-card-format">PDF / JPG / PNG · Max 5 MB</span>
                </div>
                <div className="horoscope-card-actions">
                  <label className={`horoscope-card-button ${horoscopeBusy ? "disabled" : ""}`}>
                    {horoscope.pendingUrl || horoscope.uploadedUrl ? "Replace Horoscope" : "Upload Horoscope"}
                    <input
                      type="file"
                      accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                      hidden
                      onChange={handleHoroscopeUpload}
                      disabled={horoscopeBusy}
                    />
                  </label>
                  {(horoscope.pendingUrl || horoscope.uploadedUrl) && (
                    <>
                      <ProtectedFileLink href={horoscope.pendingUrl || horoscope.uploadedUrl}>
                        View Horoscope
                      </ProtectedFileLink>
                      <button
                        type="button"
                        className="horoscope-card-button horoscope-card-delete"
                        onClick={handleHoroscopeDelete}
                        disabled={horoscopeBusy}
                      >
                        Delete Horoscope
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
          {/* PERSONAL INFORMATION */}
          <div className="edit-form-card">
            <h3 className="edit-form-title">👤 Personal Details</h3>
            <div className="form-grid">
              <div className="form-group">
                <label>Full Name *</label>
                <input
                  type="text"
                  name="full_name"
                  value={formData.full_name}
                  onChange={handleChange}
                  required
                />
              </div>

              <div className="form-group">
                <label>Gender *</label>
                <select name="gender" value={formData.gender} onChange={handleChange} required>
                  <option value="">Select Gender</option>
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                </select>
              </div>

              <div className="form-group">
                <label>Date of Birth *</label>
                <input
                  type="date"
                  name="date_of_birth"
                  value={formData.date_of_birth}
                  onChange={handleChange}
                  required
                />
              </div>

              <div className="form-group">
                <label>Caste</label>
                <select
                  name="caste"
                  value={formData.caste}
                  onChange={handleChange}
                >
                  <option value="">Select Caste</option>
                  {CASTE_OPTIONS.map((caste) => (
                    <option key={caste} value={caste}>
                      {caste}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="birth_star">Birth Star</label>
                <select
                  id="birth_star"
                  name="birth_star"
                  value={formData.birth_star}
                  onChange={handleChange}
                >
                  <option value="">Select Birth Star</option>
                  {BIRTH_STAR_OPTIONS.map((star) => (
                    <option key={star} value={star}>{star}</option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label>Marital Status</label>
                <select name="marital_status" value={formData.marital_status} onChange={handleChange}>
                  <option value="">Select Status</option>
                  <option value="Single / Never Married">Single / Never Married</option>
                  <option value="Divorced">Divorced</option>
                  <option value="Widowed">Widowed</option>
                </select>
              </div>

              <div className="form-group">
                <label>Height</label>
                <input
                  type="text"
                  name="height"
                  value={formData.height}
                  onChange={handleChange}
                  placeholder="e.g. 5 ft 8 in / 172 cm"
                />
              </div>

              <div className="form-group">
                <label>Disability</label>
                <select name="disability" value={formData.disability} onChange={handleChange}>
                  <option value="No">No</option>
                  <option value="Yes">Yes</option>
                </select>
              </div>
            </div>
          </div>

          {/* ABOUT ME */}
          <div className="edit-form-card">
            <h3 className="edit-form-title">✍️ About Profile</h3>
            <div className="form-group full-width">
              <label>Write about yourself, interests & expectations</label>
              <textarea
                name="about"
                value={formData.about}
                onChange={handleChange}
                rows={4}
                placeholder="Describe your personality, hobbies, background..."
                aria-invalid={Boolean(message.text?.includes("Numbers are not allowed"))}
              />
            </div>
          </div>

          {/* LOCATION & ADDRESS */}
          <div className="edit-form-card">
            <h3 className="edit-form-title">📍 Location Details</h3>
            <div className="form-grid">
              <div className="form-group">
                <label>City</label>
                <input type="text" name="city" value={formData.city} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>District</label>
                <input type="text" name="district" value={formData.district} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>State</label>
                <input type="text" name="state" value={formData.state} onChange={handleChange} />
              </div>

              <div className="form-group full-width">
                <label>Address</label>
                <input type="text" name="address" value={formData.address} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Native Place</label>
                <input type="text" name="place" value={formData.place} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>House Name</label>
                <input type="text" name="house_name" value={formData.house_name} onChange={handleChange} />
              </div>
            </div>
          </div>

          {/* EDUCATION & CAREER */}
          <div className="edit-form-card">
            <h3 className="edit-form-title">🎓 Education & Occupation</h3>
            <div className="form-grid">
              <div className="form-group">
                <label>Education Level</label>
                <select name="education_level" value={formData.education_level} onChange={handleChange}>
                  <option value="">Select Education Level</option>
                  {formData.education_level && !EDUCATION_LEVEL_OPTIONS.includes(formData.education_level) && (
                    <option value={formData.education_level}>{formData.education_level}</option>
                  )}
                  {EDUCATION_LEVEL_OPTIONS.map((level) => (
                    <option key={level} value={level}>{level}</option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label>Education Course / Degree</label>
                <input type="text" name="education" value={formData.education} onChange={handleChange} placeholder="e.g. B.Tech Computer Science" />
              </div>

              <div className="form-group">
                <label>Occupation</label>
                <input type="text" name="occupation" value={formData.occupation} onChange={handleChange} placeholder="e.g. Software Engineer" />
              </div>

              <div className="form-group">
                <label>Company / Organization</label>
                <input type="text" name="company" value={formData.company} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Annual Income</label>
                <input type="text" name="income" value={formData.income} onChange={handleChange} placeholder="e.g. 6 - 8 Lakhs PA" />
              </div>

              <div className="form-group">
                <label>Work Location</label>
                <input type="text" name="work_location" value={formData.work_location} onChange={handleChange} placeholder="e.g. Kochi / Bangalore" />
              </div>
            </div>
          </div>

          {/* FAMILY DETAILS */}
          <div className="edit-form-card">
            <h3 className="edit-form-title">👨‍👩‍👧‍👦 Family Details</h3>
            <div className="form-grid">
              <div className="form-group">
                <label>Father's Name</label>
                <input type="text" name="father_name" value={formData.father_name} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Father's Occupation</label>
                <input type="text" name="father_occupation" value={formData.father_occupation} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Mother's Name</label>
                <input type="text" name="mother_name" value={formData.mother_name} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Mother's Occupation</label>
                <input type="text" name="mother_occupation" value={formData.mother_occupation} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>No. of Brothers</label>
                <input type="number" inputMode="numeric" min="0" name="brothers" value={formData.brothers} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Married Brothers</label>
                <input type="number" inputMode="numeric" min="0" name="married_brothers" value={formData.married_brothers} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>No. of Sisters</label>
                <input type="number" inputMode="numeric" min="0" name="sisters" value={formData.sisters} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Married Sisters</label>
                <input type="number" inputMode="numeric" min="0" name="married_sisters" value={formData.married_sisters} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Financial Level</label>
                <input type="text" name="financial_level" value={formData.financial_level} onChange={handleChange} placeholder="e.g. Middle Class, Upper Middle Class" />
              </div>
              <div className="form-group full-width">
                <label>About Family</label>
                <textarea
                  name="about_family"
                  value={formData.about_family}
                  onChange={handleChange}
                  rows={4}
                  placeholder="Maximum 150 words"
                  aria-invalid={Boolean(message.text?.includes("Numbers are not allowed"))}
                />
              </div>
            </div>
          </div>

          {/* CONTACT DETAILS */}
          <div className="edit-form-card">
            <h3 className="edit-form-title">📞 Contact Person Information</h3>
            <div className="form-grid">
              <div className="form-group">
                <label>
                  Phone Number
                  {true && (
                    <span className="verified-field-badge" title="Verified phone number">
                      <span aria-hidden="true">✓</span> Verified
                    </span>
                  )}
                </label>
                <input
                  className="verified-readonly-field"
                  type="text"
                  name="phone"
                  value={formData.phone || ""}
                  readOnly
                  aria-readonly="true"
                />
              </div>

              <div className="form-group">
                <label htmlFor="email">
                  Email Address
                  {true && (
                    <span className="verified-field-badge" title="Verified email address">
                      <span aria-hidden="true">✓</span> Verified
                    </span>
                  )}
                </label>
                <input
                  id="email"
                  className="verified-readonly-field"
                  type="email"
                  name="email"
                  value={formData.email || ""}
                  readOnly
                  aria-readonly="true"
                />
              </div>

              <div className="form-group">
                <label>Alternate Phone</label>
                <input type="tel" inputMode="numeric" pattern="[0-9]{10}" maxLength={10} name="alternate_phone" value={formData.alternate_phone} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Contact Person Name</label>
                <input type="text" name="contact_name" value={formData.contact_name} onChange={handleChange} />
              </div>

              <div className="form-group">
                <label>Relationship with Member</label>
                <input type="text" name="relationship" value={formData.relationship} onChange={handleChange} placeholder="e.g. Self, Father, Brother" />
              </div>

              <div className="form-group">
                <label>Contact Person Phone</label>
                <input type="tel" inputMode="numeric" pattern="[0-9]{10}" maxLength={10} name="contact_phone" value={formData.contact_phone} onChange={handleChange} />
              </div>
            </div>

            <div className="edit-form-actions">
              <button
                type="button"
                className="btn-cancel"
                onClick={() => navigate("/profile")}
                disabled={saving}
              >
                Cancel
              </button>
              <button type="submit" className="btn-save" disabled={saving} aria-busy={saving}>
                {saving ? "Saving Changes..." : "Save Changes"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </ClientLayout>
  );
}

async function readApiResponse(response) {
  const responseText = await response.text();
  if (!responseText) return null;

  try {
    return JSON.parse(responseText);
  } catch {
    return { nonJsonResponse: true };
  }
}

async function fetchWithTokenRefresh(url, options) {
  return fetchAuthenticatedRequest(url, options);
}

function getApiErrorMessage(result, status) {
  if (result?.detail) return result.detail;
  if (result?.message) return result.message;
  if (result && typeof result === "object" && !result.nonJsonResponse) {
    const fieldErrors = Object.entries(result)
      .map(([field, errors]) => {
        const messages = Array.isArray(errors) ? errors : [errors];
        const readable = messages
          .map((error) => typeof error === "string" ? error : error?.message)
          .filter(Boolean)
          .join(" ");
        return readable ? `${field.replaceAll("_", " ")}: ${readable}` : "";
      })
      .filter(Boolean);
    if (fieldErrors.length) return fieldErrors.join(" ");
  }
  if (result?.nonJsonResponse) {
    if (status === 413) return "The uploaded file is too large. Choose a smaller image or document and try again.";
    return `The server returned an unexpected response (HTTP ${status}). Your changes may not have been saved; please try again.`;
  }
  return "Failed to update profile.";
}
