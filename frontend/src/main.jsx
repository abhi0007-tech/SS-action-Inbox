import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

async function api(path, options) {
  const response = await fetch(`/api${path}`, {
    // Session cookies and the write-protection header apply to every API call.
    ...options, credentials: 'same-origin',
    headers: { ...options?.headers, 'X-Inbox-Request': '1' },
  });
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event('session-expired'));
    }
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status}).`);
  }
  return response.status === 204 ? null : response.json();
}

function TaskCard({ task, onUpdate, onDelete, onView }) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function perform(action) {
    setBusy(true);
    setError('');
    try { await action(); } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  return <article className={`task-card ${task.completed ? 'done' : ''}`}>
    <input className="task-check" type="checkbox" checked={task.completed} disabled={busy}
      aria-label={`Mark ${task.title} ${task.completed ? 'incomplete' : 'complete'}`}
      onChange={() => perform(() => onUpdate(task.id, { completed: !task.completed }))} />
    <div className="task-content">
      {editing ? <form onSubmit={e => {
        e.preventDefault();
        perform(async () => { await onUpdate(task.id, { title, description }); setEditing(false); });
      }}>
        <label>Task title<input autoFocus value={title} onChange={e => setTitle(e.target.value)} required maxLength={300} /></label>
        <label>Details<textarea value={description} onChange={e => setDescription(e.target.value)} maxLength={5000} rows={3} /></label>
        <div className="actions"><button className="primary" disabled={busy || !title.trim()}>Save changes</button>
          <button type="button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button></div>
      </form> : <>
        <h3>{task.title}</h3>
        {task.description && <p className="task-description">{task.description}</p>}
        <div className="task-footer"><span className="task-tag">{task.completed ? 'Completed' : 'From screenshot'}</span>
          <div className="actions">
            <button className="text-button" onClick={() => onView(task.screenshot_id)}>View screenshot</button>
            <button className="text-button" disabled={busy} onClick={() => {
              setTitle(task.title); setDescription(task.description); setEditing(true);
            }}>Edit</button>
            <button className="text-button danger" disabled={busy} onClick={() => perform(() => onDelete(task.id))}>Delete</button>
          </div>
        </div>
      </>}
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  </article>;
}

function Inbox({ user, onLogout }) {
  const [tasks, setTasks] = useState([]);
  const [screenshots, setScreenshots] = useState([]);
  const [filter, setFilter] = useState('open');
  const [uploading, setUploading] = useState(false);
  const [sampleLoading, setSampleLoading] = useState(false);
  const [retryingId, setRetryingId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [dragging, setDragging] = useState(false);
  const [imageId, setImageId] = useState(null);
  const [imageError, setImageError] = useState(false);
  const fileInput = useRef(null);
  const dialog = useRef(null);

  useEffect(() => {
    let disposed = false;
    Promise.all([api('/tasks'), api('/screenshots')]).then(([items, shots]) => {
      if (!disposed) { setTasks(items); setScreenshots(shots); }
    }).catch(e => { if (!disposed) setError(e.message); })
      .finally(() => { if (!disposed) setLoading(false); });
    return () => { disposed = true; };
  }, []);

  const pendingIds = screenshots.filter(s => s.status === 'pending').map(s => s.id).join(',');
  useEffect(() => {
    if (!pendingIds) return;
    let disposed = false;
    let timer;
    async function poll() {
      try {
        const results = await Promise.all(pendingIds.split(',').map(id => api(`/screenshots/${id}`)));
        // Refresh tasks before removing pending IDs so an effect cleanup cannot lose this update.
        const finished = results.some(s => s.status !== 'pending');
        const items = finished ? await api('/tasks') : null;
        if (disposed) return;
        if (items) setTasks(items);
        setScreenshots(current => current.map(s => results.find(result => result.id === s.id) || s));
        if (finished) setNotice('Processing finished. Your inbox is up to date.');
      } catch (e) { if (!disposed) setError(`Status check: ${e.message} Retrying…`); }
      finally { if (!disposed) timer = setTimeout(poll, 1500); }
    }
    timer = setTimeout(poll, 700);
    return () => { disposed = true; clearTimeout(timer); };
  }, [pendingIds]);

  useEffect(() => {
    if (imageId) dialog.current?.showModal();
  }, [imageId]);

  async function upload(file) {
    if (!file || uploading) return;
    setError(''); setNotice('');
    if (!['image/png', 'image/jpeg'].includes(file.type)) { setError('Choose a PNG or JPEG image.'); return; }
    if (file.size > 10 * 1024 * 1024) { setError('Image must be 10 MB or smaller.'); return; }
    setUploading(true);
    try {
      const data = new FormData(); data.append('file', file);
      const shot = await api('/screenshots', { method: 'POST', body: data });
      setScreenshots(current => [shot, ...current]);
      setNotice('Screenshot saved. Extracting your tasks…');
    } catch (e) { setError(e.message); }
    finally { setUploading(false); if (fileInput.current) fileInput.current.value = ''; }
  }

  async function retryScreenshot(id) {
    setRetryingId(id);
    setError('');
    try {
      const shot = await api(`/screenshots/${id}/retry`, { method: 'POST' });
      setScreenshots(current => current.map(s => s.id === id ? shot : s));
      setNotice('Retrying screenshot processing…');
    } catch (e) { setError(e.message); }
    finally { setRetryingId(null); }
  }

  async function trySample() {
    if (uploading || sampleLoading) return;
    setSampleLoading(true);
    setError('');
    try {
      const response = await fetch('/api/sample-screenshot');
      if (!response.ok) throw new Error('The sample image is unavailable. Please try uploading a screenshot.');
      const file = new File([await response.blob()], 'sample-screenshot.png', { type: 'image/png' });
      await upload(file);
    } catch (e) { setError(e.message); }
    finally { setSampleLoading(false); }
  }

  async function updateTask(id, changes) {
    const updated = await api(`/tasks/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes),
    });
    setTasks(current => current.map(t => t.id === id ? updated : t));
  }
  async function deleteTask(id) {
    await api(`/tasks/${id}`, { method: 'DELETE' });
    setTasks(current => current.filter(t => t.id !== id));
  }

  const openCount = tasks.filter(t => !t.completed).length;
  const filtered = tasks.filter(t => filter === 'all' || (filter === 'completed' ? t.completed : !t.completed));

  return <>
    <header className="app-header"><a className="brand" href="/">
      <span className="brand-mark" aria-hidden="true">▣</span> Action Inbox</a>
      <div className="account-actions"><span>{user.username}</span><button onClick={onLogout}>Sign out</button></div></header>
    <main>
      <section className="intro">
        <h1>Your screenshots,<br /><span>ready for action.</span></h1>
        <p>Upload a screenshot, review your tasks, and get things done.</p>
      </section>
      <div className="workspace">
        <aside>
          <section className={`upload-panel ${dragging ? 'dragging' : ''}`}
            onDragOver={e => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={e => { e.preventDefault(); setDragging(false); if (!sampleLoading) upload(e.dataTransfer.files[0]); }}>
            <div className="upload-icon" aria-hidden="true">＋</div>
            <h2>Start with a screenshot</h2><p>Drop an image here. We’ll find<br />the next steps for you.</p>
            <input ref={fileInput} type="file" accept="image/png,image/jpeg" hidden
              onChange={e => upload(e.target.files[0])} />
            <button className="primary upload-button" disabled={uploading || sampleLoading} onClick={() => fileInput.current.click()}>
              {uploading ? 'Uploading…' : 'Choose screenshot'}</button>
            <button className="sample-button" disabled={uploading || sampleLoading} onClick={trySample}>
              {sampleLoading ? 'Loading sample…' : 'Try sample screenshot'}</button>
            <small>PNG or JPEG · Up to 10 MB</small>
          </section>
          <section className="activity"><h2>Recent captures</h2>
            {screenshots.length === 0 && <p className="muted">Your captures will appear here.</p>}
            <ul>{screenshots.slice(0, 8).map(s => <li key={s.id}>
              <div className="capture-row"><span className="capture-name" title={s.filename}>{s.filename}</span>
                <span className={`status ${s.status}`}>{s.status === 'pending' ? 'Processing' : s.status === 'completed' ? 'Ready' : 'Failed'}</span></div>
              {s.status === 'failed' && <><p className="error">We couldn’t process this screenshot. Please try again.</p>
                <button className="text-button" disabled={retryingId !== null}
                  onClick={() => retryScreenshot(s.id)}>{retryingId === s.id ? 'Retrying…' : 'Retry processing'}</button></>}
              {s.status === 'completed' && !tasks.some(t => t.screenshot_id === s.id) && <p className="muted">No tasks in the inbox for this capture.</p>}
            </li>)}</ul>
          </section>
        </aside>
        <section className="inbox" aria-label="Task inbox">
          <div className="inbox-heading"><div><h2>Task inbox <span>{openCount}</span></h2></div>
            {pendingIds && <span className="processing-label">Processing captures…</span>}</div>
          <div className="tabs" aria-label="Filter tasks">
            {['open', 'completed', 'all'].map(value => <button key={value} className={filter === value ? 'active' : ''}
              aria-pressed={filter === value} onClick={() => setFilter(value)}>
              {value === 'open' ? 'To do' : value === 'completed' ? 'Completed' : 'All tasks'}</button>)}
          </div>
          {error && <div className="error banner" role="alert">{error}<button className="text-button" onClick={() => setError('')}>Dismiss</button></div>}
          {notice && <p className="notice" role="status">{notice}</p>}
          {loading ? <div className="empty-state">Loading your inbox…</div> : filtered.length === 0 ?
            <div className="empty-state"><span className="empty-icon" aria-hidden="true">✓</span>
              <h3>{filter === 'completed' ? 'Finished tasks go here' : 'A little clarity starts here'}</h3>
              <p>{filter === 'completed' ? 'Check off a task to see it in this list.' : 'Upload a screenshot to turn scattered notes into actionable tasks.'}</p></div> :
            <div className="task-list">{filtered.map(task => <TaskCard key={task.id} task={task}
              onUpdate={updateTask} onDelete={deleteTask} onView={id => { setImageError(false); setImageId(id); }} />)}</div>}
        </section>
      </div>
    </main>
    <dialog ref={dialog} onClose={() => setImageId(null)} onClick={e => { if (e.target === e.currentTarget) dialog.current.close(); }}>
      <div className="dialog-header"><h2>Source screenshot</h2><button onClick={() => dialog.current.close()} aria-label="Close screenshot">Close</button></div>
      {imageId && (imageError ? <p role="alert" className="error">Could not load the source screenshot.</p> :
        <img src={`/api/screenshots/${imageId}/image`} alt="Original screenshot used to extract this task" onError={() => setImageError(true)} />)}
    </dialog>
  </>;
}

