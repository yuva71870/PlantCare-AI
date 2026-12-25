import { useEffect, useRef, useState } from 'react'
import { Activity, Camera, Download, FileSpreadsheet, Printer, Sparkles, UploadCloud, Video, VideoOff, X } from 'lucide-react'
import { api } from './api'

function AnalystTrendChart({ frames }) {
  if (!frames?.length) return null
  const width = 560
  const height = 160
  const pad = 28
  const stepX = frames.length > 1 ? (width - pad * 2) / (frames.length - 1) : 0

  const linePath = (getter) =>
    frames
      .map((f, idx) => {
        const val = getter(f)
        if (val == null) return null
        const x = frames.length > 1 ? pad + idx * stepX : width / 2
        const y = height - pad - (Math.min(100, Math.max(0, val)) / 100) * (height - pad * 2)
        return `${x.toFixed(1)},${y.toFixed(1)}`
      })
      .filter(Boolean)
      .map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt}`)
      .join(' ')

  const confPath = linePath(f => f.confidence)
  const greenPath = linePath(f => f.green_ratio)
  const stressPath = linePath(f => f.stressed_ratio)

  return (
    <div className="recovery-chart" style={{ marginTop: 0 }}>
      <div className="recovery-chart-head">
        <b>Cross-Frame Telemetry Trend (%)</b>
        <span className="muted">Confidence (teal) · Green Foliage (green) · Stress (amber)</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Video frame telemetry trend chart">
        {confPath && <path d={confPath} fill="none" stroke="#1f7a8c" strokeWidth="2.8" strokeLinecap="round" />}
        {greenPath && <path d={greenPath} fill="none" stroke="#47b477" strokeWidth="2.8" strokeLinecap="round" />}
        {stressPath && <path d={stressPath} fill="none" stroke="#d48b35" strokeWidth="2.4" strokeDasharray="5 4" strokeLinecap="round" />}
      </svg>
    </div>
  )
}

export default function LiveVideoReport({ plants = [], language = 'en-IN' }) {
  const [plantId, setPlantId] = useState('')
  const [callActive, setCallActive] = useState(false)
  const [autoSample, setAutoSample] = useState(false)
  const [elapsedSec, setElapsedSec] = useState(0)
  const [frames, setFrames] = useState([]) // { file, url, timestamp }
  const [report, setReport] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const videoRef = useRef(null)
  const streamRef = useRef(null)

  function stopCall() {
    setAutoSample(false)
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    setCallActive(false)
  }

  useEffect(() => {
    return () => {
      stopCall()
      frames.forEach(f => f.url && URL.revokeObjectURL(f.url))
    }
  }, [])

  useEffect(() => {
    if (!callActive) return
    const timer = setInterval(() => setElapsedSec(s => s + 1), 1000)
    return () => clearInterval(timer)
  }, [callActive])

  useEffect(() => {
    if (!callActive || !autoSample) return
    const sampler = setInterval(() => captureFrame(), 3000)
    return () => clearInterval(sampler)
  }, [callActive, autoSample, elapsedSec, frames.length])

  async function startCall() {
    setError('')
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Live camera is not supported in this browser. You can still upload frame snapshots below.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
      streamRef.current = stream
      setCallActive(true)
      setElapsedSec(0)
      requestAnimationFrame(() => {
        if (videoRef.current) videoRef.current.srcObject = stream
      })
    } catch {
      setError('Camera permission denied or no webcam found. Use "Upload frame snapshots" below to generate a Data Analyst Report.')
    }
  }

  function captureFrame() {
    const video = videoRef.current
    if (!video || !callActive) return
    if (frames.length >= 6) {
      setAutoSample(false)
      return
    }
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(blob => {
      if (!blob) return
      const file = new File([blob], `video-frame-${frames.length + 1}.jpg`, { type: 'image/jpeg' })
      const url = URL.createObjectURL(file)
      setFrames(prev => prev.length >= 6 ? prev : [...prev, { file, url, timestamp: `${elapsedSec}s` }])
    }, 'image/jpeg', 0.92)
  }

  function addSnapshotFiles(fileList) {
    const picked = Array.from(fileList || []).slice(0, Math.max(0, 6 - frames.length))
    if (!picked.length) return
    setError('')
    setFrames(prev => [
      ...prev,
      ...picked.map((file, i) => ({
        file,
        url: URL.createObjectURL(file),
        timestamp: `${(prev.length + i) * 3}s`,
      })),
    ].slice(0, 6))
  }

  function removeFrame(index) {
    setFrames(prev => {
      const item = prev[index]
      if (item?.url) URL.revokeObjectURL(item.url)
      return prev.filter((_, i) => i !== index)
    })
  }

  async function generateReport() {
    if (!frames.length || busy) return
    setBusy(true)
    setError('')
    try {
      const form = new FormData()
      frames.forEach(f => form.append('files', f.file))
      form.append('timestamps', frames.map(f => f.timestamp).join(','))
      form.append('session_duration_sec', String(elapsedSec || frames.length * 3))
      form.append('language', language)
      if (plantId) form.append('plant_id', plantId)
      const data = await api('/video-check/report', { method: 'POST', body: form })
      setReport(data)
      if (callActive) stopCall()
    } catch (e) {
      setError(e.message || 'Unable to generate video analyst report.')
    } finally {
      setBusy(false)
    }
  }

  function exportCsv() {
    if (!report?.frames?.length) return
    const headers = ['Frame', 'Timestamp', 'Quality', 'Notes', 'Prediction', 'Confidence_%', 'Margin_%', 'Green_%', 'Stress_%', 'Sharpness', 'Brightness']
    const rows = report.frames.map(f => [
      f.frame_index, f.timestamp, f.quality_status, `"${String(f.quality_notes || '').replace(/"/g, '""')}"`,
      `"${String(f.predicted_disease || '').replace(/"/g, '""')}"`,
      f.confidence ?? '', f.prediction_margin ?? '', f.green_ratio ?? '', f.stressed_ratio ?? '', f.sharpness ?? '', f.brightness ?? ''
    ].join(','))
    const csv = [headers.join(','), ...rows].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${report.report_id || 'plantcare-video-report'}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const formatTimer = sec => `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`

  return (
    <section className="page-content">
      <div className="panel" style={{ marginBottom: 18 }}>
        <div className="panel-title">
          <div>
            <h3>Live Video Call Plant Checking &amp; Data Analyst Report</h3>
            <p>Stream a live camera check or capture up to 6 leaf frames to generate a frame-by-frame telemetry and screening report.</p>
          </div>
          <select
            aria-label="Select plant for live video check"
            value={plantId}
            onChange={e => setPlantId(e.target.value)}
            style={{ maxWidth: 250 }}
          >
            <option value="">General check (optional plant)</option>
            {plants.map(p => <option key={p.id} value={p.id}>{p.name} — {p.plant_type}</option>)}
          </select>
        </div>

        <div className="video-studio-grid">
          <div className="camera-box" style={{ minHeight: 230, display: 'grid', placeItems: 'center' }}>
            {callActive ? (
              <>
                <video ref={videoRef} autoPlay playsInline muted />
                <div className="live-call-badge"><span className="live-dot" /> LIVE · {formatTimer(elapsedSec)}</div>
                <div className="camera-frame-guide">Hold leaf steady in natural light ({frames.length}/6 frames)</div>
              </>
            ) : (
              <div style={{ padding: 28, textAlign: 'center', color: '#e6efe9' }}>
                <Video size={36} style={{ opacity: 0.85, marginBottom: 8 }} />
                <p style={{ margin: 0, fontWeight: 600 }}>Live Video Call Studio Ready</p>
                <small style={{ opacity: 0.78 }}>Start your camera or upload 1–6 frame snapshots to run multi-frame analytics.</small>
              </div>
            )}
          </div>

          <div style={{ display: 'grid', gap: 12, alignContent: 'start' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {!callActive ? (
                <button type="button" className="btn btn-primary" onClick={startCall}>
                  <Video size={16} /> Start Live Call
                </button>
              ) : (
                <>
                  <button type="button" className="btn btn-primary" onClick={captureFrame} disabled={frames.length >= 6}>
                    <Camera size={16} /> Capture Frame ({frames.length}/6)
                  </button>
                  <button
                    type="button"
                    className={`btn ${autoSample ? 'btn-primary' : 'btn-outline'}`}
                    onClick={() => setAutoSample(v => !v)}
                  >
                    <Activity size={16} /> {autoSample ? 'Auto-Sampling (3s)…' : 'Auto-Sample 3s'}
                  </button>
                  <button type="button" className="btn btn-outline" onClick={stopCall}>
                    <VideoOff size={16} /> End Call
                  </button>
                </>
              )}
            </div>

            <label className="btn btn-outline" style={{ justifyContent: 'center', cursor: 'pointer' }}>
              <UploadCloud size={16} /> Upload video frame snapshots ({frames.length}/6)
              <input
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp"
                hidden
                onChange={e => addSnapshotFiles(e.target.files)}
              />
            </label>

            {frames.length > 0 && (
              <div className="video-frame-strip">
                {frames.map((f, idx) => (
                  <div className="video-frame-thumb" key={`${f.timestamp}-${idx}`}>
                    <img src={f.url} alt={`Captured frame ${idx + 1}`} />
                    <span>#{idx + 1} · {f.timestamp}</span>
                    <button type="button" aria-label={`Remove frame ${idx + 1}`} onClick={() => removeFrame(idx)}><X size={12} /></button>
                  </div>
                ))}
              </div>
            )}

            <button
              type="button"
              className="btn btn-primary"
              disabled={!frames.length || busy}
              onClick={generateReport}
            >
              <Sparkles size={16} /> {busy ? 'Analysing frames…' : 'Generate Data Analyst Report'}
            </button>
          </div>
        </div>

        {error && <div className="alert error" style={{ marginTop: 12 }}>{error}</div>}
      </div>

      {report && (
        <div className="panel" id="analyst-report-panel">
          <div className="panel-title">
            <div>
              <span className="eyebrow">DATA ANALYST SCREENING REPORT · {report.report_id}</span>
              <h3>Session Telemetry &amp; Cross-Frame Findings</h3>
              <p>
                Generated {report.generated_at?.slice(0, 19).replace('T', ' ')} UTC
                {report.plant ? ` · Plant: ${report.plant.name} (${report.plant.plant_type})` : ''}
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-outline" onClick={exportCsv}>
                <FileSpreadsheet size={15} /> Export CSV
              </button>
              <button type="button" className="btn btn-outline" onClick={() => window.print()}>
                <Printer size={15} /> Print / PDF
              </button>
            </div>
          </div>

          <div className="stat-grid" style={{ marginBottom: 18 }}>
            <div className="stat-card"><div><span>Frames Captured</span><b>{report.kpis.frames_captured}</b></div></div>
            <div className="stat-card"><div><span>Quality Pass Rate</span><b>{report.kpis.valid_rate_pct}%</b></div></div>
            <div className="stat-card"><div><span>Avg Confidence</span><b>{report.kpis.avg_confidence_pct}%</b></div></div>
            <div className="stat-card"><div><span>Avg Green Foliage</span><b>{report.kpis.avg_green_ratio_pct}%</b></div></div>
            <div className="stat-card"><div><span>Avg Stress Pixels</span><b>{report.kpis.avg_stressed_ratio_pct}%</b></div></div>
            <div className="stat-card"><div><span>Dominant ({report.kpis.stability})</span><b style={{ fontSize: 15 }}>{report.kpis.dominant_prediction}</b></div></div>
          </div>

          <div className="seed-detail-grid" style={{ marginBottom: 18 }}>
            <AnalystTrendChart frames={report.frames} />
            <article>
              <h4>Class Distribution Across Valid Frames</h4>
              {report.class_distribution.length ? (
                <div style={{ display: 'grid', gap: 10, marginTop: 10 }}>
                  {report.class_distribution.map(item => (
                    <div key={item.label}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 4 }}>
                        <b>{item.label}</b>
                        <span>{item.count} frame(s) · {item.share_pct}%</span>
                      </div>
                      <div className="confidence-track"><div className="confidence-fill" style={{ width: `${item.share_pct}%` }} /></div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">No frames passed quality/confidence thresholds.</p>
              )}
            </article>
          </div>

          <div style={{ overflowX: 'auto', marginBottom: 16 }}>
            <table className="analyst-table">
              <thead>
                <tr>
                  <th>Frame</th>
                  <th>Time</th>
                  <th>Quality</th>
                  <th>Prediction</th>
                  <th>Confidence</th>
                  <th>Margin</th>
                  <th>Green %</th>
                  <th>Stress %</th>
                  <th>Sharpness</th>
                  <th>Brightness</th>
                </tr>
              </thead>
              <tbody>
                {report.frames.map(f => (
                  <tr key={f.frame_index}>
                    <td>#{f.frame_index}</td>
                    <td>{f.timestamp}</td>
                    <td><span className={`stage-tag ${f.quality_status === 'Pass' ? '' : 'warn'}`}>{f.quality_status}</span></td>
                    <td><b>{f.predicted_disease}</b></td>
                    <td>{f.confidence != null ? `${f.confidence}%` : '—'}</td>
                    <td>{f.prediction_margin != null ? `${f.prediction_margin}%` : '—'}</td>
                    <td>{f.green_ratio != null ? `${f.green_ratio}%` : '—'}</td>
                    <td>{f.stressed_ratio != null ? `${f.stressed_ratio}%` : '—'}</td>
                    <td>{f.sharpness != null ? f.sharpness : '—'}</td>
                    <td>{f.brightness != null ? f.brightness : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="alert info">
            <div>
              <b>Analyst Summary &amp; Insights</b>
              <ul className="compact-list" style={{ marginTop: 6, marginBottom: 6 }}>
                {report.analyst_insights.map((line, i) => <li key={i}>{line}</li>)}
              </ul>
              <small>{report.disclaimer}</small>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
