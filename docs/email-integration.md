# Email Integration

How Career Platform reads your inbox (read-only), detects job-related email and turns it into suggestions you approve.

1. **Connect** (Dashboard → Email intelligence → Connect Gmail / Other IMAP provider).
   Credentials are verified against the real mail server *before* anything is saved, then
   encrypted (Fernet, bound to your account). Your Career Platform login and your mailbox
   credentials are separate systems — mailbox credentials never log you in.
2. **Sync** scans a bounded recent window read-only: nothing is sent, deleted, or marked as read,
   and only job-related emails are kept (other mail is stored as an anonymous dedup key).
3. **Detection** scores each candidate email into application confirmation, interview,
   rejection, offer, recruiter outreach, or job alert, and extracts company, position, salary
   and job link — only values that actually appear in the email. With `OPENAI_API_KEY` set,
   an AI model refines the result; its output is validated the same way.
4. **Review**: each opportunity appears as a suggestion. Edit it, add it to your jobs (or update
   an existing job's status), or ignore it. Nothing changes without your approval.

### Connect Gmail

1. Turn on **2-Step Verification** for your Google account
2. Create an **App Password** at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
3. Make sure **IMAP** is enabled in Gmail settings
4. In the app: **Connect Gmail** → your address + the 16-letter App Password

Your normal Google password is never accepted. Other providers (Fastmail, Zoho, iCloud, Yahoo…)
work via **Other IMAP provider** with their IMAP host and an app-specific password.

---

[← Back to README](../README.md)
