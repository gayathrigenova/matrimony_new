# Deployment

## SEO and analytics

The Vite build writes the public sitemap and robots file to `dist/`, creates
pre-rendered HTML for the ten community and district landing pages, and checks
their canonical URLs and metadata. The Django app serves those files at
`/sitemap.xml` and `/robots.txt`. The `www.keralakkaramatrimony.com` hostname
redirects permanently to the canonical HTTPS apex domain; Railway's existing
HTTPS redirect remains enabled in production. Attach both the apex domain and
the `www` hostname to the Railway service and wait for Railway to issue TLS for
both names so the `www` redirect can reach the app.

To verify the domain in Google Search Console, set
`VITE_GOOGLE_SITE_VERIFICATION` to the verification token from the property
and rebuild the frontend. Submit
`https://keralakkaramatrimony.com/sitemap.xml` after deployment. No verification
token is committed to the repository.

GA4 is not enabled by default. Before enabling it, configure a
`VITE_GA4_MEASUREMENT_ID` and connect tracking to an explicit analytics consent
choice by setting `localStorage["analytics-consent"]` to `granted` and dispatching
an `analytics-consent-change` event after the visitor opts in. Track page views
using the pathname only; do not send names, phone or
email values, profile IDs, search filters, or query strings as analytics
parameters. No user ID or advertising signals should be configured.

## Railway backend

Deploy the repository root as the Railway service root. Railpack uses Node.js 24
and Python 3.12 to build the Vite frontend, verify that every JS/CSS URL in
`dist/index.html` exists under `dist/assets/`, and collect Django static files.
Railway starts the service only after that build succeeds; the start command
applies migrations and starts Gunicorn. Set:

- `DJANGO_SECRET_KEY`: private production Django key.
- `DJANGO_ALLOWED_HOSTS`: comma separated backend hosts.
- `CORS_ALLOWED_ORIGINS`: comma separated frontend origins.
- `CSRF_TRUSTED_ORIGINS`: comma separated origins including `https://`.
- `MYSQLHOST`, `MYSQLPORT`, `MYSQLDATABASE`, `MYSQLUSER`, `MYSQLPASSWORD`:
  Railway MySQL connection values.
- `RESEND_API_KEY` and `DEFAULT_FROM_EMAIL`: use these for the configured
  django-anymail Resend backend. `DEFAULT_FROM_EMAIL` must be a sender/domain
  verified in Resend. If `RESEND_API_KEY` is absent, the app uses Django's SMTP
  backend; configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`,
  `EMAIL_USE_SSL`, `EMAIL_HOST_USER`, and `EMAIL_HOST_PASSWORD`. For Gmail, use
  `smtp.gmail.com`, port `587`, `EMAIL_USE_TLS=true`,
  `EMAIL_USE_SSL=false`, the full sender address, and a Google App Password.
  `EMAIL_TIMEOUT` sets the SMTP connection timeout (default `10`). Keep
  credentials only in Railway variables.
- `ADMIN_NOTIFICATION_EMAIL`: destination for profile review notices.
- `FRONTEND_URL`: frontend origin used in client emails and password-reset
  links (defaults to `https://keralakkaramatrimony.com`). Set this to the
  production frontend origin. Password-reset links expire after 30 minutes.
  No additional password-reset environment variables are required.
- `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`: Razorpay API credentials for
  creating membership orders and confirming captured payments. Keep the secret
  only in Railway variables.
- `RAZORPAY_WEBHOOK_SECRET`: secret configured for the Razorpay webhook below.
- `OTP_EXPIRY_SECONDS` (default `300`), `OTP_RESEND_COOLDOWN_SECONDS`
  (default `60`), and `OTP_MAX_ATTEMPTS` (default `5`): positive integer OTP
  policy values. `REGISTRATION_COMPLETION_TOKEN_SECONDS` defaults to `1800`
  and sets the bounded time to finish registration after email verification.
