import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatSalary, timeAgo, safeHref } from './listingsUi.js';

test('formatSalary uses lakh for INR and hides missing salaries', () => {
  assert.equal(formatSalary({ salary_min: 900000, salary_max: 1500000, salary_currency: 'INR', salary_period: 'yearly' }), '₹9 L – ₹15 L /yr');
  assert.equal(formatSalary({ salary_min: 40000, salary_max: 60000, salary_currency: 'USD', salary_period: 'yearly' }), '$40k – $60k /yr');
  assert.equal(formatSalary({ salary_min: 25000000, salary_currency: 'INR' }), '₹2.5 Cr');
  assert.equal(formatSalary({}), '');
  assert.equal(formatSalary(), '');
});

test('timeAgo', () => {
  const now = new Date('2026-12-06T12:00:00Z');
  assert.equal(timeAgo('2026-12-06T08:00:00Z', now), 'today');
  assert.equal(timeAgo('2026-12-05T08:00:00Z', now), 'yesterday');
  assert.equal(timeAgo('2026-12-01T12:00:00Z', now), '5 days ago');
  assert.equal(timeAgo('2026-11-06T12:00:00Z', now), '4 weeks ago');
  assert.equal(timeAgo(null, now), '');
  assert.equal(timeAgo('nope', now), '');
});

test('safeHref only allows web links', () => {
  assert.equal(safeHref('https://jobs.lever.co/a/1'), 'https://jobs.lever.co/a/1');
  assert.equal(safeHref('javascript:alert(1)'), null);
  assert.equal(safeHref(undefined), null);
});
