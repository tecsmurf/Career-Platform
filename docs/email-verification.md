# Email Verification & Password Reset

Sign-up and password reset use **6-digit codes sent by email** through **Brevo's HTTPS API**
(`app/services/mailer.py`, `app/services/email_auth.py`) — HTTPS because Render's free tier blocks
outbound SMTP. Password sign-in stays; mailbox (IMAP) credentials remain a separate system.

**Switching it on** (Render → Environment):

| Variable | Value |
|---|---|
| `BREVO_API_KEY` | API key from Brevo → SMTP & API → API keys (never logged or returned) |
| `MAIL_FROM_ADDRESS` | A sender address **verified in your Brevo account**, e.g. `no-reply@yourdomain.com` |
| `MAIL_FROM_NAME` | Optional, default `Career Platform` |
| `CLIENT_IP_HEADER` | Recommended: `CF-Connecting-IP`, so the per-IP limits below are active |

Until both the key and the sender are set (or with `EMAIL_AUTH_ENABLED=false`) everything works as
before: sign-up returns a session immediately and "Forgot password?" is hidden — nothing pretends
to send email. The two new tables (`user_auth_state`, `email_codes`) are created on startup;
no existing table changes.

**How it behaves when on**

- **Sign-up** emails a code and returns no session until the code is entered. If the email can't
  be sent, the account is not created and the user is told so.
- **Existing accounts** verify once, at their next sign-in: a correct password answers
  `403 email_not_verified` and emails a code. Sessions from before the switch end at the next request.
- **Verification ticket.** Codes are entered together with a short-lived signed ticket that is
  only handed out after the password was presented. Someone who registers another person's address
  can't get that person to verify it for them; the real owner takes the address back with
  "Forgot password?", which also counts as verification.
- **Password reset** sets the new password, marks the address verified and **ends every other
  session** (each JWT carries a token version that the reset bumps). Reset codes are bound to the
  reset ticket they were requested with, so a stranger's wrong guesses or new requests can't burn
  or replace the owner's code.
- **Codes:** random, 15 minutes, single use, 3 guesses each; only an HMAC of the code is stored.
  The newest delivered code is the only one accepted.
- **Limits:** one code per minute per account (per reset request for reset codes), 5 per hour and
  10 per day per account and purpose, plus a global `MAIL_DAILY_SEND_LIMIT` (default 250; Brevo's
  free plan allows 300/day). Accounts that signed up but never verified draw from a separate
  `MAIL_DAILY_SIGNUP_LIMIT` share (default 150), so fake sign-ups can't use up the emails that
  verified and pre-existing users need. Per-IP throttles apply when the client IP is known.
- **Honest replies:** forgot-password answers the same for unknown addresses; it differs only when
  an account hit its code limit (429) or the email couldn't be sent (503).

**Known limits.** Someone who knows an address can request reset codes for it until that account's
hourly/daily cap is reached (each request emails the owner), delaying the owner's reset for up to a
day; a CAPTCHA on sign-up and reset would be the next step. Someone with many real mailboxes can
create verified accounts and spend the general share of the daily quota.

---

[← Back to README](../README.md)
