import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'

function App() {
  const [docs, setDocs] = useState([])
  const [selected, setSelected] = useState(null)
  const [q, setQ] = useState('')

  const load = async () => {
    const r = await fetch('/api/documents')
    setDocs(await r.json())
  }

  useEffect(() => { load() }, [])

  const upload = async (e) => {
    const file = e.target.files[0]
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    await fetch('/api/upload', { method: 'POST', body: fd })
    load()
  }

  const open = async (id) => {
    const r = await fetch(`/api/documents/${id}`)
    setSelected(await r.json())
  }

  const search = async () => {
    const r = await fetch(`/api/search?q=${encodeURIComponent(q)}`)
    setDocs(await r.json())
  }

  return (
    <div style={{ fontFamily: 'system-ui', maxWidth: 1100, margin: '0 auto', padding: 20 }}>
      <h1>Document Intelligence</h1>
      <p>Upload invoices (PDF, image, XLS, CSV). Extract, validate, review.</p>

      <input type="file" onChange={upload} accept=".pdf,.png,.jpg,.jpeg,.xlsx,.xls,.csv" />

      <div style={{ margin: '20px 0' }}>
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search..." />
        <button onClick={search}>Search</button>
        <button onClick={load}>Refresh</button>
      </div>

      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr><th>ID</th><th>Filename</th><th>Status</th><th>Pages</th></tr>
        </thead>
        <tbody>
          {docs.map(d => (
            <tr key={d.id} onClick={() => open(d.id)} style={{ cursor: 'pointer', borderBottom: '1px solid #ddd' }}>
              <td>{d.id}</td>
              <td>{d.filename}</td>
              <td>{d.status}</td>
              <td>{d.page_count || '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {selected && (
        <div style={{ marginTop: 30, padding: 16, background: '#f7f7f7', borderRadius: 8 }}>
          <h2>{selected.filename} — {selected.status}</h2>
          {selected.error_message && <p style={{ color: 'red' }}>{selected.error_message}</p>}
          <h3>Extracted Data</h3>
          <pre style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(selected.result?.data, null, 2)}</pre>
          <h3>Issues</h3>
          <ul>{(selected.issues || []).map((i, idx) => <li key={idx}>{i.code}: {i.message}</li>)}</ul>
          <h3>Audit Trail</h3>
          <ul>{(selected.audit || []).map((a, idx) => <li key={idx}>{a.field}: {String(a.old)} → {String(a.new)}</li>)}</ul>
        </div>
      )}
    </div>
  )
}

createRoot(document.getElementById('root')).render(<App />)
