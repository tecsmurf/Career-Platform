# Apply Assistant

Job intelligence and tailored applications, built into the platform (Tracker ↔ Apply Assistant in the top bar).

```
Add a posting (https link or pasted text) ─┐            ┌─ follow a company's public board
                                            ▼            ▼   (Greenhouse / Lever / Ashby API)
          SSRF-safe fetch → analysis → injection scan → dedup → fit score → company research
                                            │
                     "Prepare application"  ▼
   tailored resume (re-order only) · cover letter · answers · email to a contact named in the posting
                                            │  every document checked by the fabrication guard
                                            ▼
          Review: edit (new review ID) → Approve (bound to that ID) → copy final → you send it
                                            ▼
                         Mark as sent → tracker job moves to "Applied"
```

- **Nothing is ever sent.** Approving freezes a copy-ready final version; you submit it yourself and mark it sent.
- **No invented facts.** Fit scores and drafts use only your resume and profile. The fabrication guard rejects any
  skill, number, degree, certification, name, link or address in a draft that isn't in your facts. Personal or legal
  questions (work authorization, salary, notice period) are left for you to answer.
- **Approval binding.** Each package has a sha256 of its exact content. Approve sends the ID you reviewed; a mismatch
  is refused (409). Any edit creates a new ID and voids an earlier approval. All transitions are compare-and-set, so a
  double click can't approve twice. Every step is logged in the package history.
- **Contacts** come only from text the employer published, with the quote they came from — addresses are never guessed.
- **Company research** shows verified facts (posting + the employer's homepage title/description) with their source,
  and a separately labelled interpretation.
- **Untrusted content.** Postings and web pages are data. Text that addresses AI tools (and CSS-hidden text) is flagged,
  shown to you, and kept out of AI drafting. Link fetching is https-only, refuses private/reserved networks (checked on
  every redirect), pins the vetted IP while verifying TLS for the host name, and caps size and time.
- **AI is optional.** Without `OPENAI_API_KEY` every feature works with deterministic drafts. With it, the cover letter
  can be polished by the model — accepted only if it passes the guard — within a per-user daily and a global monthly
  budget enforced *before* each call (`APPLY_AI_*` settings). `APPLY_ENABLED=false` turns the whole feature off.

---

[← Back to README](../README.md)
