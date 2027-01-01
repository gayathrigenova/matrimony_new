import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../../api.js";
import "./AdminProfileEdit.css";

const EDITABLE_FIELDS = [
  "full_name", "email", "gender", "date_of_birth", "caste", "birth_star",
  "marital_status", "height", "disability", "address", "city", "district", "state",
  "education_level", "education", "highest_education", "occupation_level", "occupation",
  "company", "income", "work_location", "working_place", "phone", "alternate_phone",
  "phone_country_code", "country_code", "father_name", "father_occupation",
  "mother_name", "mother_occupation", "brothers", "married_brothers", "sisters",
  "married_sisters", "financial_level", "about", "about_family", "place", "house_name",
  "bus_stop", "post_office", "taluk", "village", "contact_name", "relationship",
  "contact_phone", "extra_phone", "profile_photo", "identity_document",
  "additional_document", "horoscope_file",
];

const LABELS = {
  full_name: "Full Name", email: "Email", gender: "Gender", date_of_birth: "Date of Birth",
  caste: "Caste", birth_star: "Birth Star", marital_status: "Marital Status",
  height: "Height", disability: "Disability", address: "Address", city: "City", district: "District",
  state: "State", education_level: "Education Level", education: "Education",
  highest_education: "Highest Education", occupation_level: "Occupation Level", occupation: "Occupation",
  company: "Company", income: "Income", work_location: "Work Location", working_place: "Working Place",
  phone: "Phone", alternate_phone: "Alternate Phone", phone_country_code: "Phone Country Code",
  country_code: "Contact Country Code", father_name: "Father's Name",
  father_occupation: "Father's Occupation", mother_name: "Mother's Name",
  mother_occupation: "Mother's Occupation", brothers: "Brothers",
  married_brothers: "Married Brothers", sisters: "Sisters", married_sisters: "Married Sisters",
  financial_level: "Financial Level", about: "About Me", about_family: "About Family",
  place: "Native Place", house_name: "House Name", bus_stop: "Bus Stop",
  post_office: "Post Office", taluk: "Taluk", village: "Village",
  contact_name: "Contact Person", relationship: "Relationship", contact_phone: "Contact Phone",
  extra_phone: "Additional Phone", profile_photo: "Profile Photo",
  identity_document: "Identity Document", additional_document: "Additional Document",
  horoscope_file: "Horoscope",
};

const TEXTAREA_FIELDS = new Set(["address", "about", "about_family"]);
const FILE_FIELDS = new Set(["profile_photo", "identity_document", "additional_document", "horoscope_file"]);
const NONNEGATIVE_INTEGER_FIELDS = new Set(["brothers", "married_brothers", "sisters", "married_sisters"]);
const SELECT_OPTIONS = {
  caste: ["Thiyya", "Ezhava"],
  birth_star: [
    "Ashwathi", "Bharani", "Karthika", "Rohini", "Makayiram", "Thiruvathira",
    "Punartham", "Pooyam", "Aayilyam", "Makam", "Pooram", "Uthram",
    "Atham", "Chithira", "Chothi", "Vishakham", "Anizham", "Thrikketta", "Moolam",
    "Pooradam", "Uthradam", "Thiruvonam", "Avittam", "Chathayam", "Pooruruttathi",
    "Uthrattathi", "Revathi",
  ],
};

function getSaveError(data, statusCode) {
  if (typeof data?.detail === "string" && data.detail) return data.detail;
  if (typeof data?.message === "string" && data.message) return data.message;

  const fieldErrors = Object.entries(data || {})
    .filter(([key]) => !["code", "non_field_errors"].includes(key))
    .flatMap(([field, errors]) => {
      const messages = Array.isArray(errors) ? errors : [errors];
      return messages
        .filter((item) => typeof item === "string")
        .map((item) => `${LABELS[field] || field}: ${item}`);
    });
  if (Array.isArray(data?.non_field_errors)) fieldErrors.push(...data.non_field_errors);
  return fieldErrors.join(" ") || `Unable to save profile (HTTP ${statusCode}).`;
}

