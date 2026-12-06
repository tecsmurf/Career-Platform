// Pure helpers for the public job listings page (unit-tested with node:test).

const SYMBOL = { INR: '₹', USD: '$', GBP: '£', EUR: '€' };
const PERIOD = { yearly: '/yr', year: '/yr', annual: '/yr', monthly: '/mo', month: '/mo', hourly: '/hr', hour: '/hr' };

function compact(n, currency) {
  if (currency === 'INR') {
    if (n >= 10000000) return `${+(n / 10000000).toFixed(1)} Cr`;
    if (n >= 100000) return `${+(n / 100000).toFixed(1)} L`;
  }
  if (n >= 1000000) return `${+(n / 1000000).toFixed(1)}M`;
  if (n >= 1000) return `${Math.round(n / 1000)}k`;
  return String(n);
}

/** "₹9 L – 15 L /yr", or '' when the source stated no salary. */
export function formatSalary({ salary_min: min, salary_max: max, salary_currency: cur, salary_period: period } = {}) {
  if (!min && !max) return '';
  const sym = SYMBOL[cur] ?? (cur ? `${cur} ` : '');
  const per = PERIOD[String(period || '').toLowerCase()] || '';
  const fmt = (n) => `${sym}${compact(n, cur)}`;
  const range = min && max && min !== max ? `${fmt(min)} – ${fmt(max)}` : fmt(min || max);
  return per ? `${range} ${per}` : range;
}

/** "today", "yesterday", "3 days ago", "2 weeks ago"; '' for missing/invalid dates. */
export function timeAgo(iso, now = new Date()) {
  if (!iso) return '';
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return '';
  const days = Math.floor((now - then) / 86400000);
  if (days <= 0) return 'today';
  if (days === 1) return 'yesterday';
  if (days < 14) return `${days} days ago`;
  return `${Math.floor(days / 7)} weeks ago`;
}

/** Only real web links are rendered as "Apply" buttons. */
export function safeHref(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url) ? url : null;
}

export const LISTING_SOURCES = [
  { value: '', label: 'All sources' },
  { value: 'adzuna', label: 'Adzuna' },
  { value: 'jobicy', label: 'Jobicy (remote)' },
  { value: 'lever', label: 'Company boards (Lever)' },
  { value: 'greenhouse', label: 'Company boards (Greenhouse)' },
];
