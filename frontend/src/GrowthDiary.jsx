import { useEffect, useState } from 'react'
import { API_BASE, api } from './api'

export default function GrowthDiary({ plants = [], language = 'en-IN' }) {
  const [plantId, setPlantId] = useState(plants[0]?.id || '')
  const [entries, setEntries] = useState([])
  const [file, setFile] = useState(null)
  const [note, setNote] = useState('')
  const [careActions, setCareActions] = useState('')
  const [message, setMessage] = useState('')
  const tamil = language === 'ta-IN'
  const load = async () => { if (plantId) setEntries(await api(`/plants/${plantId}/growth-diary`)) }
  useEffect(() => { if (!plantId && plants[0]) setPlantId(plants[0].id); else load() }, [plantId, plants])
  async function submit(e) {
    e.preventDefault(); if (!plantId || !file) return setMessage(tamil ? 'செடியையும் படத்தையும் தேர்வு செய்யவும்.' : 'Choose a plant and weekly photo.')
    const form = new FormData(); form.append('file', file); form.append('note', note); form.append('care_actions', careActions)
    const res = await fetch(`${API_BASE}/plants/${plantId}/growth-diary`, { method: 'POST', body: form })
    if (!res.ok) return setMessage((await res.json()).detail || 'Could not save entry.')
    setFile(null); setNote(''); setCareActions(''); setMessage(tamil ? 'வாரப் பதிவு சேமிக்கப்பட்டது.' : 'Weekly entry saved.'); load()
  }
  const latest = entries.slice(0, 2)
  return <section className="page-content"><div className="panel" style={{ maxWidth: 980, margin: '0 auto' }}>
    <h2>{tamil ? 'வளர்ச்சி நாட்குறிப்பு' : 'Growth Diary'}</h2>
    <p className="muted">{tamil ? 'ஒவ்வொரு வாரமும் படம், பராமரிப்பு மற்றும் குறிப்புகளை பதிவு செய்யவும்.' : 'Record a weekly photo, care actions, and observations. The comparison is visual only—not proof of biological growth.'}</p>
    <form onSubmit={submit} className="form-grid">
      <select value={plantId} onChange={e => setPlantId(e.target.value)} aria-label="Plant"><option value="">{tamil ? 'செடியை தேர்வு செய்க' : 'Select plant'}</option>{plants.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
      <input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => setFile(e.target.files?.[0] || null)} aria-label="Weekly plant photo" />
      <textarea value={careActions} onChange={e => setCareActions(e.target.value)} placeholder={tamil ? 'செய்த பராமரிப்பு' : 'Care actions this week'} maxLength={1000} />
      <textarea value={note} onChange={e => setNote(e.target.value)} placeholder={tamil ? 'உங்கள் கவனிப்பு' : 'Your observation or note'} maxLength={1000} />
      <button className="btn btn-primary" type="submit">{tamil ? 'வாரப் பதிவை சேமி' : 'Save weekly entry'}</button>
    </form>{message && <p className="muted">{message}</p>}
    {latest.length === 2 && <div className="panel" style={{ marginTop: 18 }}><h3>{tamil ? 'சமீபத்திய ஒப்பீடு' : 'Latest visual comparison'}</h3><div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 12 }}>{latest.map((e, i) => <div key={e.id}><img src={`${API_BASE}/uploads/${String(e.image_path || '').split(/[\\/]/).pop()}`} alt={`Diary week ${i + 1}`} style={{ width: '100%', maxHeight: 280, objectFit: 'cover', borderRadius: 12 }} /><small>{e.created_at}</small><p>{e.note || 'No note'}</p><p className="muted">{e.care_actions || 'No care actions recorded'}</p></div>)}</div></div>}
    {entries.length > 0 && <div style={{ marginTop: 18 }}><h3>{tamil ? 'பதிவுகள்' : 'Timeline'}</h3>{entries.map(e => <div className="timeline-item" key={e.id}><span className="timeline-dot" /><div><b>{e.created_at}</b><p>{e.note || 'No note'} · {e.care_actions || 'No care actions recorded'}</p></div></div>)}</div>}
  </div></section>
}
