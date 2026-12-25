import { useEffect, useState } from 'react'
import { API_BASE, api, localDateString } from './api'

const panelStyle = { padding: 22, maxWidth: 980, margin: '0 auto' }

function renderInlineMarkdown(line) {
  const parts = String(line).split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g)
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={i}>{part.slice(1, -1)}</em>
    }
    return part
  })
}

function FormattedReply({ text }) {
  const lines = String(text || '').split('\n')
  return (
    <div style={{ display: 'grid', gap: 6, marginTop: 4 }}>
      {lines.map((raw, idx) => {
        const line = raw.trim()
        if (!line) return null
        if (line === '---' || line === '***') {
          return <hr key={idx} style={{ border: 0, borderTop: '1px solid var(--line)', margin: '4px 0' }} />
        }
        if (line.startsWith('### ') || line.startsWith('## ')) {
          return <strong key={idx} style={{ fontSize: 14, marginTop: 4 }}>{renderInlineMarkdown(line.replace(/^#{2,3}\s+/, ''))}</strong>
        }
        if (line.startsWith('* ') || line.startsWith('- ')) {
          return <div key={idx} style={{ paddingLeft: 12 }}>• {renderInlineMarkdown(line.slice(2))}</div>
        }
        return <p key={idx} style={{ margin: 0 }}>{renderInlineMarkdown(line)}</p>
      })}
    </div>
  )
}

export function AIFriend({ analysis, activePlant, scanFile, speakText, language: globalLanguage = 'en-IN' }) {
  const [language, setLanguage] = useState(globalLanguage)
  const [aiStatus, setAiStatus] = useState(null)

  useEffect(() => {
    api('/ai-status').then(setAiStatus).catch(() => setAiStatus({ gemini_configured: false, fallback_ready: true }))
  }, [])
  const [question, setQuestion] = useState('')
  const [photo, setPhoto] = useState(null)
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [copiedIdx, setCopiedIdx] = useState(-1)

  useEffect(() => {
    setLanguage(globalLanguage)
  }, [globalLanguage])

  const suggested = language === 'ta-IN'
    ? [
        'தண்ணீர் எப்போது ஊற்ற வேண்டும்?',
        'மண் மற்றும் பானை அளவு என்ன?',
        'விதை முளைப்பு மற்றும் சூரிய ஒளி?',
        'உரம், கவாத்து மற்றும் நோய் தடுப்பு?',
      ]
    : [
        'How should I water this plant?',
        'What soil mix and pot size are best?',
        'How can I prevent early blight?',
        'Explain sunlight, fertilizer & pruning tips',
      ]

  function copyReply(text, idx) {
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(() => {
        setCopiedIdx(idx)
        setTimeout(() => setCopiedIdx(-1), 1800)
      }).catch(() => {})
    }
  }

  async function send(text = question, usePhoto = photo || scanFile) {
    const value = text.trim()
    if (!value || busy) return
    const next = [...messages, { role: 'user', content: value }]
    setMessages(next)
    setQuestion('')
    setBusy(true)
    setError('')
    setNotice('')
    try {
      let data
      if (usePhoto && (photo || /photo|image|leaf|spot|see|explain this result/i.test(value))) {
        const form = new FormData()
        form.append('file', usePhoto)
        form.append('question', value)
        form.append('language', language)
        if (analysis) form.append('disease_context', JSON.stringify(analysis))
        data = await api('/chat-vision', { method: 'POST', body: form })
      } else {
        data = await api('/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            question: value,
            language,
            disease_context: analysis,
            plant_context: activePlant || null,
            conversation: next.slice(-12)
          })
        })
      }
      setMessages(prev => [...prev, { role: 'assistant', content: data.answer }])
      setNotice(data.notice || (data.vision_used ? 'Multimodal photo analysis included.' : ''))
      if (data.provider_status === 'local_fallback') {
        setAiStatus(prev => ({ ...(prev || {}), gemini_configured: false, provider_status: 'local_fallback' }))
      } else if (data.provider_status === 'gemini_live') {
        setAiStatus(prev => ({ ...(prev || {}), gemini_configured: true, provider_status: 'gemini_live' }))
      }
    } catch (e) {
      setError(e.message || 'Chat service is unavailable.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="page-content">
      <div className="panel" style={panelStyle}>
        <div className="panel-title">
          <div>
            <h3>AI Friend / Smart Plant Doctor</h3>
            <p>Ask plant-care, watering, soil, seed, or disease-prevention questions in English or Tamil.</p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <span className={`ai-provider-pill ${aiStatus?.gemini_configured ? 'live' : 'fallback'}`}>
              {aiStatus?.gemini_configured ? 'Gemini AI Live' : 'Local Fallback Mode'}
            </span>
            <button className="btn btn-outline" onClick={() => setMessages([])}>Clear chat</button>
          </div>
        </div>
        <div className="chat-controls-row">
          <select value={language} onChange={e => setLanguage(e.target.value)} style={{ maxWidth: 220 }}>
            <option value="en-IN">English</option>
            <option value="ta-IN">தமிழ் (Tamil)</option>
          </select>
          <label className="btn btn-outline" style={{ fontSize: 12 }}>
            {photo ? `Photo: ${photo.name}` : scanFile ? `Using scan: ${scanFile.name}` : 'Attach leaf photo (optional)'}
            <input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={e => setPhoto(e.target.files?.[0] || null)} />
          </label>
          {photo && <button type="button" className="text-btn" onClick={() => setPhoto(null)}>Clear photo</button>}
        </div>
        {(activePlant || analysis) && (
          <div className="alert info" style={{ marginBottom: 12 }}>
            {activePlant && <span><b>Plant context:</b> {activePlant.name} ({activePlant.plant_type}){analysis ? ' · ' : ''}</span>}
            {analysis && (
              <span>
                <b>Latest scan ({analysis.result_category || 'AI prediction'}):</b> {analysis.predicted_disease || analysis.status}
                {analysis.confidence != null ? ` (${analysis.confidence}%)` : ''} — preliminary guidance only, not a confirmed diagnosis.
              </span>
            )}
          </div>
        )}
        <div className="chat-window" aria-live="polite">
          {!messages.length && <p className="muted">Start with a suggested question or ask about watering, soil, pot size, germination, sunlight, fertilizer, pruning, or disease prevention.</p>}
          {messages.map((message, index) => (
            <div key={`${message.role}-${index}`} className={`chat-message ${message.role}`}>
              <b>{message.role === 'user' ? 'You' : 'PlantCare AI'}</b>
              {message.role === 'assistant' ? <FormattedReply text={message.content} /> : <p>{message.content}</p>}
              {message.role === 'assistant' && (
                <div style={{ display: 'flex', gap: 12, marginTop: 6 }}>
                  <button type="button" className="text-btn" onClick={() => speakText(message.content, language)}>Speak response</button>
                  <button type="button" className="text-btn" onClick={() => copyReply(message.content, index)}>
                    {copiedIdx === index ? 'Copied' : 'Copy'}
                  </button>
                </div>
              )}
            </div>
          ))}
          {busy && <p className="muted">PlantCare AI is thinking…</p>}
        </div>
        <div className="suggestions">
          {suggested.map(item => (
            <button key={item} type="button" className="symptom-chip" onClick={() => send(item)}>{item}</button>
          ))}
        </div>
        {error && <div className="alert error">{error}</div>}
        {notice && <div className="alert info">{notice}</div>}
        <form className="chat-compose" onSubmit={e => { e.preventDefault(); send() }}>
          <input value={question} onChange={e => setQuestion(e.target.value)} placeholder="Ask PlantCare AI…" maxLength={1500} />
          <button className="btn btn-primary" disabled={busy || !question.trim()}>Send</button>
        </form>
      </div>
    </section>
  )
}

export function CarePlanner({ plants, language = 'en-IN' }) {
  const [tasks, setTasks] = useState([])
  const [form, setForm] = useState({ title: '', category: 'Watering', due_on: localDateString(), recurrence: 'none', plant_id: '', reason: '', notification_opt_in: false })
  const [editingId, setEditingId] = useState(null)
  const [editForm, setEditForm] = useState({ title: '', category: 'Watering', due_on: localDateString() })
  const [filter, setFilter] = useState('all')
  const [error, setError] = useState('')
  const [notifyMsg, setNotifyMsg] = useState('')
  const [undoTask, setUndoTask] = useState(null)
  const [weatherCity, setWeatherCity] = useState('Chennai')
  const [weatherAdvice, setWeatherAdvice] = useState(null)
  const [weatherBusy, setWeatherBusy] = useState(false)
  const [smartInput, setSmartInput] = useState({ plant_id: '', soil_moisture: 'unknown', light_hours: '', weather: 'unknown', create_reminders: false, notification_opt_in: false })
  const [smartAdvice, setSmartAdvice] = useState(null)
  const [smartBusy, setSmartBusy] = useState(false)
  const todayStr = localDateString()
  const tamil = language === 'ta-IN'

  async function fetchWeatherAdvice(e) {
    if (e) e.preventDefault()
    setWeatherBusy(true)
    try {
      const data = await api(`/weather-advice?city=${encodeURIComponent(weatherCity)}&language=${encodeURIComponent(language)}`)
      setWeatherAdvice(data)
    } catch {
      setWeatherAdvice(null)
    } finally {
      setWeatherBusy(false)
    }
  }

  async function generateSmartAdvice(e) {
    e.preventDefault(); setSmartBusy(true); setError('')
    try {
      const data = await api('/care-recommendations', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...smartInput, plant_id: smartInput.plant_id ? Number(smartInput.plant_id) : null, light_hours: smartInput.light_hours === '' ? null : Number(smartInput.light_hours) }),
      })
      setSmartAdvice(data); if (data.created_reminders?.length) load()
    } catch (e) { setError(e.message) } finally { setSmartBusy(false) }
  }

  async function enableReminderAlerts() {
    const summary = overdueCount > 0
      ? `You have ${overdueCount} overdue and ${pendingCount} pending plant care reminder(s).`
      : `You have ${pendingCount} pending plant care reminder(s).`
    if (typeof Notification === 'undefined') {
      setNotifyMsg(`In-app reminder check: ${summary}`)
      return
    }
    try {
      const perm = await Notification.requestPermission()
      if (perm === 'granted') {
        new Notification('PlantCare AI — Care Reminder', { body: summary })
        setNotifyMsg(`Browser alerts enabled! ${summary}`)
      } else {
        setNotifyMsg(`Browser notifications blocked (${perm}). ${summary}`)
      }
    } catch {
      setNotifyMsg(`In-app reminder check: ${summary}`)
    }
  }

  async function load() { try { setTasks(await api('/care-tasks')) } catch (e) { setError(e.message) } }
  useEffect(() => { load() }, [])
  async function add(e) { e.preventDefault(); try { await api('/care-tasks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...form, plant_id: form.plant_id ? Number(form.plant_id) : null }) }); setForm(v => ({ ...v, title: '' })); load() } catch (e) { setError(e.message) } }
  async function toggle(task) { await api(`/care-tasks/${task.id}?completed=${!task.completed}&skipped=false`, { method: 'PATCH' }); load() }
  async function skipTask(task) { await api(`/care-tasks/${task.id}?completed=false&skipped=true`, { method: 'PATCH' }); load() }
  async function snooze(task) { await api(`/care-tasks/${task.id}/snooze`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ days: 1 }) }); load() }
  async function saveEdit(e) {
    e.preventDefault()
    await api(`/care-tasks/${editingId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(editForm),
    })
    setEditingId(null)
    load()
  }
  async function remove(task) {
    if (!window.confirm(`Delete care task "${task.title}"?`)) return
    await api(`/care-tasks/${task.id}`, { method: 'DELETE' })
    setUndoTask(task)
    load()
  }
  async function restoreTask() {
    if (!undoTask) return
    await api('/care-tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: undoTask.title,
        category: undoTask.category,
        due_on: undoTask.due_on,
        recurrence: undoTask.recurrence || 'none',
        plant_id: undoTask.plant_id || null,
      }),
    })
    setUndoTask(null)
    load()
  }

  const overdueCount = tasks.filter(t => !t.completed && !t.skipped && t.due_on < todayStr).length
  const pendingCount = tasks.filter(t => !t.completed && !t.skipped).length
  const completedCount = tasks.filter(t => Boolean(t.completed)).length
  const visibleTasks = tasks.filter(t => {
    if (filter === 'overdue') return !t.completed && !t.skipped && t.due_on < todayStr
    if (filter === 'pending') return !t.completed && !t.skipped
    if (filter === 'skipped') return Boolean(t.skipped) && !t.completed
    if (filter === 'completed') return Boolean(t.completed)
    return true
  })

  return (
    <section className="page-content">
      <div className="stat-grid" style={{ maxWidth: 980, margin: '0 auto 18px' }}>
        <div className="stat-card"><div><span>{tamil ? 'மொத்த பணிகள்' : 'Total reminders'}</span><b>{tasks.length}</b></div></div>
        <div className="stat-card"><div><span>{tamil ? 'நிலுவை' : 'Pending'}</span><b>{pendingCount}</b></div></div>
        <div className="stat-card"><div><span>{tamil ? 'தாமதமானவை' : 'Overdue'}</span><b>{overdueCount}</b></div></div>
        <div className="stat-card"><div><span>{tamil ? 'முடிந்தது' : 'Completed'}</span><b>{completedCount}</b></div></div>
      </div>

      <div className="panel" style={{ ...panelStyle, marginBottom: 18 }}>
        <div className="panel-title">
          <div>
            <h3>{tamil ? 'வானிலை அடிப்படையிலான நீர் & பூஞ்சை ஆலோசகர்' : 'Live Weather-Aware Watering & Fungal Risk Advisor'}</h3>
            <p>{tamil ? 'Open-Meteo நேரடி வானிலை மூலம் நீர்ப்பாசனம் மற்றும் நோய் அபாயத்தைச் சரிபார்க்கவும்.' : 'Uses live Open-Meteo temperature, humidity & rain forecast (or honest offline fallback) to guide watering and blight vigilance.'}</p>
          </div>
          {weatherAdvice && (
            <span className="result-pill">
              {weatherAdvice.source === 'open-meteo-live'
                ? (tamil ? 'நேரடி வானிலை' : `Live · ${weatherAdvice.city}`)
                : (tamil ? 'ஆஃப்லைன்' : 'Offline Fallback')}
            </span>
          )}
        </div>
        <form onSubmit={fetchWeatherAdvice} style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <input
            aria-label="City for weather advice"
            placeholder={tamil ? 'நகரம் (எ.கா. Chennai)' : 'City (e.g. Chennai, Coimbatore)'}
            value={weatherCity}
            onChange={e => setWeatherCity(e.target.value)}
            style={{ flex: '1 1 220px', padding: '9px 12px', borderRadius: 10, border: '1px solid var(--line-strong)', background: 'var(--surface-strong)', color: 'var(--ink)' }}
          />
          <button type="submit" className="btn btn-primary" disabled={weatherBusy}>
            {weatherBusy ? (tamil ? 'சரிபார்க்கிறது...' : 'Checking...') : (tamil ? 'வானிலை ஆலோசனை பெறு' : 'Check Weather & Fungal Risk')}
          </button>
        </form>
        {weatherAdvice && (
          <div style={{ marginTop: 14, display: 'grid', gap: 8, padding: 12, borderRadius: 12, background: 'var(--surface-subtle)', border: '1px solid var(--line)' }}>
            {weatherAdvice.temperature_c !== null && (
              <div className="mono" style={{ fontSize: 12.5, fontWeight: 700 }}>
                {weatherAdvice.city}: {weatherAdvice.temperature_c}°C · {tamil ? 'ஈரப்பதம்' : 'Humidity'} {weatherAdvice.humidity_pct}% · {tamil ? 'மழை வாய்ப்பு' : 'Rain Prob.'} {weatherAdvice.rain_probability_pct ?? 0}% · {tamil ? 'பூஞ்சை அபாயம்' : 'Fungal Risk'}: {weatherAdvice.fungal_risk}
              </div>
            )}
            <div style={{ fontSize: 13 }}><b>{tamil ? 'நீர் வழிகாட்டி:' : 'Watering:'}</b> {weatherAdvice.watering_advice}</div>
            <div style={{ fontSize: 13 }}><b>{tamil ? 'பூஞ்சை கண்காணிப்பு:' : 'Fungal Check:'}</b> {weatherAdvice.fungal_advice}</div>
          </div>
        )}
      </div>

      <div className="panel" style={{ ...panelStyle, marginBottom: 18 }}>
        <div className="panel-title"><div><h3>{tamil ? 'ஸ்மார்ட் செடி பரிசோதனை' : 'Smart Plant Check-in'}</h3><p>{tamil ? 'உங்கள் செடியின் நிலையை உள்ளிட்டு காரணத்துடன் பராமரிப்பு ஆலோசனை பெறுங்கள்.' : 'Enter observed conditions to receive transparent, explainable care suggestions.'}</p></div></div>
        <form className="form-grid" onSubmit={generateSmartAdvice}>
          <label className="field"><span>Plant</span><select value={smartInput.plant_id} onChange={e => setSmartInput({ ...smartInput, plant_id: e.target.value })}><option value="">No plant selected</option>{plants.map(p => <option key={p.id} value={p.id}>{p.name} — {p.plant_type}</option>)}</select></label>
          <label className="field"><span>Soil moisture</span><select value={smartInput.soil_moisture} onChange={e => setSmartInput({ ...smartInput, soil_moisture: e.target.value })}><option value="unknown">Unknown / not measured</option><option value="dry">Dry</option><option value="moist">Moist</option><option value="wet">Wet</option></select></label>
          <label className="field"><span>Light hours</span><input type="number" min="0" max="24" step="0.5" value={smartInput.light_hours} onChange={e => setSmartInput({ ...smartInput, light_hours: e.target.value })} placeholder="Optional, 0–24" /></label>
          <label className="field"><span>Weather observation</span><select value={smartInput.weather} onChange={e => setSmartInput({ ...smartInput, weather: e.target.value })}><option value="unknown">Unknown</option><option value="mild">Mild</option><option value="hot">Hot</option><option value="rainy">Rainy / humid</option></select></label>
          <label className="field" style={{ display: 'flex', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={smartInput.create_reminders} onChange={e => setSmartInput({ ...smartInput, create_reminders: e.target.checked })} />Create today’s reminders</label>
          <label className="field" style={{ display: 'flex', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={smartInput.notification_opt_in} onChange={e => setSmartInput({ ...smartInput, notification_opt_in: e.target.checked })} />Opt in to alerts</label>
          <button className="btn btn-primary" type="submit" disabled={smartBusy}>{smartBusy ? 'Checking…' : 'Generate explainable care advice'}</button>
        </form>
        {smartAdvice && <div style={{ marginTop: 14, display: 'grid', gap: 8 }}>{smartAdvice.recommendations.map((item, index) => <div className="alert info" key={`${item.category}-${index}`}><b>{item.title}</b><br /><span>{item.reason}</span></div>)}<small className="muted">{smartAdvice.disclaimer}</small></div>}
      </div>

      <div className="panel" style={panelStyle}>
        <div className="panel-title">
          <div>
            <h3>{tamil ? 'ஸ்மார்ட் பராமரிப்பு திட்டம் & நினைவூட்டல்கள்' : 'Smart Care Calendar & Reminders'}</h3>
            <p>{tamil ? 'நீங்களே பணிகளைச் சேர்த்து, திருத்தி, முடிக்கலாம்.' : 'Schedules are user-configured and editable; the app never invents exact watering quantities.'}</p>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-outline" onClick={enableReminderAlerts}>
              {tamil ? 'நினைவூட்டல் எச்சரிக்கை' : 'Enable Reminder Alerts'}
            </button>
            {overdueCount > 0 && <span className="result-pill">{overdueCount} {tamil ? 'தாமதம்' : 'overdue'}</span>}
          </div>
        </div>
        {notifyMsg && <div className="alert info" style={{ marginBottom: 12 }}>{notifyMsg}</div>}
        <form className="form-grid" onSubmit={add}>
          <label className="field"><span>{tamil ? 'பணி' : 'Task'}</span><input required aria-label="Care task title" placeholder={tamil ? 'எ.கா. இலைகளைப் பார்' : 'e.g. Inspect lower leaves'} value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label>
          <label className="field"><span>{tamil ? 'வகை' : 'Category'}</span><select aria-label="Task category" value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}><option>Watering</option><option>Fertilizing</option><option>Pruning</option><option>General care</option></select></label>
          <label className="field"><span>{tamil ? 'கடைசி தேதி' : 'Due date'}</span><input aria-label="Due date" type="date" value={form.due_on} onChange={e => setForm({ ...form, due_on: e.target.value })} /></label>
          <label className="field"><span>{tamil ? 'மீண்டும்' : 'Repeat'}</span><select aria-label="Recurrence" value={form.recurrence} onChange={e => setForm({ ...form, recurrence: e.target.value })}><option value="none">One-time</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label>
          <label className="field"><span>{tamil ? 'செடி' : 'Plant'}</span><select aria-label="Plant" value={form.plant_id} onChange={e => setForm({ ...form, plant_id: e.target.value })}><option value="">{tamil ? 'அனைத்து செடிகள்' : 'All plants'}</option>{plants.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <label className="field"><span>{tamil ? 'ஏன்?' : 'Why this reminder?'}</span><input aria-label="Reminder reason" placeholder="e.g. soil was dry" value={form.reason} onChange={e => setForm({ ...form, reason: e.target.value })} /></label>
          <label className="field" style={{ display: 'flex', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={form.notification_opt_in} onChange={e => setForm({ ...form, notification_opt_in: e.target.checked })} />{tamil ? 'அறிவிப்புக்கு ஒப்புதல்' : 'Opt in to alerts'}</label>
          <div style={{ display: 'flex', alignItems: 'end' }}><button className="btn btn-primary" style={{ width: '100%' }}>{tamil ? 'நினைவூட்டல் சேர்' : 'Add reminder'}</button></div>
        </form>
        <div className="symptom-grid" style={{ marginTop: 14 }}>
          {(tamil
            ? [['all', 'அனைத்தும்'], ['pending', 'நிலுவை'], ['overdue', `தாமதம் (${overdueCount})`], ['skipped', 'தவிர்க்கப்பட்டது'], ['completed', 'முடிந்தது']]
            : [['all', 'All'], ['pending', 'Pending'], ['overdue', `Overdue (${overdueCount})`], ['skipped', 'Skipped'], ['completed', 'Completed']]
          ).map(([key, label]) => (
            <button key={key} type="button" className={`symptom-chip ${filter === key ? 'selected' : ''}`} onClick={() => setFilter(key)}>{label}</button>
          ))}
        </div>
        {error && <div className="alert error">{error}</div>}
        {undoTask && <div className="alert info" style={{ marginTop: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}><span>Deleted "{undoTask.title}".</span><button type="button" className="text-btn" onClick={restoreTask}>Undo</button></div>}
        <div className="timeline">
          {visibleTasks.map(task => {
            const isOverdue = !task.completed && !task.skipped && task.due_on < todayStr
            const statusText = task.completed ? 'Completed' : task.skipped ? 'Skipped' : isOverdue ? 'Overdue' : 'Pending'
            return (
              <div className="timeline-item" key={task.id}>
                <span className="timeline-dot" />
                <div style={{ flex: 1 }}>
                  {editingId === task.id ? (
                    <form onSubmit={saveEdit} className="form-grid" style={{ marginBottom: 6 }}>
                      <input required value={editForm.title} onChange={e => setEditForm({ ...editForm, title: e.target.value })} />
                      <input type="date" value={editForm.due_on} onChange={e => setEditForm({ ...editForm, due_on: e.target.value })} />
                      <button className="btn btn-primary" type="submit">Save</button>
                      <button className="btn btn-outline" type="button" onClick={() => setEditingId(null)}>Cancel</button>
                    </form>
                  ) : (
                    <>
                      <b>{task.title}</b>
                      <p>{task.category} · due {task.due_on}{task.recurrence && task.recurrence !== 'none' ? ` · ${task.recurrence}` : ''} · <b>{statusText}</b>{task.notification_opt_in ? ' · alerts on' : ''}</p>
                      {task.reason && <small className="muted">Why: {task.reason}</small>}
                      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                        <button className="text-btn" onClick={() => toggle(task)}>{task.completed ? 'Mark pending' : 'Complete'}</button>
                        {!task.completed && !task.skipped && <button className="text-btn" onClick={() => skipTask(task)}>Skip</button>}
                        {!task.completed && !task.skipped && <button className="text-btn" onClick={() => snooze(task)}>Snooze 1 day</button>}
                        <button className="text-btn" onClick={() => { setEditingId(task.id); setEditForm({ title: task.title, category: task.category, due_on: task.due_on }) }}>Edit</button>
                        <button className="text-btn" onClick={() => remove(task)}>Delete</button>
                      </div>
                    </>
                  )}
                </div>
              </div>
            )
          })}
        </div>
        {!visibleTasks.length && <p className="muted">No reminders match this filter.</p>}
      </div>
    </section>
  )
}
