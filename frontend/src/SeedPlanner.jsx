import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle, CalendarPlus, Camera, CheckCircle2, Droplets, FlaskConical,
  Leaf, Lightbulb, Ruler, ShieldCheck, Sparkles, Sprout, Trash2, XCircle
} from 'lucide-react'
import { api, localDateString } from './api'
import GuidedPlantingCoach from './GuidedPlantingCoach'

function ScrollGrowthStage({ plan, progress }) {
  const stageIndex = Math.min(4, Math.floor(progress * 4.99))
  const stages = plan.growth_stages || []
  const currentStage = stages[stageIndex] || { stage: 1, title: 'Seed in Soil', detail: '' }

  // Continuous growth curves driven by scroll progress (0..1)
  const rootGrowth = Math.min(1, progress / 0.25)
  const stemHeight = Math.max(0, Math.min(1, (progress - 0.1) / 0.55))
  const leafScale1 = Math.max(0, Math.min(1, (progress - 0.22) / 0.25))
  const leafScale2 = Math.max(0, Math.min(1, (progress - 0.38) / 0.25))
  const leafScale3 = Math.max(0, Math.min(1, (progress - 0.52) / 0.22))
  const flowerScale = Math.max(0, Math.min(1, (progress - 0.62) / 0.18)) * (1 - Math.max(0, (progress - 0.85) / 0.15) * 0.6)
  const fruitScale = Math.max(0, Math.min(1, (progress - 0.74) / 0.22))
  const sunSpin = progress * 45

  return (
    <div className="scroll-stage-card">
      <div className="scroll-stage-visual real-svg-stage">
        <svg viewBox="0 0 360 300" className="living-plant-svg" role="img" aria-label="Scroll-driven growing plant animation">
          <defs>
            <linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#e8f3eb" />
              <stop offset="100%" stopColor="#f6f5f0" />
            </linearGradient>
            <linearGradient id="potGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#b56542" />
              <stop offset="50%" stopColor="#d9875e" />
              <stop offset="100%" stopColor="#9e5232" />
            </linearGradient>
            <linearGradient id="tomatoGrad" x1="0.3" y1="0.2" x2="0.8" y2="0.9">
              <stop offset="0%" stopColor="#ff6b57" />
              <stop offset="100%" stopColor="#c82323" />
            </linearGradient>
          </defs>

          {/* Sky backdrop */}
          <rect width="360" height="300" fill="url(#skyGrad)" />

          {/* Animated Sun & Rays */}
          <g transform={`translate(300, 52) rotate(${sunSpin})`} opacity={0.85}>
            <circle r="20" fill="#f6d55c" />
            {[0, 45, 90, 135, 180, 225, 270, 315].map(deg => (
              <line key={deg} x1="0" y1="-26" x2="0" y2="-33" stroke="#eab354" strokeWidth="2.5" strokeLinecap="round" transform={`rotate(${deg})`} />
            ))}
          </g>

          {/* Water droplets */}
          <g className="water-drops-anim" opacity={0.75}>
            <path d="M62 68 C62 68 56 78 62 82 C68 78 62 68 62 68 Z" fill="#4aa8d8" />
            <path d="M78 82 C78 82 73 90 78 93 C83 90 78 82 78 82 Z" fill="#4aa8d8" />
          </g>

          {/* Terracotta Pot */}
          <g transform="translate(115, 208)">
            {/* Soil surface */}
            <ellipse cx="65" cy="8" rx="60" ry="12" fill="#4a3525" />
            {/* Pot body */}
            <path d="M8 10 L122 10 L108 82 C107 87 102 90 96 90 L34 90 C28 90 23 87 22 82 Z" fill="url(#potGrad)" />
            {/* Pot rim */}
            <rect x="2" y="2" width="126" height="12" rx="6" fill="#d9875e" stroke="#9e5232" strokeWidth="1.5" />
            {/* Pot cm label */}
            <text x="65" y="56" textAnchor="middle" fill="#fff6eb" fontSize="11" fontFamily="JetBrains Mono, monospace" fontWeight="700">
              {plan.pot_diameter_cm || 35} cm × {plan.pot_depth_cm || 35} cm
            </text>
          </g>

          {/* Underground Seed & Growing Roots */}
          <g transform="translate(180, 218)" opacity={Math.max(0.2, 1 - stemHeight * 0.4)}>
            <ellipse cx="0" cy="4" rx="5" ry="3.5" fill="#d8b26e" />
            <path
              d="M0 7 Q-8 16 -14 24 M0 7 Q2 18 0 28 M0 7 Q10 15 15 22"
              fill="none"
              stroke="#cbb082"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeDasharray="40"
              strokeDashoffset={40 * (1 - rootGrowth)}
            />
          </g>

          {/* Main Living Stem */}
          <g className="plant-sway-group" style={{ transformOrigin: '180px 214px' }}>
            {stemHeight > 0.01 && (
              <path
                d={`M180 214 Q ${180 - stemHeight * 6} ${214 - stemHeight * 68} 180 ${214 - stemHeight * 136}`}
                fill="none"
                stroke="#2b7a56"
                strokeWidth={3.5 + stemHeight * 3}
                strokeLinecap="round"
              />
            )}

            {/* Lower Cotyledon Leaves (Stage 2) */}
            {leafScale1 > 0.02 && (
              <g transform={`translate(178, ${214 - stemHeight * 42}) scale(${leafScale1})`}>
                <path d="M0 0 C-18 -14 -34 -6 -30 4 C-22 10 -8 6 0 0 Z" fill="#46a374" />
                <path d="M4 0 C22 -14 38 -6 34 4 C26 10 12 6 4 0 Z" fill="#398e68" />
              </g>
            )}

            {/* Mid Compound Leaves (Stage 3) */}
            {leafScale2 > 0.02 && (
              <g transform={`translate(177, ${214 - stemHeight * 82}) scale(${leafScale2})`}>
                <path d="M0 0 C-26 -22 -52 -10 -46 6 C-34 14 -14 8 0 0 Z" fill="#2eb872" />
                <path d="M4 -4 C30 -24 56 -12 48 6 C36 14 14 8 4 -4 Z" fill="#25995e" />
              </g>
            )}

            {/* Upper Canopy Leaves (Stage 3-4) */}
            {leafScale3 > 0.02 && (
              <g transform={`translate(179, ${214 - stemHeight * 116}) scale(${leafScale3})`}>
                <path d="M0 0 C-22 -24 -46 -18 -40 -2 C-28 8 -10 6 0 0 Z" fill="#39d084" />
                <path d="M2 -2 C24 -26 48 -18 42 -2 C30 8 12 6 2 -2 Z" fill="#2eb872" />
                <path d="M0 -4 C-8 -28 8 -34 10 -16 C10 -8 4 -4 0 -4 Z" fill="#46dc90" />
              </g>
            )}

            {/* Yellow Blossoms (Stage 4) */}
            {flowerScale > 0.05 && (
              <g opacity={flowerScale}>
                {[
                  [148, 214 - stemHeight * 92],
                  [210, 214 - stemHeight * 102],
                  [172, 214 - stemHeight * 126],
                ].map(([fx, fy], idx) => (
                  <g key={idx} transform={`translate(${fx}, ${fy}) scale(${flowerScale})`}>
                    <circle r="5.5" fill="#f7d046" />
                    <circle r="2.2" fill="#c87a28" />
                  </g>
                ))}
              </g>
            )}

            {/* Ripe Red Tomatoes Sprouting (Stage 5) */}
            {fruitScale > 0.04 && (
              <g>
                {[
                  [150, 214 - stemHeight * 74, 11],
                  [206, 214 - stemHeight * 88, 12.5],
                  [164, 214 - stemHeight * 108, 9.5],
                  [196, 214 - stemHeight * 114, 10],
                ].map(([tx, ty, r], idx) => (
                  <g key={idx} transform={`translate(${tx}, ${ty}) scale(${fruitScale})`}>
                    <line x1="0" y1={-r - 4} x2="0" y2={-r + 2} stroke="#1b4d35" strokeWidth="2" />
                    <circle r={r} fill="url(#tomatoGrad)" />
                    <circle cx={-r * 0.3} cy={-r * 0.3} r={r * 0.22} fill="#ffffff" opacity="0.45" />
                  </g>
                ))}
              </g>
            )}
          </g>
        </svg>

        <div className="stage-overlay-badges">
          <span className="stage-pill">STAGE {stageIndex + 1} / 5</span>
          <span className="stage-pill mono">{plan.pot_diameter_cm || 30} cm × {plan.pot_depth_cm || 30} cm</span>
        </div>
        {fruitScale > 0.2 && (
          <div className="tomato-harvest-badge" style={{ opacity: fruitScale, transform: `translateY(${(1 - fruitScale) * 8}px)` }}>
            🍅 Harvest ready: {plan.label} fruit!
          </div>
        )}
      </div>

      <div className="scroll-stage-meta">
        <div className="scroll-progress-track">
          <div className="scroll-progress-fill" style={{ width: `${Math.round(progress * 100)}%` }} />
        </div>
        <span className="eyebrow">SCROLL TO GROW · {Math.round(progress * 100)}%</span>
        <h4>{currentStage.title}</h4>
        <p className="muted">{currentStage.detail}</p>
      </div>
    </div>
  )
}

