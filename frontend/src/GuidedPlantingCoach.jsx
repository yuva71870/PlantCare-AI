import { useState } from 'react'
import {
  Camera, CheckCircle2, ChevronRight, RotateCcw,
  Sparkles, Sprout, Volume2
} from 'lucide-react'
import { api } from './api'

function StepVisualSvg({ stepIndex }) {
  return (
    <svg
      viewBox="0 0 320 220"
      style={{
        width: '100%',
        maxHeight: 210,
        borderRadius: 14,
        background: 'linear-gradient(180deg, #e7f4ec 0%, #f7f5ef 100%)',
        border: '1px solid var(--line)',
      }}
      role="img"
      aria-label={`Guided planting step ${stepIndex + 1} illustration`}
    >
      {/* Sun */}
      <circle
        cx="272"
        cy="42"
        r={stepIndex === 4 ? 22 : 16}
        fill="#f6c453"
        opacity={stepIndex === 4 ? 1 : 0.65}
      />
      {/* Pot body */}
      <polygon points="95,112 225,112 208,196 112,196" fill="#c8724b" stroke="#8c4a2b" strokeWidth="2.5" />
      <rect x="88" y="102" width="144" height="14" rx="5" fill="#d9825b" stroke="#8c4a2b" strokeWidth="2" />

      {/* Drainage holes & pebbles (Step 1+) */}
      <circle cx="132" cy="192" r="3" fill="#3a2419" />
      <circle cx="160" cy="192" r="3" fill="#3a2419" />
      <circle cx="188" cy="192" r="3" fill="#3a2419" />
      {stepIndex >= 0 && (
        <g>
          {[122, 138, 154, 170, 186, 198].map((x, idx) => (
            <ellipse key={x} cx={x} cy={183 - (idx % 2) * 3} rx="8" ry="5" fill="#8b9490" />
          ))}
        </g>
      )}

      {/* Soil layers (Step 2+) */}
      {stepIndex >= 1 && (
        <g>
          <polygon points="103,124 217,124 206,178 114,178" fill="#6b4b35" />
          <line x1="110" y1="152" x2="210" y2="152" stroke="#8c6849" strokeWidth="2" strokeDasharray="5 4" />
        </g>
      )}

      {/* Seed at 0.5-1 cm depth (Step 3+) */}
      {stepIndex >= 2 && (
        <g>
          <ellipse cx="160" cy="134" rx="7" ry="4.5" fill="#e9c46a" stroke="#9c6638" strokeWidth="1.5" />
          {stepIndex === 2 && (
            <path d="M160 80 L160 120" stroke="#2d6a4f" strokeWidth="2.5" strokeDasharray="4 3" />
          )}
        </g>
      )}

      {/* Water mist droplets (Step 4) */}
      {stepIndex === 3 && (
        <g fill="#3a9bdc">
          {[135, 150, 165, 180].map((x, idx) => (
            <circle key={x} cx={x} cy={88 + (idx % 2) * 14} r="4.5" opacity="0.9" />
          ))}
        </g>
      )}

      {/* Sprouting plant (Step 5) */}
      {stepIndex >= 4 && (
        <g>
          <path d="M160 132 Q160 95 160 72" stroke="#2d6a4f" strokeWidth="4" fill="none" strokeLinecap="round" />
          <ellipse cx="144" cy="84" rx="14" ry="7" transform="rotate(-24 144 84)" fill="#47b477" />
          <ellipse cx="176" cy="84" rx="14" ry="7" transform="rotate(24 176 84)" fill="#47b477" />
        </g>
      )}
    </svg>
  )
}