- SMS delivery must use a real provider. For Twilio, set
  `SMS_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and
  `TWILIO_FROM_NUMBER`. For a compatible HTTP SMS API, set `SMS_PROVIDER=http`,
  `SMS_API_URL`, and `SMS_API_KEY`; `SMS_API_KEY_HEADER` (default
  `Authorization`), `SMS_API_KEY_PREFIX` (default `Bearer`), `SMS_SENDER_ID`,
  and `SMS_TIMEOUT` are optional provider settings. `SMS_DEFAULT_COUNTRY_CODE`
  defaults to `+91`. If the selected provider's required credentials are
  missing, verification returns a delivery error naming the required variables
  and registration remains blocked. `SMS_PROVIDER=disabled` does not send SMS.
  `MOBILE_OTP_MODE=console` is development-only, writes a code to backend logs,
  and is not SMS delivery.
- Interest SMS notifications are currently disabled. Do not enable them until
  the approved DLT template and delivery workflow are ready.

Keep `DEBUG` false in production. This repository is deployed from its root:
Railway builds and starts `manage.py` and `config.wsgi` from that service root.
For the current Railpack deployment, attach a Railway Volume to the backend
service with mount path `/app/media` (the media directory under the app root).
Railway sets `RAILWAY_VOLUME_MOUNT_PATH` to the mount path actually configured
for the service; Django uses that value as `MEDIA_ROOT`, ahead of any manually
configured `MEDIA_ROOT` fallback.
If the volume mount variable is absent, the WSGI app fails startup instead of
using temporary storage. This prevents uploads from being silently saved to
ephemeral container storage.

In Railway, open the backend service's **Volumes** settings, add a volume, set
its mount path to `/app/media`, and deploy. Confirm the deployment has
`RAILWAY_VOLUME_MOUNT_PATH=/app/media` and that the volume is attached to the
backend service (not the frontend). If the service root or container layout is
customized, use the actual desired persistent directory as the Volume mount
path instead of `/app/media`; Django will use the path Railway provides without
requiring a code change. Do not separately set `MEDIA_ROOT` to a different
directory.

Without a mounted volume, uploaded files can disappear on redeploy. Existing
database FileField names are not changed when media storage is configured.
Files that have already disappeared from ephemeral storage cannot be recovered
from the database and must be uploaded again; any files still available in the
old service should be copied to the volume while that service is accessible.
Public profile images are served under `/media/profiles/`; pending uploads use
authenticated API URLs. The client Edit Profile page reports a missing saved
profile photo and provides the existing upload field for replacing it. Approval
continues to fail until all referenced pending files are present.

The deployment command runs database migrations before startup. Confirm that
`adminpanel.0002_profilechange` and `registrations.0009_unique_registration_phone`
succeed in Railway deployment logs. Before applying the latter to an existing
database, review its duplicate-phone preflight: it stops if normalized duplicate
phone values exist, then converts blank phone values to `NULL` before adding
the unique constraint. Back up the Railway database and review
`python manage.py migrate --plan` before deployment.
The `registrations` app retains `AutoField` IDs to match its migration history;
do not generate a primary-key widening migration unless a deliberate database
migration plan has been reviewed for the existing MySQL tables and foreign keys.

## Frontend

This repository contains the React/Vite app. Set `VITE_API_URL` to the Railway
backend origin without `/api` before building. `src/api.js` appends `/api`.
Build and verify the frontend locally from the repository root:

```powershell
npm ci
npm run build
npm run verify:build
```

The build command also runs the asset verification. In Django, existing
`/assets/...` files are served with their file MIME type; missing asset paths
return a plain-text 404 and are excluded from the React Router fallback.
Redeploy the Railway service after code changes.

### Gold membership contact credits

The Gold plan checkout uses Razorpay. Configure a Razorpay webhook to send the
`payment.captured` event to
`https://<backend-host>/api/memberships/razorpay/webhook/`, and set the matching
webhook secret as `RAZORPAY_WEBHOOK_SECRET`. The backend grants 20 contact
credits only after confirming the payment signature, captured status, amount
(₹1,499), and INR currency. A confirmed order can grant credits only once.

