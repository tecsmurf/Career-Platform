import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { listingsAPI, getErrorMessage } from '../api';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../lib/toast';
import AppNav from '../components/AppNav';
import { Logo, Search, MapPin, Clock, Bookmark, ArrowRight, AlertCircle, Check } from '../components/icons';
import { formatSalary, timeAgo, safeHref, LISTING_SOURCES } from '../lib/listingsUi';
import './apply/apply.css';
import './jobs.css';

const PAGE_SIZE = 20;

function PublicNav() {
  return (
    <nav className="nav">
      <div className="nav__left">
        <Link to="/jobs" className="brand" style={{ textDecoration: 'none', color: 'inherit' }}>
          <span className="brand__mark"><Logo /></span>
          <span className="brand__name">Career<b>Platform</b></span>
        </Link>
      </div>
      <div className="nav__right">
        <Link className="btn btn-ghost" to="/login">Sign in</Link>
        <Link className="btn btn-primary" to="/register">Create free account</Link>
      </div>
    </nav>
  );
}

/** Credit line required by the sources' terms; Adzuna's label must link to Adzuna. */
function SourceCredit({ item }) {
  if (item.source === 'adzuna') {
    return (
      <a className="source-credit source-credit--adzuna" href={item.source_url} target="_blank" rel="noopener noreferrer">
        Jobs by <b>Adzuna</b>
      </a>
    );
  }
  if (item.source === 'jobicy') {
    return <a className="source-credit" href={item.source_url} target="_blank" rel="noopener noreferrer">via Jobicy</a>;
  }
  return <span className="source-credit">From the company’s careers page</span>;
}

function ListingCard({ item, onSave, saving, saved }) {
  const href = safeHref(item.url);
  const salary = formatSalary(item);
  const when = timeAgo(item.posted_at || item.first_seen_at);
  return (
    <article className="listing">
      <div className="listing__main">
        <div className="listing__top">
          <h3 className="listing__title">{item.title}</h3>
          {item.is_new && <span className="chip chip--ok">New</span>}
        </div>
        <div className="listing__co">{item.company}</div>
        <div className="posting-card__meta">
          {item.location && <span className="row"><MapPin /> {item.location}</span>}
          {item.is_remote && <span className="chip chip--sky">Remote</span>}
          {salary && <span className="row listing__salary">{salary}</span>}
          {item.employment_type && <span className="chip">{item.employment_type.replace(/[_-]/g, ' ')}</span>}
          {when && <span className="row"><Clock /> {when}</span>}
        </div>
        {item.summary && <p className="listing__summary">{item.summary}</p>}
        <SourceCredit item={item} />
      </div>
      <div className="listing__actions">
        {href && (
          <a className="btn btn-primary btn-sm" href={href} target="_blank" rel="noopener noreferrer nofollow">
            View &amp; apply <ArrowRight />
          </a>
        )}
        <button className="btn btn-ghost btn-sm" onClick={() => onSave(item)} disabled={saving || saved}>
          {saved ? <><Check /> In tracker</> : saving ? <><span className="spinner" /> Saving…</> : <><Bookmark /> Save to tracker</>}
        </button>
      </div>
    </article>
  );
}