function Metric({ icon, title, value }) {
  return (
    <div className="seed-metric">
      <div className="seed-metric-icon">{icon}</div>
      <div>
        <small>{title}</small>
        <b>{value}</b>
      </div>
    </div>
  )
}

export default function SeedPlanner({
  initialSeed = '',
  language: globalLanguage = 'en-IN',
  plants = [],
  onTasksCreated,
  onPlantCreated,
}) {
  const [seed, setSeed] = useState(initialSeed || 'Tomato')
  const [plantType, setPlantType] = useState('Vegetable')
  const [container, setContainer] = useState('pot')
  const [locationType, setLocationType] = useState('outdoor')
  const [climate, setClimate] = useState('warm')
  const [soilType, setSoilType] = useState('loamy')
  const [sunlight, setSunlight] = useState('6+ hours')
  const [seedDate, setSeedDate] = useState(localDateString())
  const [language, setLanguage] = useState(globalLanguage)
  const [selectedPlantId, setSelectedPlantId] = useState('')
  const [plan, setPlan] = useState(null)
  const [savedPlans, setSavedPlans] = useState([])
  const [busy, setBusy] = useState(false)
  const [savingTasks, setSavingTasks] = useState(false)
  const [savingOnboarding, setSavingOnboarding] = useState(false)
  const [taskMessage, setTaskMessage] = useState('')
  const [error, setError] = useState('')
  const [scrollProgress, setScrollProgress] = useState(0)
  const [seedPhotoFile, setSeedPhotoFile] = useState(null)
  const [seedPhotoPreview, setSeedPhotoPreview] = useState('')
  const [identifyingSeed, setIdentifyingSeed] = useState(false)
  const [seedIdResult, setSeedIdResult] = useState(null)
  const [seedIdError, setSeedIdError] = useState('')
  const [identificationCorrection, setIdentificationCorrection] = useState('')

  const journeyRef = useRef(null)

  useEffect(() => {
    setLanguage(globalLanguage)
  }, [globalLanguage])

  useEffect(() => {
    if (initialSeed) setSeed(initialSeed)
  }, [initialSeed])

  async function loadSavedPlans() {
    try {
      setSavedPlans(await api('/seed-plans'))
    } catch {
      // Ignore history load errors if backend is offline.
    }
  }

  useEffect(() => {
    loadSavedPlans()
  }, [])

  useEffect(() => {
    function handleScroll() {
      const el = journeyRef.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      const windowH = window.innerHeight || 800
      const total = Math.max(1, rect.height - windowH * 0.45)
      const passed = Math.min(total, Math.max(0, windowH * 0.35 - rect.top))
      setScrollProgress(passed / total)
    }
    window.addEventListener('scroll', handleScroll, { passive: true })
    handleScroll()
    return () => window.removeEventListener('scroll', handleScroll)
  }, [plan])

  function currentPayload() {
    return {
      seed_name: seed,
      plant_type: plantType,
      container,
      location_type: locationType,
      climate,
      soil_type: soilType,
      sunlight,
      seed_date: seedDate,
      language,
    }
  }

  async function createPlan(event) {
    event?.preventDefault()
    if (!seed.trim()) return
    setBusy(true); setError(''); setTaskMessage('')
    try {
      const data = await api('/seed-plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(currentPayload()),
      })
      setPlan(data)
      setScrollProgress(0)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function handleSeedPhotoChange(event) {
    const picked = event.target.files?.[0] || null
    if (!picked) return
    if (seedPhotoPreview) URL.revokeObjectURL(seedPhotoPreview)
    setSeedPhotoFile(picked)
    setSeedPhotoPreview(URL.createObjectURL(picked))
    setSeedIdResult(null)
    setSeedIdError('')
  }

  async function identifySeedPhoto() {
    if (!seedPhotoFile || identifyingSeed) return
    setIdentifyingSeed(true)
    setSeedIdError('')
    try {
      const form = new FormData()
      form.append('file', seedPhotoFile)
      form.append('language', language)
      const data = await api('/identify-seed', { method: 'POST', body: form })
      setSeedIdResult(data)
    } catch (err) {
      setSeedIdError(err.message)
    } finally {
      setIdentifyingSeed(false)
    }
  }

  async function applyIdentifiedSeed(identifiedName, identifiedType) {
    const nextSeed = identifiedName || seed
    const nextType = identificationCorrection.trim() || identifiedType || plantType
    setSeed(nextSeed)
    setPlantType(nextType)
    setBusy(true); setError(''); setTaskMessage('')
    try {
      const confirmation = await api('/plant-identification/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plant_id: selectedPlantId ? Number(selectedPlantId) : null,
          suggested_name: identifiedName || 'Unknown',
          suggested_type: identifiedType || 'Unknown',
          confidence_level: seedIdResult?.confidence_level || 'Unavailable',
          source: seedIdResult?.vision_used ? 'seed-photo-identifier' : 'manual',
          confirmed: true,
          corrected_type: identificationCorrection.trim(),
        }),
      })
      if (!confirmation.care_advice_allowed) throw new Error('Confirm or manually enter a plant type before applying species-specific care.')
      const data = await api('/seed-plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...currentPayload(),
          seed_name: nextSeed,
          plant_type: nextType,
        }),
      })
      setPlan(data)
      setScrollProgress(0)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function savePlanToMyPlants() {
    if (!plan || savingOnboarding) return
    setSavingOnboarding(true); setError(''); setTaskMessage('')
    try {
      const targetPlantId = selectedPlantId ? Number(selectedPlantId) : null
      const saved = await api('/seed-plans', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...currentPayload(),
          plant_id: targetPlantId,
          create_plant_profile: !targetPlantId,
          create_tasks: true,
        }),
      })
      setTaskMessage(
        `Saved "${saved.label}" plan to My Plants, created ${saved.created_tasks?.length || 5} automatic care tasks (Water check, Germination check, Seedling thinning, Transplanting, First fertilizer reminder), and recorded germination target (${saved.expected_germination_date}).`
      )
      loadSavedPlans()
      onPlantCreated?.()
      onTasksCreated?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingOnboarding(false)
    }
  }

  async function removeSavedPlan(planId) {
    if (!window.confirm('Delete this saved seed plan?')) return
    try {
      await api(`/seed-plans/${planId}`, { method: 'DELETE' })
      setSavedPlans(prev => prev.filter(item => item.id !== planId))
    } catch (err) {
      setError(err.message)
    }
  }

  async function saveStepsToPlanner() {
    if (!plan?.timeline?.length || savingTasks) return
    setSavingTasks(true); setError(''); setTaskMessage('')
    try {
      const tasks = plan.timeline.map((step, index) => ({
        title: `${plan.label}: ${step}`,
        category: index === 0 ? 'General care' : 'Watering',
        due_on: localDateString(index * 3),
        recurrence: 'none',
      }))
      const data = await api('/care-tasks/bulk', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plant_id: selectedPlantId ? Number(selectedPlantId) : null,
          tasks,
        }),
      })
      setTaskMessage(`Saved ${data.created?.length || tasks.length} steps to Care Planner.`)
      onTasksCreated?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingTasks(false)
    }
  }

  const mix = plan?.soil_mix_breakdown || { cocopeat_pct: 40, compost_pct: 30, sand_pct: 30 }

  return (
    <section className="page-content seed-planner-page">
      <div className="seed-hero">
        <div>
          <span className="eyebrow light">SEED → POT (CM) → SAND MIX → 30-DAY CARE → HARVEST</span>
          <h2>Turn a seed into a <em>living harvest.</em></h2>
          <p>
            Configure your seed, pot or grow bag, indoor/outdoor location, soil, and sunlight. Get exact pot cm,
            sand &amp; compost ratios, spacing, first 30-day care, and save directly to My Plants with reminders.
          </p>
        </div>
        <div className="seed-hero-orb"><Sparkles size={20} /><Leaf size={48} /></div>
      </div>

      <div className="panel" style={{ marginBottom: 18 }}>
        <div className="panel-title">
          <div>
            <h3>{language === 'ta-IN' ? 'விதை போட்டோ அடையாளம் (AI Seed Photo Identifier)' : 'AI Seed Photo Identifier'}</h3>
            <p>
              {language === 'ta-IN'
                ? 'விதையை வெள்ளை காகிதத்தில் வைத்து தெளிவான close-up போட்டோ அப்லோட் செய்யுங்கள் — அது என்ன விதை என்பதை AI கணித்து வளர்ப்புத் திட்டத்துடன் இணைக்கும்.'
                : 'Upload a clear close-up photo of your seed on plain paper to identify the probable crop and load its growing plan in one click.'}
            </p>
          </div>
          <span className="stage-tag">Vision AI</span>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14, alignItems: 'center' }}>
          <label className="dropzone" style={{ flex: '1 1 260px', margin: 0, cursor: 'pointer' }}>
            <Camera size={20} style={{ marginBottom: 6 }} />
            <b>{seedPhotoFile ? seedPhotoFile.name : (language === 'ta-IN' ? 'விதை போட்டோவைத் தேர்ந்தெடுக்கவும்' : 'Choose or capture seed photo')}</b>
            <span>JPG, PNG or WEBP · Max 5 MB</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={handleSeedPhotoChange} />
          </label>
          {seedPhotoPreview && (
            <img
              src={seedPhotoPreview}
              alt="Uploaded seed preview"
              style={{ width: 96, height: 96, objectFit: 'cover', borderRadius: 12, border: '1px solid var(--border)' }}
            />
          )}
          <button
            type="button"
            className="btn btn-primary"
            onClick={identifySeedPhoto}
            disabled={!seedPhotoFile || identifyingSeed}
          >
            <Sparkles size={15} />
            {identifyingSeed
              ? (language === 'ta-IN' ? 'விதையை ஆய்வு செய்கிறது…' : 'Identifying seed…')
              : (language === 'ta-IN' ? 'விதையை அடையாளம் காண்க' : 'Identify Seed')}
          </button>
        </div>

        {seedIdError && <div className="alert error" style={{ marginTop: 12 }}>{seedIdError}</div>}

        {seedIdResult && (
          <div style={{ marginTop: 14, display: 'grid', gap: 10 }}>
            {seedIdResult.notice && <div className="alert info">{seedIdResult.notice}</div>}
            {seedIdResult.requires_confirmation && <div className="alert info">{language === 'ta-IN' ? 'இது ஒரு சாத்தியமான அடையாளம் மட்டுமே. விதை பாக்கெட்டைச் சரிபார்த்து உறுதிப்படுத்திய பிறகே திட்டத்தைப் பயன்படுத்தவும்.' : 'This is a probable identification only. Check the seed packet and confirm it before applying the plan.'}</div>}
            {seedIdResult.seed_name && seedIdResult.seed_name !== 'Unknown' && (
              <div className="seed-detail-grid">
                <article>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <h4>
                      {seedIdResult.seed_name}
                      {seedIdResult.seed_name_ta ? ` (${seedIdResult.seed_name_ta})` : ''}
                    </h4>
                    <span className="stage-tag">{seedIdResult.confidence_level} confidence</span>
                  </div>
                  <p className="muted" style={{ margin: '4px 0 8px' }}>
                    {language === 'ta-IN' ? 'வகை:' : 'Type:'} {seedIdResult.plant_type}
                  </p>
                  <label className="field"><span>{language === 'ta-IN' ? 'சரி செய்யப்பட்ட வகை (விருப்பம்)' : 'Manual correction (optional)'}</span><input value={identificationCorrection} onChange={e => setIdentificationCorrection(e.target.value)} placeholder={language === 'ta-IN' ? 'எ.கா. தக்காளி' : 'e.g. Tomato'} /></label>
                  {seedIdResult.sowing_tip && <p style={{ margin: '0 0 10px' }}>{seedIdResult.sowing_tip}</p>}
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => applyIdentifiedSeed(seedIdResult.seed_name, seedIdResult.plant_type)}
                    disabled={busy}
                  >
                    <Sprout size={15} />
                    {language === 'ta-IN' ? 'உறுதிப்படுத்து & திட்டம் உருவாக்கு' : 'Confirm seed & generate plan'}
                  </button>
                </article>
                <article>
                  <h4>{language === 'ta-IN' ? 'காணப்படும் அறிகுறிகள் & ஒத்த விதைகள்' : 'Visual clues & similar seeds'}</h4>
                  {!!seedIdResult.visual_clues?.length && (
                    <ul className="compact-list">
                      {seedIdResult.visual_clues.map(clue => <li key={clue}>{clue}</li>)}
                    </ul>
                  )}
                  {!!seedIdResult.similar_seeds?.length && (
                    <p className="muted" style={{ marginTop: 8 }}>
                      <b>{language === 'ta-IN' ? 'சரிபார்க்க வேண்டிய ஒத்த விதைகள்:' : 'Similar seeds to double-check:'}</b>{' '}
                      {seedIdResult.similar_seeds.join(', ')}
                    </p>
                  )}
                </article>
              </div>
            )}
            {seedIdResult.uncertainty_note && (
              <div className="alert info">{seedIdResult.uncertainty_note}</div>
            )}
          </div>
        )}
      </div>

      <div className="seed-layout">
        <form className="panel seed-form" onSubmit={createPlan}>
          <div className="panel-title">
            <div>
              <h3>Configure your seed</h3>
              <p>Complete plant onboarding &amp; transparent setup blueprint.</p>
            </div>
            <span className="step-number">01</span>
          </div>
          <div className="form-grid">
            <label className="field">
              <span>Seed name</span>
              <input required value={seed} onChange={e => setSeed(e.target.value)} placeholder="e.g. Tomato, Chilli, Coriander" maxLength={80} />
            </label>
            <label className="field">
              <span>Plant type</span>
              <input value={plantType} onChange={e => setPlantType(e.target.value)} placeholder="e.g. Vegetable, Herb, Flower" maxLength={80} />
            </label>
            <label className="field">
              <span>Pot or grow bag</span>
              <select value={container} onChange={e => setContainer(e.target.value)}>
                <option value="pot">Pot</option>
                <option value="grow bag">Grow bag</option>
                <option value="tray">Seed tray</option>
                <option value="garden bed">Garden bed</option>
              </select>
            </label>
            <label className="field">
              <span>Location</span>
              <select value={locationType} onChange={e => setLocationType(e.target.value)}>
                <option value="outdoor">Outdoor / Balcony</option>
                <option value="indoor">Indoor (bright window)</option>
              </select>
            </label>
            <label className="field">
              <span>Climate</span>
              <select value={climate} onChange={e => setClimate(e.target.value)}>
                <option value="warm">Warm / tropical</option>
                <option value="mild">Mild</option>
                <option value="cool">Cool</option>
              </select>
            </label>
            <label className="field">
              <span>Soil type</span>
              <select value={soilType} onChange={e => setSoilType(e.target.value)}>
                <option value="loamy">Sandy / Loamy</option>
                <option value="cocopeat">Cocopeat-based</option>
                <option value="garden">Garden soil (needs sand)</option>
              </select>
            </label>
            <label className="field">
              <span>Available sunlight</span>
              <select value={sunlight} onChange={e => setSunlight(e.target.value)}>
                <option value="6+ hours">6+ hours direct sun</option>
                <option value="3-5 hours">3–5 hours morning sun</option>
                <option value="indirect">Bright indirect light</option>
              </select>
            </label>
            <label className="field">
              <span>Seed sowing date</span>
              <input type="date" value={seedDate} onChange={e => setSeedDate(e.target.value)} />
            </label>
          </div>
          <label className="field">
            <span>Plan language</span>
            <select value={language} onChange={e => setLanguage(e.target.value)}>
              <option value="en-IN">English</option>
              <option value="ta-IN">தமிழ் (Tamil)</option>
            </select>
          </label>
          <button className="btn btn-primary seed-submit" disabled={busy}>
            {busy ? 'Creating blueprint…' : 'Generate growing blueprint'} <Sparkles size={16} />
          </button>
          {error && <div className="alert error" style={{ margin: '10px 0 0' }}>{error}</div>}
          <small className="muted">Guidance is rule-backed for home pots; adapt watering to local heat and drainage.</small>
        </form>

        {plan ? (
          <div className="seed-result">
            <div className="seed-result-head">
              <div>
                <span className="eyebrow">PERSONALIZED GROWING BLUEPRINT</span>
                <h3>{plan.headline}</h3>
              </div>
              <span className="confidence-pill">{plan.pot_diameter_cm} cm × {plan.pot_depth_cm} cm · ~{plan.soil_volume_liters} L</span>
            </div>

            <div className="seed-metrics">
              <Metric icon={<Ruler size={17} />} title={plan.labels.pot} value={`${plan.pot_diameter_cm} cm × ${plan.pot_depth_cm} cm`} />
              <Metric icon={<Droplets size={17} />} title={plan.labels.depth} value={`${plan.depth} · ${plan.spacing}`} />
              <Metric icon={<Lightbulb size={17} />} title={plan.labels.light} value={plan.light} />
            </div>

            <div className="panel" style={{ marginTop: 12, display: 'flex', flexWrap: 'wrap', gap: 14, justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <small className="muted">Seed date: <b>{plan.seed_date}</b> · Expected germination: <b>{plan.expected_germination_date}</b> ({plan.germination})</small>
                <div style={{ marginTop: 4 }}><span className="stage-tag">{plan.growth_stage}</span></div>
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                <select value={selectedPlantId} onChange={e => setSelectedPlantId(e.target.value)} style={{ width: 'auto', minWidth: 190 }}>
                  <option value="">Create new plant profile</option>
                  {plants.map(p => <option key={p.id} value={p.id}>Link to: {p.name}</option>)}
                </select>
                <button type="button" className="btn btn-primary" onClick={savePlanToMyPlants} disabled={savingOnboarding}>
                  <Sprout size={16} /> {savingOnboarding ? 'Saving…' : 'Save plan to My Plants'}
                </button>
              </div>
            </div>

            {/* SOIL & SAND RATIO BAR */}
            <div className="panel" style={{ marginTop: 12 }}>
              <div className="panel-title" style={{ marginBottom: 10 }}>
                <div>
                  <h3 style={{ fontSize: 16 }}>{plan.labels.mix}</h3>
                  <p>{plan.mix}</p>
                </div>
                <FlaskConical size={18} color="var(--sage)" />
              </div>
              <div className="soil-ratio-bar" aria-label="Soil mix ratio">
                <div style={{ width: `${mix.cocopeat_pct}%`, background: '#5b4636' }} title={`Cocopeat ${mix.cocopeat_pct}%`} />
                <div style={{ width: `${mix.compost_pct}%`, background: '#2b7a56' }} title={`Compost ${mix.compost_pct}%`} />
                <div style={{ width: `${mix.sand_pct}%`, background: '#d4a359' }} title={`River sand ${mix.sand_pct}%`} />
              </div>
              <div className="soil-legend">
                <span><i style={{ background: '#5b4636' }} /> Cocopeat {mix.cocopeat_pct}%</span>
                <span><i style={{ background: '#2b7a56' }} /> Compost {mix.compost_pct}%</span>
                <span><i style={{ background: '#d4a359' }} /> River Sand {mix.sand_pct}%</span>
              </div>
            </div>

            {/* SCROLL-TO-GROW INTERACTIVE JOURNEY */}
            <div className="scroll-journey" ref={journeyRef}>
              <div className="scroll-journey-sticky">
                <ScrollGrowthStage plan={plan} progress={scrollProgress} />
                <label className="stage-scrubber">
                  <span>Preview growth stage:</span>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.01"
                    value={scrollProgress}
                    onChange={e => setScrollProgress(Number(e.target.value))}
                  />
                </label>
              </div>
              <div className="scroll-journey-steps">
                {(plan.growth_stages || []).map((st, idx) => {
                  const activeStage = Math.min(4, Math.floor(scrollProgress * 4.99)) === idx
                  return (
                    <article
                      key={st.stage}
                      className={`journey-step-card ${activeStage ? 'is-active' : ''}`}
                      onClick={() => setScrollProgress(idx / 4)}
                    >
                      <span className="step-number">0{st.stage}</span>
                      <div>
                        <h4>{st.title}</h4>
                        <p>{st.detail}</p>
                      </div>
                    </article>
                  )
                })}
              </div>
            </div>

            {/* NEEDED VS NOT NEEDED */}
            <div className="seed-detail-grid" style={{ marginTop: 14 }}>
              <article>
                <CheckCircle2 size={18} color="var(--sage)" />
                <h4>What IS needed</h4>
                <ul className="compact-list">
                  {(plan.needed || []).map(item => <li key={item}>{item}</li>)}
                </ul>
              </article>
              <article>
                <XCircle size={18} color="var(--danger)" />
                <h4>What is NOT needed (Avoid)</h4>
                <ul className="compact-list">
                  {(plan.not_needed || []).map(item => <li key={item}>{item}</li>)}
                </ul>
              </article>
            </div>

            {/* FERTILIZER, MISTAKES & DISEASE PREVENTION */}
            <div className="seed-detail-grid" style={{ marginTop: 10 }}>
              <article>
                <Sparkles size={18} color="var(--sage)" />
                <h4>Fertilizer guidance</h4>
                <p>{plan.fertilizer_guidance}</p>
                <h4 style={{ marginTop: 12 }}>Disease prevention</h4>
                <ul className="compact-list">
                  {(plan.disease_prevention || []).map(item => <li key={item}>{item}</li>)}
                </ul>
              </article>
              <article>
                <AlertTriangle size={18} color="var(--amber)" />
                <h4>Common mistakes to avoid</h4>
                <ul className="compact-list">
                  {(plan.common_mistakes || []).map(item => <li key={item}>{item}</li>)}
                </ul>
              </article>
            </div>

            {/* FIRST 30-DAY CARE PLAN */}
            {plan.first_30_days?.length > 0 && (
              <div className="panel" style={{ marginTop: 12 }}>
                <div className="panel-title" style={{ marginBottom: 8 }}>
                  <div>
                    <h3 style={{ fontSize: 16 }}>First 30-day care plan</h3>
                    <p>Transparent milestone checklist from sowing to establishment.</p>
                  </div>
                  <ShieldCheck size={18} color="var(--sage)" />
                </div>
                <ul className="compact-list">
                  {plan.first_30_days.map(item => <li key={item}>{item}</li>)}
                </ul>
              </div>
            )}

            <div className="seed-water-note">
              <Droplets size={18} />
              <div>
                <b>{plan.labels.water}</b>
                <p>{plan.water} ({plan.frequency})</p>
              </div>
            </div>

            {/* SAVE TO CARE PLANNER */}
            <div className="seed-timeline">
              <h4>{plan.labels.timeline}</h4>
              {plan.timeline.map((step, index) => (
                <div key={step} className="seed-step">
                  <span>{String(index + 1).padStart(2, '0')}</span>
                  <p>{step}</p>
                </div>
              ))}
              <div className="seed-save-row">
                <select value={selectedPlantId} onChange={e => setSelectedPlantId(e.target.value)}>
                  <option value="">General reminder (no specific plant)</option>
                  {plants.map(p => <option key={p.id} value={p.id}>{p.name} — {p.plant_type}</option>)}
                </select>
                <button type="button" className="btn btn-outline" onClick={saveStepsToPlanner} disabled={savingTasks}>
                  <CalendarPlus size={16} /> {savingTasks ? 'Saving…' : 'Save steps to Care Planner'}
                </button>
              </div>
              {taskMessage && <div className="alert info" style={{ marginTop: 10 }}>{taskMessage}</div>}
            </div>

            <div className="alert info" style={{ marginTop: 14 }}>
              <b>Why this plan is honest:</b> {plan.assumption} {plan.disclaimer}
            </div>
          </div>
        ) : (
          <div className="seed-empty panel">
            <div className="seed-empty-icon"><Leaf size={28} /></div>
            <h3>Enter a seed to start the growth journey</h3>
            <p>
              Try <b>Tomato</b>, <b>Chilli</b>, or <b>Coriander</b> to see exact pot dimensions in cm,
              sand &amp; soil ratios, 30-day care plan, and the interactive scroll-to-harvest view.
            </p>
          </div>
        )}
      </div>

      <GuidedPlantingCoach
        plan={plan}
        seedName={seed}
        language={language}
        onSaveToMyPlants={plan ? savePlanToMyPlants : null}
        saving={savingOnboarding}
      />

      {savedPlans.length > 0 && (
        <div className="panel" style={{ marginTop: 22 }}>
          <div className="panel-title">
            <div>
              <h3>Plan History</h3>
              <p>Saved seed plans with pot type, soil mix, germination window, and care tasks</p>
            </div>
            <span className="stage-tag">{savedPlans.length} saved</span>
          </div>
          <div className="timeline">
            {savedPlans.slice(0, 10).map(item => (
              <div className="timeline-item" key={item.id} style={{ justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
                  <span className="timeline-dot" />
                  <div>
                    <b>{item.seed_name} ({item.plant_type}) — {item.pot_type || item.container}</b>
                    <p className="muted">
                      Soil: {item.soil_mix || item.soil_type} · Sun: {item.sunlight} · Germination: {item.germination_period || item.expected_germination_date} · Created: {item.created_at?.slice(0, 10)}
                    </p>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
                  {item.plan && Object.keys(item.plan).length > 0 && (
                    <button type="button" className="text-btn" onClick={() => setPlan(item.plan)}>Load</button>
                  )}
                  <button type="button" className="icon-btn danger" title="Delete seed plan" onClick={() => removeSavedPlan(item.id)}>
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