Credits are stored against the member account, decrease once per distinct
profile whose contact details are unlocked, and are not consumed again when a
member revisits that profile. They remain in the account until used; logging out
does not reset them. The frontend loads Razorpay Checkout from Razorpay's
official checkout script.

## Verification

### Membership expiry reminder queue

Run `python manage.py queue_membership_expiry_reminders` once per day from the
existing backend scheduler. The command queues and sends the approved
transactional Genova SMS notifications for verified, paid Gold and Diamond
memberships: the before-expiry notice is scheduled seven days before expiry, and
the expiry notice is sent on the expiry date. A unique membership/event key
prevents duplicate queue records and already accepted messages are not resent.

Set `GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID` to `1777179696774762229` and
`GENOVA_PLAN_EXPIRED_TEMPLATE_ID` to `1777179696784017086` in the production
environment. The existing Genova token/key, API URL, entity ID, transactional
route, and `KRLMTY` header configuration are reused; no additional credentials
or scheduler are needed. Definite provider rejections remain retryable on the
next scheduler run. Ambiguous network outcomes are held for manual review so a
possibly accepted SMS is not sent twice. `DEBUG=True` suppresses delivery, so
production must run with `DEBUG=False` and both template IDs configured.

1. Deploy the backend and confirm migrations and Gunicorn start successfully.
2. Upload profile and gallery images. Refresh the client pages and verify the
   images load from the persistent media volume.
3. Edit a published profile. Confirm the public data remains unchanged and the
   admin dashboard lists the update under review.
4. Approve the update. Confirm the changed profile and images are public and
   the client receives the updated-profile email.
5. Register a new profile, approve it, and publish it. Confirm the initial
   approval email is sent after publication.
6. Try correction and rejection. Confirm the client receives the admin's
   message and rejected changes are not published.
7. Confirm a client cannot open another client's pending file or call admin
   approval endpoints.

SMTP delivery requires valid provider credentials and a verified sender.
Email/SMS OTP delivery failures stop verification and return a delivery error;
registration cannot complete until both channels are verified. Post-registration
and profile-change notifications are sent after the database transaction
commits. Configure SMTP and `ADMIN_NOTIFICATION_EMAIL` so these notifications
reach their recipients; delivery failures are logged without undoing a saved
registration or profile update.

Mobile verification's console mode does not send SMS. It is for local testing
only; production must use a real SMS provider. To enable the development-only
mode in PowerShell, start Django with:

```powershell
$env:MOBILE_OTP_MODE = "console"
python manage.py runserver
```

The development code is logged to the Django console, while only its hash is
stored and the API never returns the code. This mode is not evidence of SMS
delivery and should not be used on a production service. OTPs expire after five
minutes by default.

Set `RESEND_API_KEY` to select django-anymail's Resend backend, and configure
`DEFAULT_FROM_EMAIL` as a sender/domain verified in Resend. Otherwise, the
application defaults to Gmail SMTP (`smtp.gmail.com`, port `587`, TLS enabled,
SSL disabled). For Gmail, set `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` to a
Google App Password, and `DEFAULT_FROM_EMAIL` to the verified sender. Delivery
failures are logged with redacted provider diagnostics; credentials and OTP
values are not returned to the frontend.

The first registration form requests email and mobile codes, verifies each
code, then passes the one-time verification token through the existing
registration steps. OTP hashes are stored in the database; the codes are never
included in API responses. The registration API checks that the token is
unexpired, unused, verified on both channels, and bound to the submitted email
and phone before creating the account. Deploy the existing
`registrations.0011_verificationchallenge` migration together with the backend
code, then rebuild/redeploy the frontend.
The resend endpoint is `/api/registrations/verification/resend/`; it enforces
the configured per-channel cooldown even when a provider delivery fails, and
only replaces the stored OTP after its delivery path completes successfully.
Before production, test email OTP delivery with the Resend or SMTP variables
configured and test mobile OTP delivery with the selected real SMS provider.