function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [registering, setRegistering] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let disposed = false;
    api('/auth/me').then(value => { if (!disposed) setUser(value); })
      .catch(e => { if (!disposed && e.message !== 'Please sign in to continue.') setError(e.message); })
      .finally(() => { if (!disposed) setChecking(false); });
    const expired = () => { setUser(null); setPassword(''); setError('Your session has expired. Please sign in again.'); };
    window.addEventListener('session-expired', expired);
    return () => { disposed = true; window.removeEventListener('session-expired', expired); };
  }, []);

  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const value = await api(registering ? '/auth/register' : '/auth/login', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      setPassword(''); setUser(value);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }); setUser(null); setPassword(''); setError(''); }
    catch (e) { setError(e.message); }
  }

  if (checking) return <main><p role="status">Loading your account…</p></main>;
  if (user) return <>{error && <p className="error banner" role="alert">{error}</p>}
    <Inbox key={user.id} user={user} onLogout={logout} /></>;
  return <main className="auth-page"><section className="auth-card">
    <a className="brand" href="/">Action Inbox</a>
    <h1>{registering ? 'Create your account' : 'Welcome back'}</h1>
    <p>Keep your screenshots and tasks in your own inbox.</p>
    <form onSubmit={submit}>
      <label>Username<input autoFocus value={username} onChange={e => setUsername(e.target.value)}
        autoComplete="username" required minLength={3} maxLength={40} pattern="[a-zA-Z0-9_.\-]+"
        title="Use 3–40 letters, numbers, dots, underscores, or hyphens." /></label>
      <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)}
        autoComplete={registering ? 'new-password' : 'current-password'} required minLength={12} maxLength={128} /></label>
      {registering && <p className="muted">Use at least 12 characters for your password.</p>}
      {error && <p role="alert" className="error">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? 'Please wait…' : registering ? 'Create account' : 'Sign in'}</button>
    </form>
    <button className="text-button auth-switch" disabled={busy} onClick={() => {
      setRegistering(!registering); setPassword(''); setError('');
    }}>{registering ? 'Already have an account? Sign in' : 'New here? Create an account'}</button>
  </section></main>;
}

createRoot(document.getElementById('root')).render(<App />);