export default function AdminProfileEdit() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [registration, setRegistration] = useState(null);
  const [form, setForm] = useState({});
  const [files, setFiles] = useState({});
  const [history, setHistory] = useState([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const fetchProfile = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${id}/edit/`,
        { headers: { "Content-Type": "application/json" }, authRedirect: "/admin0005/login" },
      );
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(data.detail || "Unable to load profile.");
      const profile = data.registration || {};
      setRegistration(profile);
      setHistory(data.admin_edit_history || []);
      const nextForm = {};
      EDITABLE_FIELDS.forEach((field) => {
        if (!FILE_FIELDS.has(field)) nextForm[field] = profile[field] ?? "";
      });
      setForm(nextForm);
    } catch (err) {
      setError(err.message || "Unable to load profile.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    fetchProfile();
  }, [fetchProfile]);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    setError("");
    try {
      const payload = new FormData();
      Object.entries(form).forEach(([key, value]) => {
        if (value !== null && value !== undefined) {
          payload.append(key, NONNEGATIVE_INTEGER_FIELDS.has(key) && value === "" ? "0" : value);
        }
      });
      Object.entries(files).forEach(([key, file]) => {
        if (file) payload.append(key, file);
      });
      const response = await fetchWithTokenRefresh(
        `${API_URL}/adminpanel/registrations/${id}/edit/`,
        { method: "PATCH", body: payload, authRedirect: "/admin0005/login" },
      );
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(getSaveError(data, response.status));
      setMessage(data.message || "Profile updated successfully.");
      await fetchProfile();
    } catch (err) {
      setError(err.message || "Unable to save profile.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="admin-edit-page"><p>Loading profile...</p></div>;

  return (
    <div className="admin-edit-page">
      <div className="admin-edit-header">
        <div>
          <button type="button" className="admin-edit-back" onClick={() => navigate(-1)}>Back</button>
          <h1>Edit Profile</h1>
          <p>Matrimony ID: <strong>{registration?.matrimony_id || "Not assigned"}</strong></p>
        </div>
      </div>

      {message && <div className="admin-edit-alert success" role="status">{message}</div>}
      {error && <div className="admin-edit-alert error" role="alert">{error}</div>}

      <form className="admin-edit-form" onSubmit={handleSubmit}>
        {["full_name", "email", "gender", "date_of_birth", "caste", "birth_star", "marital_status", "height", "disability"].map((field) => (
          <div className="admin-edit-field" key={field}>
            <label htmlFor={field}>{LABELS[field]}</label>
            {SELECT_OPTIONS[field] ? (
              <select id={field} name={field} value={form[field] ?? ""} onChange={handleChange}>
                <option value="">Select {LABELS[field]}</option>
                {SELECT_OPTIONS[field].map((option) => <option key={option} value={option}>{option}</option>)}
              </select>
            ) : TEXTAREA_FIELDS.has(field) ? (
              <textarea id={field} name={field} value={form[field] ?? ""} onChange={handleChange} />
            ) : (
              <input id={field} name={field} type={field === "date_of_birth" ? "date" : "text"} value={form[field] ?? ""} onChange={handleChange} />
            )}
          </div>
        ))}

        {EDITABLE_FIELDS.filter((field) => ![
          "full_name", "email", "gender", "date_of_birth", "caste", "birth_star",
          "marital_status", "height", "disability", ...FILE_FIELDS,
        ].includes(field)).map((field) => (
          <div className={TEXTAREA_FIELDS.has(field) ? "admin-edit-field admin-edit-wide" : "admin-edit-field"} key={field}>
            <label htmlFor={field}>{LABELS[field]}</label>
            {TEXTAREA_FIELDS.has(field) ? (
              <textarea id={field} name={field} value={form[field] ?? ""} onChange={handleChange} />
            ) : (
              <input
                id={field}
                name={field}
                type={["brothers", "married_brothers", "sisters", "married_sisters", "income"].includes(field) ? "number" : "text"}
                value={form[field] ?? ""}
                onChange={handleChange}
              />
            )}
          </div>
        ))}

        {Array.from(FILE_FIELDS).map((field) => (
          <div className="admin-edit-field" key={field}>
            <label htmlFor={field}>{LABELS[field]}</label>
            {registration?.[`${field}_url`] && <small>Current file is saved</small>}
            <input
              id={field}
              name={field}
              type="file"
              onChange={(event) => setFiles((current) => ({ ...current, [field]: event.target.files?.[0] || null }))}
            />
          </div>
        ))}

        <div className="admin-edit-actions">
          <button type="button" className="admin-edit-cancel" onClick={() => navigate(-1)}>Cancel</button>
          <button type="submit" className="admin-edit-save" disabled={saving}>{saving ? "Saving..." : "Save Changes"}</button>
        </div>
      </form>

      <section className="admin-edit-history">
        <h2>Admin Edit History</h2>
        {history.length === 0 ? (
          <p>No admin profile edits recorded.</p>
        ) : history.map((item) => (
          <article className="admin-edit-history-item" key={item.id}>
            <strong>Admin Updated Profile</strong>
            <div>Admin: {item.admin}</div>
            <div>Date: {new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(item.performed_at))}</div>
            <div>Time: {new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: true }).format(new Date(item.performed_at))} IST</div>
            <div>Updated fields: {item.changed_fields?.length ? item.changed_fields.join(", ") : "No fields changed"}</div>
          </article>
        ))}
      </section>
    </div>
  );
}