export default function JobsPage() {
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [qInput, setQInput] = useState('');
  const [locInput, setLocInput] = useState('');
  const [q, setQ] = useState('');
  const [loc, setLoc] = useState('');
  const [remote, setRemote] = useState(false);
  const [source, setSource] = useState('');
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [savingId, setSavingId] = useState(null);
  const [savedIds, setSavedIds] = useState(() => new Set());

  useEffect(() => {
    const t = setTimeout(() => { setQ(qInput.trim()); setLoc(locInput.trim()); setPage(1); }, 350);
    return () => clearTimeout(t);
  }, [qInput, locInput]);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = { page, page_size: PAGE_SIZE };
      if (q) params.q = q;
      if (loc) params.location = loc;
      if (remote) params.remote = true;
      if (source) params.source = source;
      const res = await listingsAPI.list(params);
      setData(res.data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not load job openings.'));
    } finally {
      setLoading(false);
    }
  }, [q, loc, remote, source, page]);

  useEffect(() => { load(); }, [load]);

  const save = async (item) => {
    if (!user) {
      toast('Create a free account to save jobs and track your applications.', 'info');
      navigate('/register');
      return;
    }
    setSavingId(item.id);
    try {
      const res = await listingsAPI.save(item.id);
      setSavedIds((s) => new Set(s).add(item.id));
      toast(res.data.already_saved ? 'Already in your tracker.' : 'Saved to your tracker.', 'success');
    } catch (err) {
      toast(getErrorMessage(err, 'Could not save that job.'), 'error');
    } finally {
      setSavingId(null);
    }
  };

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const updated = data?.last_refreshed_at ? timeAgo(data.last_refreshed_at) : '';

  return (
    <div>
      {authLoading ? null : user ? <AppNav /> : <PublicNav />}
      <main className="page jobs-page">
        <header className="page__head">
          <h1>Fresh job openings</h1>
          <p>
            New openings in India and remote roles, added every day from Adzuna, Jobicy and company careers pages.
            You apply on the original posting.
            {updated && <> Last updated {updated}.</>}
          </p>
        </header>

        <div className="jobs-filters">
          <div className="input-wrap">
            <span className="lead-icon"><Search /></span>
            <input className="input" type="search" placeholder="Role, skill or company" value={qInput}
              onChange={(e) => setQInput(e.target.value)} aria-label="Search jobs" maxLength={100} />
          </div>
          <div className="input-wrap">
            <span className="lead-icon"><MapPin /></span>
            <input className="input" type="search" placeholder="City (e.g. Bengaluru)" value={locInput}
              onChange={(e) => setLocInput(e.target.value)} aria-label="Location" maxLength={100} />
          </div>
          <select className="select" value={source} onChange={(e) => { setSource(e.target.value); setPage(1); }} aria-label="Source">
            {LISTING_SOURCES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <button className="pill" aria-pressed={remote} onClick={() => { setRemote((r) => !r); setPage(1); }}>Remote only</button>
        </div>

        {!user && !authLoading && (
          <div className="alert alert-info jobs-cta">
            <Bookmark />
            <span>Track every application in one place: save jobs here, then follow them from applied to offer. <Link to="/register">Create a free account</Link>.</span>
          </div>
        )}

        {loading && !data ? (
          <div className="loader"><span className="spinner" /><span>Loading openings…</span></div>
        ) : error ? (
          <div className="center-state">
            <div className="ic"><AlertCircle /></div>
            <h3>Couldn’t load job openings</h3>
            <p>{error}</p>
            <button className="btn btn-primary" onClick={load}>Retry</button>
          </div>
        ) : data.items.length === 0 ? (
          <div className="center-state">
            <div className="ic"><Search /></div>
            {q || loc || remote || source ? (
              <><h3>Nothing matches</h3><p>Try a different search or remove a filter.</p></>
            ) : (
              <><h3>Openings are on their way</h3><p>{data.refreshing ? 'We’re fetching today’s jobs right now. Check back in a minute.' : 'The first batch of jobs hasn’t been added yet.'}</p></>
            )}
          </div>
        ) : (
          <>
            <p className="jobs-count">{data.total.toLocaleString('en-IN')} openings</p>
            <div className={`listing-list ${loading ? 'is-loading' : ''}`}>
              {data.items.map((item) => (
                <ListingCard key={item.id} item={item} onSave={save}
                  saving={savingId === item.id} saved={savedIds.has(item.id)} />
              ))}
            </div>
            {pages > 1 && (
              <div className="pagination">
                <button className="btn btn-ghost btn-sm" disabled={page <= 1} onClick={() => setPage((x) => x - 1)}>Previous</button>
                <span>Page {page} of {pages}</span>
                <button className="btn btn-ghost btn-sm" disabled={page >= pages} onClick={() => setPage((x) => x + 1)}>Next</button>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