export default function GuidedPlantingCoach({ plan, seedName = 'Tomato', language = 'en-IN', onSaveToMyPlants, saving }) {
  const ta = language === 'ta-IN'
  const [stepIdx, setStepIdx] = useState(0)
  const [mediaMode, setMediaMode] = useState('video')
  const [completedSteps, setCompletedSteps] = useState([])
  const [verifyBusy, setVerifyBusy] = useState(false)
  const [verifyFeedback, setVerifyFeedback] = useState(null)
  const [verifyError, setVerifyError] = useState('')

  const potLabel = plan ? `${plan.pot_diameter_cm}×${plan.pot_depth_cm} cm ${plan.container}` : '30–35 cm pot'
  const mixLabel = plan?.mix || '40% cocopeat + 30% compost + 30% washed sand'
  const depthLabel = plan?.depth || '0.5–1 cm'
  const sunLabel = plan?.sunlight || '4–6 hours bright sunlight'

  const steps = [
    {
      key: 'pot',
      videoUrl: '/videos/step-1.mp4',
      titleEn: 'Step 1 · Pot & Drainage Prep',
      titleTa: 'படி 1 · தொட்டி & வடிகால் தயார் செய்தல்',
      descEn: `Take your ${potLabel}. Make sure there are 3+ drainage holes at the bottom, and place a thin layer of pebbles or cocopeat husk so holes never clog.`,
      descTa: `உங்கள் ${potLabel} தொட்டியை எடுத்து, அடியில் 3+ வடிகால் துளைகள் உள்ளதா எனப் பார்க்கவும். துளைகள் அடைக்காமல் இருக்க சிறிய கூழாங்கற்கள் அல்லது தேங்காய் நார் வைக்கவும்.`,
    },
    {
      key: 'soil',
      videoUrl: '/videos/step-2.mp4',
      titleEn: 'Step 2 · Fill Light Soil Mix',
      titleTa: 'படி 2 · மண் கலவை நிரப்புதல்',
      descEn: `Fill the pot with ${mixLabel} up to 2 cm below the rim. Keep the mix loose—never press it down hard.`,
      descTa: `${mixLabel} கலவையைத் தொட்டியின் விளிம்பிற்கு 2 செ.மீ கீழே வரை நிரப்பவும். மண்ணை இறுக்கமாக அழுத்தாமல் தளர்வாக வைக்கவும்.`,
    },
    {
      key: 'sow',
      videoUrl: '/videos/step-3.mp4',
      titleEn: `Step 3 · Sow ${seedName} Seeds`,
      titleTa: `படி 3 · ${seedName} விதை நடுதல்`,
      descEn: `Make a gentle ${depthLabel} hole in the center, drop 2 seeds, and cover lightly with loose cocopeat/soil.`,
      descTa: `மையத்தில் ${depthLabel} ஆழத்திற்குச் சிறிய குழி செய்து, 2 விதைகளை வைத்து மெல்ல தளர்வான மண்ணால் மூடவும்.`,
    },
    {
      key: 'water',
      videoUrl: '/videos/step-4.mp4',
      titleEn: 'Step 4 · Gentle First Mist',
      titleTa: 'படி 4 · மென்மையான முதல் நீர் தெளிப்பு',
      descEn: 'Spray or sprinkle water gently until the top surface is evenly moist. Avoid pouring a fast stream that washes seeds away.',
      descTa: 'விதைகள் நகராமல் இருக்க மேல் மண் ஈரமாகும் வரை மென்மையாகத் தண்ணீர் தெளிக்கவும். வேகமாகத் தண்ணீர் ஊற்ற வேண்டாம்.',
    },
    {
      key: 'sun',
      videoUrl: '/videos/step-5.mp4',
      titleEn: 'Step 5 · Place in Light & Save Plant',
      titleTa: 'படி 5 · வெயிலில் வைத்து சேமிக்கவும்',
      descEn: `Place the pot in ${sunLabel}. Keep soil lightly moist until sprouts appear, then save your planted crop to My Plants!`,
      descTa: `தொட்டியை ${sunLabel} கிடைக்கும் இடத்தில் வைக்கவும். முளை வரும் வரை லேசான ஈரப்பதம் காத்து, செடியை My Plants-ல் சேமிக்கவும்!`,
    },
  ]

  const current = steps[stepIdx]
  const allDone = completedSteps.length >= steps.length

  function speakCurrentStep() {
    if (typeof window === 'undefined' || !window.speechSynthesis) return
    window.speechSynthesis.cancel()
    const text = ta ? `${current.titleTa}. ${current.descTa}` : `${current.titleEn}. ${current.descEn}`
    const utter = new SpeechSynthesisUtterance(text)
    utter.lang = ta ? 'ta-IN' : 'en-IN'
    window.speechSynthesis.speak(utter)
  }

  function markCompletedAndNext() {
    setCompletedSteps(prev => (prev.includes(stepIdx) ? prev : [...prev, stepIdx]))
    setVerifyFeedback(null)
    setVerifyError('')
    if (stepIdx < steps.length - 1) {
      setStepIdx(stepIdx + 1)
    }
  }

  function resetGuide() {
    setStepIdx(0)
    setCompletedSteps([])
    setVerifyFeedback(null)
    setVerifyError('')
  }

  async function verifyStepPhoto(e) {
    const file = e.target.files?.[0]
    if (!file) return
    setVerifyBusy(true); setVerifyError(''); setVerifyFeedback(null)
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('step_title', current.titleEn)
      form.append('crop_name', seedName)
      form.append('language', language)
      const res = await api('/verify-planting-step', { method: 'POST', body: form })
      setVerifyFeedback(res)
    } catch (err) {
      setVerifyError(err.message || 'Unable to verify photo.')
    } finally {
      setVerifyBusy(false)
    }
  }

  return (
    <div className="panel" style={{ marginTop: 18, border: '1.5px solid var(--accent)' }}>
      <div className="panel-title">
        <div>
          <h3><Sparkles size={17} style={{ verticalAlign: 'middle', marginRight: 6 }} />{ta ? `படிப்படியான AI நடவு வழிகாட்டி — ${seedName}` : `Step-by-Step Guided Planting Coach — ${seedName}`}</h3>
          <p>
            {ta
              ? 'முதல் முறையாகச் செடி வளர்க்கிறீர்களா? ஒவ்வொரு படியையும் முடித்தவுடன் "Completed" அழுத்தி அடுத்த படிக்குச் செல்லுங்கள்.'
              : 'New to gardening? Follow each visual step, optionally verify with a photo, and click Completed to advance.'}
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span className="stage-tag">{completedSteps.length} / {steps.length} {ta ? 'முடிந்தது' : 'completed'}</span>
          <button type="button" className="icon-btn" title="Restart guide" onClick={resetGuide}>
            <RotateCcw size={14} />
          </button>
        </div>
      </div>

      {/* PROGRESS PILLS */}
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 14 }}>
        {steps.map((s, idx) => {
          const isDone = completedSteps.includes(idx)
          const isCurrent = idx === stepIdx
          return (
            <button
              key={s.key}
              type="button"
              className={`symptom-chip ${isCurrent ? 'selected' : ''}`}
              onClick={() => { setStepIdx(idx); setVerifyFeedback(null); setVerifyError('') }}
              style={{
                borderColor: isDone ? '#1b7a46' : undefined,
                background: isDone && !isCurrent ? '#e8f8f0' : undefined,
              }}
            >
              {isDone ? '✓ ' : `${idx + 1}. `}{(ta ? s.titleTa : s.titleEn).replace(/^(Step \d+ · |படி \d+ · )/, '')}
            </button>
          )
        })}
      </div>

      {/* ACTIVE STEP VISUAL + CONTROLS */}
      <div className="grid-two" style={{ alignItems: 'center' }}>
        <div style={{ display: 'grid', gap: 8 }}>
          <div style={{ display: 'flex', gap: 6 }}>
            <button
              type="button"
              className={`symptom-chip ${mediaMode === 'video' ? 'selected' : ''}`}
              onClick={() => setMediaMode('video')}
            >
              {ta ? 'வீடியோ வழிகாட்டி' : 'Video Guide'}
            </button>
            <button
              type="button"
              className={`symptom-chip ${mediaMode === 'diagram' ? 'selected' : ''}`}
              onClick={() => setMediaMode('diagram')}
            >
              {ta ? 'படி விளக்கப் படம்' : 'Step Diagram'}
            </button>
          </div>
          {mediaMode === 'video' ? (
            <video
              key={current.videoUrl}
              src={current.videoUrl}
              controls
              playsInline
              muted
              loop
              style={{
                width: '100%',
                maxHeight: 230,
                borderRadius: 14,
                border: '1px solid var(--line)',
                background: '#0e1712',
                objectFit: 'cover',
              }}
            />
          ) : (
            <StepVisualSvg stepIndex={stepIdx} />
          )}
        </div>

        <div style={{ display: 'grid', gap: 10 }}>
          <h4 style={{ margin: 0, fontSize: 17 }}>{ta ? current.titleTa : current.titleEn}</h4>
          <p style={{ margin: 0, lineHeight: 1.55 }}>{ta ? current.descTa : current.descEn}</p>

          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-outline" onClick={speakCurrentStep}>
              <Volume2 size={15} /> {ta ? 'படியைக் கேட்க' : 'Speak Step'}
            </button>

            <label className="btn btn-outline" style={{ cursor: 'pointer' }}>
              <Camera size={15} /> {verifyBusy ? (ta ? 'ஆய்வு செய்கிறது…' : 'Checking photo…') : (ta ? 'கேமரா / போட்டோ சரிபார்ப்பு' : 'Verify Setup with Photo')}
              <input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={verifyStepPhoto} disabled={verifyBusy} />
            </label>
          </div>

          {verifyError && <div className="alert error">{verifyError}</div>}
          {verifyFeedback && (
            <div className={`alert ${verifyFeedback.ready_for_next ? 'info' : 'error'}`}>
              <div>
                <b>{verifyFeedback.ready_for_next ? (ta ? 'நன்று!' : 'Looking good!') : (ta ? 'சரிபார்க்கவும்' : 'Check this step')}</b>
                <p style={{ margin: '4px 0 0' }}>{verifyFeedback.feedback}</p>
                {verifyFeedback.tip && <small className="muted">{verifyFeedback.tip}</small>}
              </div>
            </div>
          )}

          <button type="button" className="btn btn-primary" onClick={markCompletedAndNext}>
            <CheckCircle2 size={16} />
            {stepIdx < steps.length - 1
              ? (ta ? 'இந்தப் படி முடிந்தது · அடுத்த படி' : 'Mark Completed & Next Step')
              : (ta ? 'அனைத்துப் படிகளும் முடிந்தன ✓' : 'Complete Final Step ✓')}
            {stepIdx < steps.length - 1 && <ChevronRight size={16} />}
          </button>
        </div>
      </div>

      {allDone && (
        <div className="alert info" style={{ marginTop: 14, borderLeft: '4px solid #1b7a46', display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
          <div>
            <b>{ta ? `வாழ்த்துகள்! உங்கள் ${seedName} செடி வெற்றிகரமாக நடப்பட்டது!` : `Great job! Your ${seedName} setup is complete!`}</b>
            <p style={{ margin: '4px 0 0' }}>
              {ta ? 'இப்போது My Plants-ல் சேமித்து தினசரி பராமரிப்பு நினைவூட்டல்களைப் பெறுங்கள்.' : 'Save it to My Plants now to start automatic watering & germination reminders.'}
            </p>
          </div>
          {onSaveToMyPlants && (
            <button type="button" className="btn btn-primary" onClick={onSaveToMyPlants} disabled={saving}>
              <Sprout size={15} /> {saving ? (ta ? 'சேமிக்கிறது…' : 'Saving…') : (ta ? 'My Plants-ல் சேமிக்கவும்' : 'Save to My Plants')}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
