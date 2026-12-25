import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, AlertCircle, CalendarPlus, Camera, CheckCircle2, ChevronRight,
  ClipboardList, FileText, Flower2, Leaf, LayoutDashboard, Plus,
  RefreshCw, Search, ShoppingBag, Sprout, Trash2, UploadCloud, Video, VideoOff, X,
  BrainCircuit, ShieldCheck, Mic, Volume2, VolumeX, Languages,
  Bot, Moon, SunMedium, Sparkles
} from 'lucide-react'
import { AIFriend, CarePlanner } from './AdvancedPanels'
import SeedPlanner from './SeedPlanner'
import GrowthDiary from './GrowthDiary'
import LiveVideoReport from './LiveVideoReport'
import PlantationMarket from './PlantationMarket'
import {
  BotanistAIIcon,
  EcoMarketBasketIcon,
  GardenCanopyIcon,
  GrowthJournalIcon,
  LeafScanIcon,
  LiveBioCamIcon,
  PottedPlantIcon,
  SeedSproutIcon,
  WateringScheduleIcon,
} from './NavIcons'
import { API_BASE, api, authHeaders, getAuthToken, localDateString, setAuthToken } from './api'
import { UI_COPY } from './i18n'

const SYMPTOMS = [
  'Yellow leaves',
  'Brown spots',
  'White powder',
  'Wilting',
  'Holes in leaves',
  'Black leaves'
]

function daysOld(dateString) {
  if (!dateString) return 0
  const start = new Date(`${dateString}T00:00:00`)
  return Math.max(0, Math.floor((new Date() - start) / 86400000))
}

function stageFor(days) {
  if (days < 8) return 'Seedling'
  if (days < 30) return 'Early growth'
  if (days < 75) return 'Vegetative'
  return 'Mature'
}

function App() {
  const [active, setActive] = useState('Dashboard')
  const [theme, setTheme] = useState(() => localStorage.getItem('plantcare-theme') || 'light')
  const [plants, setPlants] = useState([])
  const [dashboardStats, setDashboardStats] = useState(null)
  const [symbioticStats, setSymbioticStats] = useState(null)
  const [backendStatus, setBackendStatus] = useState('checking')
  const [systemHealth, setSystemHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [mobileMoreOpen, setMobileMoreOpen] = useState(false)

  const [selectedPlant, setSelectedPlant] = useState('')
  const [plantName, setPlantName] = useState('')
  const [plantType, setPlantType] = useState('')
  const [plantedOn, setPlantedOn] = useState(
    localDateString()
  )
  const [location, setLocation] = useState('')
  const [notes, setNotes] = useState('')

  const [scanFile, setScanFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [symptoms, setSymptoms] = useState([])
  const [analysis, setAnalysis] = useState(null)
  const [treatmentEntry, setTreatmentEntry] = useState(null)
  const [feedbackText, setFeedbackText] = useState('')
  const [feedbackLabel, setFeedbackLabel] = useState('')
  const [feedbackShare, setFeedbackShare] = useState(false)
  const [feedbackMessage, setFeedbackMessage] = useState('')
  const [compareResult, setCompareResult] = useState(null)
  const [scanning, setScanning] = useState(false)
  const [scanError, setScanError] = useState('')
  const [history, setHistory] = useState([])
  const [scanRecords, setScanRecords] = useState([])

  // Bilingual voice assistant & UI language
  const [language, setLanguage] = useState(() => localStorage.getItem('plantcare-lang') || 'en-IN')
  const [voiceLanguage, setVoiceLanguage] = useState(() => localStorage.getItem('plantcare-lang') || 'en-IN')
  const [isListening, setIsListening] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [voiceTranscript, setVoiceTranscript] = useState('')
  const [voiceStatus, setVoiceStatus] = useState(
    'Choose a language and use the microphone.'
  )
  const [cameraOpen, setCameraOpen] = useState(false)
  const [attentionOpacity, setAttentionOpacity] = useState(0.75)
  const [plannerSavedMsg, setPlannerSavedMsg] = useState('')
  const [user, setUser] = useState(null)
  const [authMode, setAuthMode] = useState('')
  const [authForm, setAuthForm] = useState({ username: '', email: '', password: '' })
  const [authError, setAuthError] = useState('')
  const [seedPlans, setSeedPlans] = useState([])
  const [userMode, setUserMode] = useState(() => localStorage.getItem('plantcare-mode') || 'beginner')
  const [plannerSeed, setPlannerSeed] = useState('')

  const recognitionRef = useRef(null)
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const copy = UI_COPY[language] || UI_COPY['en-IN']

  useEffect(() => {
    const label = analysis?.model_label || analysis?.predicted_disease
    if (!label || analysis?.analysis_type !== 'trained_image_classification') {
      setTreatmentEntry(null)
      return
    }
    api(`/treatment-library/${encodeURIComponent(label)}`)
      .then(setTreatmentEntry)
      .catch(() => setTreatmentEntry(null))
  }, [analysis])

  async function submitScanFeedback() {
    if (!analysis?.scan_id || !feedbackText.trim()) return
    try {
      const result = await api('/scan-feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scan_id: analysis.scan_id, feedback: feedbackText, suggested_label: feedbackLabel, share_opt_in: feedbackShare }),
      })
      setFeedbackMessage(result.message)
      setFeedbackText('')
      setFeedbackLabel('')
    } catch (e) { setFeedbackMessage(e.message) }
  }

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('plantcare-theme', theme)
  }, [theme])

  // A navigation click is a new user journey; never leave the next page
  // stranded at the previous page's scroll position.
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }, [active])

  // Stop any current speech before speaking a new response.
  function speakText(text, requestedLanguage = voiceLanguage) {
    if (!text || !text.trim()) return

    if (!('speechSynthesis' in window)) {
      setVoiceStatus('Speech output is not supported by this browser.')
      return
    }

    window.speechSynthesis.cancel()

    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = requestedLanguage
    utterance.rate = 0.92
    utterance.pitch = 1

    const voices = window.speechSynthesis.getVoices()
    const languagePrefix = requestedLanguage.toLowerCase().split('-')[0]

    const matchingVoice = voices.find(voice =>
      voice.lang.toLowerCase().startsWith(languagePrefix)
    )

    if (matchingVoice) {
      utterance.voice = matchingVoice
    } else if (requestedLanguage === 'ta-IN') {
      setVoiceStatus('Tamil text is ready; no Tamil voice is installed on this browser/OS.')
    }

    utterance.onstart = () => {
      setIsSpeaking(true)
      setVoiceStatus(
        requestedLanguage === 'ta-IN' ? 'பேசுகிறது…' : 'Speaking…'
      )
    }

    utterance.onend = () => {
      setIsSpeaking(false)
      setVoiceStatus(
        requestedLanguage === 'ta-IN'
          ? 'குரல் பதில் முடிந்தது.'
          : 'Voice response finished.'
      )
    }

    utterance.onerror = () => {
      setIsSpeaking(false)
      setVoiceStatus(
        'Could not play audio. Check your browser audio settings.'
      )
    }

    setVoiceStatus(
      matchingVoice || requestedLanguage !== 'ta-IN'
        ? (requestedLanguage === 'ta-IN' ? 'பேசுகிறது…' : 'Speaking…')
        : 'Tamil text is ready; attempting browser speech fallback…'
    )

    window.speechSynthesis.speak(utterance)
  }

  function stopVoiceOutput() {
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }

    setIsSpeaking(false)
    setVoiceStatus(
      voiceLanguage === 'ta-IN'
        ? 'குரல் நிறுத்தப்பட்டது.'
        : 'Voice playback stopped.'
    )
  }

  // Stop microphone recognition.
  function stopVoiceInput() {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // Recognition may already be stopped.
      }

      recognitionRef.current = null
    }

    setIsListening(false)
    setVoiceStatus(
      voiceLanguage === 'ta-IN'
        ? 'கேட்பது நிறுத்தப்பட்டது.'
        : 'Microphone listening stopped.'
    )
  }

  // Build a spoken summary from the latest AI analysis.
  function buildAnalysisSpeech(result, language = voiceLanguage) {
    if (!result) {
      return language === 'ta-IN'
        ? 'இதுவரை எந்த நோய் பரிசோதனையும் செய்யப்படவில்லை. Disease Check பகுதிக்குச் சென்று ஒரு இலைப் படத்தை பதிவேற்றுங்கள்.'
        : 'No disease analysis is available yet. Open Disease Check and upload a clear leaf image.'
    }

    const disease =
      result.predicted_disease ||
      result.status ||
      'No disease prediction available'

    const confidence =
      result.confidence != null
        ? `${result.confidence} percent`
        : ''

    const causes = Array.isArray(result.possible_causes)
      ? result.possible_causes.slice(0, 3).join('. ')
      : ''

    const actions = Array.isArray(result.actions)
      ? result.actions.slice(0, 4).join('. ')
      : ''

    const summary = result.summary || ''

    if (language === 'ta-IN') {
      return [
        'உங்கள் தாவரத்தின் செயற்கை நுண்ணறிவு பரிசோதனை முடிவு.',
        `கணிக்கப்பட்ட நோய்: ${disease}.`,
        confidence ? `மாதிரியின் நம்பிக்கை மதிப்பு ${confidence}.` : '',
        summary,
        causes ? `சாத்தியமான காரணங்கள்: ${causes}.` : '',
        actions ? `பரிந்துரைக்கப்படும் பராமரிப்பு: ${actions}.` : '',
        'இது ஒரு ஆரம்பகட்ட செயற்கை நுண்ணறிவு கணிப்பு மட்டுமே. உறுதிப்படுத்தப்பட்ட மருத்துவ அல்லது தாவர நோய் கண்டறிதல் அல்ல.'
      ].filter(Boolean).join(' ')
    }

    return [
      'Your plant disease analysis is complete.',
      `Predicted result: ${disease}.`,
      confidence ? `Model confidence: ${confidence}.` : '',
      summary,
      causes ? `Possible causes: ${causes}.` : '',
      actions ? `Suggested prevention and care: ${actions}.` : '',
      'This is a preliminary AI prediction and not a confirmed plant disease diagnosis.'
    ].filter(Boolean).join(' ')
  }

  // Basic bilingual plant-care question assistant.
  // This uses predefined answers and the current AI result.
  async function answerVoiceQuestion(question) {
    const q = question.toLowerCase()

    const asksForResult =
      /disease|result|diagnos|prediction|confidence|report|analysis|நோய்|முடிவு|கணிப்பு|அறிக்கை|பரிசோதனை/.test(q)

    const asksForPrevention =
      /prevent|prevention|protect|control|stop|avoid|தடுக்க|பாதுகாப்பு|கட்டுப்படுத்த/.test(q)

    const asksForCauses =
      /cause|causes|reason|why|कारण|காரணம்|ஏன்/.test(q)

    const asksForWater =
      /water|watering|irrigation|நீர்|தண்ணீர்|பாசனம்/.test(q)

    const asksForYellow =
      /yellow|yellowing|மஞ்சள்|மஞ்சளாக/.test(q)

    const asksForSpots =
      /spots|brown|black spot|புள்ளி|கரும்புள்ளி|பழுப்பு/.test(q)

    const asksForWilting =
      /wilt|wilting|dry|drooping|வாட|உலர/.test(q)

    const asksForCare =
      /care|help|suggestion|advice|healthy|பராமரிப்பு|உதவி|ஆலோசனை|ஆரோக்கியம்/.test(q)

    if (analysis && (asksForResult || asksForPrevention || asksForCauses)) {
      if (asksForPrevention) {
        const actions = Array.isArray(analysis.actions)
          ? analysis.actions.join('. ')
          : 'Monitor the plant regularly and keep the leaves clean.'

        const response = voiceLanguage === 'ta-IN'
          ? `பரிந்துரைக்கப்படும் தடுப்பு மற்றும் பராமரிப்பு முறைகள்: ${actions}`
          : `Here are the suggested prevention steps: ${actions}`

        speakText(response)
        return
      }

      if (asksForCauses) {
        const causes = Array.isArray(analysis.possible_causes)
          ? analysis.possible_causes.join('. ')
          : 'No specific causes are available in this analysis.'

        const response = voiceLanguage === 'ta-IN'
          ? `சாத்தியமான காரணங்கள்: ${causes}`
          : `Possible causes are: ${causes}`

        speakText(response)
        return
      }

      speakText(buildAnalysisSpeech(analysis))
      return
    }

    try {
      setVoiceStatus(voiceLanguage === 'ta-IN' ? 'பதில் உருவாக்கப்படுகிறது…' : 'Generating an AI answer…')
      const response = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question,
          language: voiceLanguage,
          disease_context: analysis,
          plant_context: activePlant || null,
        })
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Chat service unavailable')
      if (data.notice) setVoiceStatus(data.notice)
      speakText(data.answer)
      return
    } catch {
      setVoiceStatus('AI chat is unavailable. You can still use text guidance or try again later.')
    }

    let response = ''

    if (voiceLanguage === 'ta-IN') {
      if (asksForWater) {
        response =
          'தாவரத்திற்கு தண்ணீர் ஊற்றுவதற்கு முன்பு மண்ணின் மேற்பரப்பைச் சரிபார்க்கவும். மண் இன்னும் ஈரமாக இருந்தால் மீண்டும் தண்ணீர் ஊற்ற வேண்டாம். தண்ணீர் தேங்கி நிற்காமல் பார்த்துக்கொள்ளுங்கள்.'
      } else if (asksForYellow) {
        response =
          'இலைகள் மஞ்சளாக மாறுவதற்கு அதிக தண்ணீர், குறைந்த தண்ணீர், ஊட்டச்சத்து குறைபாடு அல்லது நோய் போன்றவை காரணமாக இருக்கலாம். மண்ணின் ஈரப்பதத்தையும் இலைகளின் நிலையும் சரிபார்க்கவும்.'
      } else if (asksForSpots) {
        response =
          'இலைகளில் பழுப்பு அல்லது கருப்பு புள்ளிகள் இருந்தால், பாதிக்கப்பட்ட இலைகளை கவனிக்கவும். இலைகளை அதிகமாக நனைக்க வேண்டாம். நோய் பரவுகிறதா என்று கண்காணிக்கவும்.'
      } else if (asksForWilting) {
        response =
          'தாவரம் வாடினால் மண்ணின் ஈரப்பதம், வடிகால் வசதி மற்றும் சூரிய ஒளியைச் சரிபார்க்கவும். மண் உலர்ந்திருந்தால் தேவையான அளவு தண்ணீர் கொடுக்கவும்.'
      } else if (asksForCare) {
        response =
          'தாவரத்தை ஆரோக்கியமாக வைத்திருக்க சரியான அளவு தண்ணீர், போதுமான வெளிச்சம், நல்ல காற்றோட்டம் மற்றும் சுத்தமான வளர்ச்சி சூழலை வழங்குங்கள். இலைகளை அடிக்கடி கவனியுங்கள்.'
      } else {
        response =
          'வணக்கம்! நான் PlantCare AI உதவியாளர். நோய் முடிவு, தடுப்பு முறைகள், தண்ணீர் பராமரிப்பு மற்றும் இலை அறிகுறிகள் பற்றி கேட்கலாம். Disease Check பகுதியில் படத்தை ஆய்வு செய்து முடிவைப் பெறலாம்.'
      }
    } else {
      if (asksForWater) {
        response =
          'Before watering, check the top layer of the soil. If it is still moist, avoid watering again. Make sure the pot has proper drainage and does not hold excess water.'
      } else if (asksForYellow) {
        response =
          'Yellow leaves may be caused by overwatering, underwatering, nutrient problems, or disease. Check the soil moisture and inspect whether the yellowing is spreading.'
      } else if (asksForSpots) {
        response =
          'Brown or black leaf spots may be related to fungal or bacterial problems, water stress, or other causes. Avoid wetting the leaves while watering and monitor the affected area.'
      } else if (asksForWilting) {
        response =
          'If your plant is wilting, check soil moisture, drainage, and sunlight. Water only when needed. Avoid keeping the roots in standing water.'
      } else if (asksForCare) {
        response =
          'For healthy plant growth, provide suitable light, appropriate watering, good drainage, and air circulation. Inspect leaves regularly for changes.'
      } else {
        response =
          'Hello! I am your PlantCare AI assistant. You can ask about plant disease results, prevention, watering, yellow leaves, brown spots, and wilting. Upload a leaf image in Disease Check to get an AI prediction.'
      }
    }

    speakText(response)
  }

  // Start Tamil or English microphone input.
  function startVoiceInput() {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition

    if (!SpeechRecognition) {
      setVoiceStatus(
        'Speech recognition is not supported. Please try the latest Google Chrome.'
      )
      return
    }

    if (isListening) return

    // Stop any previous recognition instance.
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // Ignore an already stopped instance.
      }
    }

    const recognition = new SpeechRecognition()
    recognitionRef.current = recognition

    recognition.lang = voiceLanguage
    recognition.continuous = false
    recognition.interimResults = false
    recognition.maxAlternatives = 1

    recognition.onstart = () => {
      setIsListening(true)
      setVoiceStatus(
        voiceLanguage === 'ta-IN'
          ? 'கேட்கிறது… இப்போது பேசுங்கள்.'
          : 'Listening… speak now.'
      )
    }

    recognition.onresult = event => {
      const transcript =
        event.results?.[0]?.[0]?.transcript || ''

      setVoiceTranscript(transcript)

      setVoiceStatus(
        voiceLanguage === 'ta-IN'
          ? 'உங்கள் கேள்வி பெறப்பட்டது.'
          : 'Your question was received.'
      )

      answerVoiceQuestion(transcript)
    }

    recognition.onerror = event => {
      const errorMessages = {
        'not-allowed': 'Microphone permission denied. Allow microphone access.',
        'no-speech': 'No speech detected. Please try again.',
        'audio-capture': 'No microphone was detected.',
        network: 'Speech recognition network error. Check your internet connection.'
      }

      setVoiceStatus(
        errorMessages[event.error] ||
        `Microphone error: ${event.error}. Please try again.`
      )

      setIsListening(false)
      recognitionRef.current = null
    }

    recognition.onend = () => {
      setIsListening(false)
      recognitionRef.current = null
    }

    try {
      recognition.start()
    } catch {
      setIsListening(false)
      recognitionRef.current = null
      setVoiceStatus('Could not start the microphone. Please try again.')
    }
  }

  function changeVoiceLanguage(nextLang) {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // Ignore recognition stop errors.
      }

      recognitionRef.current = null
    }

    setIsListening(false)
    stopVoiceOutput()
    setVoiceLanguage(nextLang)
    setLanguage(nextLang)
    localStorage.setItem('plantcare-lang', nextLang)

    setVoiceStatus(
      nextLang === 'ta-IN'
        ? 'தமிழ் மொழி தேர்ந்தெடுக்கப்பட்டது.'
        : 'English language selected.'
    )
  }

  function toggleAppLanguage() {
    const nextLang = language === 'en-IN' ? 'ta-IN' : 'en-IN'
    changeVoiceLanguage(nextLang)
  }

  function stopCamera() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop())
      streamRef.current = null
    }
    setCameraOpen(false)
  }

  async function startCamera() {
    setScanError('')
    if (!navigator.mediaDevices?.getUserMedia) {
      setScanError('Camera capture is not supported in this browser.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } },
        audio: false,
      })
      streamRef.current = stream
      setCameraOpen(true)
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream
        }
      }, 60)
    } catch {
      setScanError('Could not access camera. Check browser camera permission.')
    }
  }

  function captureCameraFrame() {
    const video = videoRef.current
    if (!video) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(blob => {
      if (!blob) return
      const file = new File([blob], `leaf-capture-${Date.now()}.jpg`, { type: 'image/jpeg' })
      if (preview) URL.revokeObjectURL(preview)
      setScanFile(file)
      setPreview(URL.createObjectURL(file))
      setAnalysis(null)
      setPlannerSavedMsg('')
      stopCamera()
    }, 'image/jpeg', 0.92)
  }

  // Clean up speech, camera, and image preview on unmount.
  useEffect(() => {
    return () => {
      stopCamera()
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop()
        } catch {
          // Ignore cleanup errors.
        }
      }

      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel()
      }
    }
  }, [])

  async function loadPlants() {
    setLoading(true)
    setError('')

    try {
      const res = await fetch(`${API_BASE}/plants`, { headers: authHeaders() })

      if (!res.ok) {
        throw new Error('Could not load plants. Check the backend.')
      }

      setPlants(await res.json())
    } catch (e) {
      setError(
        /failed to fetch|network/i.test(e.message || '')
          ? 'Backend server is offline or unreachable on port 8000. Start the FastAPI server and click Refresh.'
          : e.message
      )
    } finally {
      setLoading(false)
    }
  }

  async function checkBackendStatus() {
    try {
      const response = await fetch(`${API_BASE}/health`)
      if (response.ok) {
        setBackendStatus('ready')
        setSystemHealth(await response.json())
      } else {
        setBackendStatus('offline')
        setSystemHealth(null)
      }
    } catch {
      setBackendStatus('offline')
      setSystemHealth(null)
    }
  }

  async function loadDashboardStats() {
    try {
      const [res, sym] = await Promise.all([
        fetch(`${API_BASE}/analytics`, { headers: authHeaders() }),
        fetch(`${API_BASE}/symbiotic/sustainability`),
      ])
      if (res.ok) setDashboardStats(await res.json())
      if (sym.ok) setSymbioticStats(await sym.json())
    } catch {
      // The main plant list error remains the primary dashboard error state.
    }
  }

  async function loadSeedPlans() {
    try {
      setSeedPlans(await api('/seed-plans'))
    } catch {
      setSeedPlans([])
    }
  }

  async function exportAccountData() {
    try {
      const response = await fetch(`${API_BASE}/account/export`, { headers: authHeaders() })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Sign in to export account data.')
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `plantcare-export-${localDateString()}.json`
      link.click()
      URL.revokeObjectURL(link.href)
    } catch (e) { setError(e.message) }
  }

  async function deleteSeedPlanItem(planId) {
    if (!window.confirm('Delete this saved seed plan?')) return
    try {
      await api(`/seed-plans/${planId}`, { method: 'DELETE' })
      setSeedPlans(prev => prev.filter(item => item.id !== planId))
    } catch (e) {
      setError(e.message)
    }
  }

  async function checkSession() {
    if (!getAuthToken()) return
    try {
      const data = await api('/auth/me')
      if (data.authenticated) setUser(data.user)
      else setAuthToken('')
    } catch {
      setAuthToken('')
      setUser(null)
    }
  }

  useEffect(() => {
    checkSession().finally(() => {
      loadPlants()
      loadDashboardStats()
      loadSeedPlans()
    })
    checkBackendStatus()
  }, [])

  async function submitAuth(e) {
    e.preventDefault()
    setAuthError('')
    try {
      const path = authMode === 'register' ? '/auth/register' : '/auth/login'
      const body = authMode === 'register'
        ? { username: authForm.username, email: authForm.email, password: authForm.password }
        : { username_or_email: authForm.username || authForm.email, password: authForm.password }
      const data = await api(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      setAuthToken(data.access_token)
      setUser(data.user)
      setAuthMode('')
      setAuthForm({ username: '', email: '', password: '' })
      loadPlants()
      loadDashboardStats()
      loadSeedPlans()
    } catch (err) {
      setAuthError(err.message)
    }
  }

  function logoutUser() {
    setAuthToken('')
    setUser(null)
    setSelectedPlant('')
    setHistory([])
    setScanRecords([])
    loadPlants()
    loadDashboardStats()
    loadSeedPlans()
  }

  async function registerPlant(e) {
    e.preventDefault()
    setError('')

    try {
      const res = await fetch(`${API_BASE}/plants`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          name: plantName,
          plant_type: plantType,
          planted_on: plantedOn,
          location,
          notes
        })
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || 'Unable to register plant.')
      }

      setPlants(prev => [data, ...prev])
      setPlantName('')
      setPlantType('')
      setLocation('')
      setNotes('')
      setShowForm(false)
      setActive('My Plants')
      loadDashboardStats()
    } catch (e) {
      setError(e.message)
    }
  }

  async function deletePlant(id) {
    if (!window.confirm('Delete this plant profile and its care history?')) {
      return
    }

    try {
      const res = await fetch(`${API_BASE}/plants/${id}`, {
        method: 'DELETE',
        headers: authHeaders(),
      })

      if (!res.ok) {
        throw new Error('Could not delete plant.')
      }

      setPlants(prev => prev.filter(p => p.id !== id))

      if (String(selectedPlant) === String(id)) {
        setSelectedPlant('')
        setAnalysis(null)
        setHistory([])
        setScanRecords([])
      }
      loadDashboardStats()
    } catch (e) {
      setError(e.message)
    }
  }

  function handleScanImage(e) {
    const file = e.target.files?.[0]
    if (!file) return

    setScanError('')
    setAnalysis(null)

    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setScanError('Please choose a JPG, PNG, or WEBP image.')
      e.target.value = ''
      return
    }

    if (file.size > 5 * 1024 * 1024) {
      setScanError('Please choose an image smaller than 5 MB.')
      e.target.value = ''
      return
    }

    if (preview) {
      URL.revokeObjectURL(preview)
    }

    setScanFile(file)
    setPreview(URL.createObjectURL(file))
  }

  function clearScan() {
    if (preview) {
      URL.revokeObjectURL(preview)
    }

    setScanFile(null)
    setPreview('')
    setAnalysis(null)
    setCompareResult(null)
    setScanError('')
    setSymptoms([])
  }

  async function runCompareAnalysis() {
    if (!scanFile) {
      setScanError('Please upload a plant image first.')
      return
    }
    setScanning(true)
    setScanError('')
    setCompareResult(null)
    const form = new FormData()
    form.append('file', scanFile)
    form.append('language', language)
    if (selectedPlant) form.append('plant_id', selectedPlant)
    try {
      const res = await fetch(`${API_BASE}/analyze-image-compare`, { method: 'POST', headers: authHeaders(), body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Comparison failed.')
      setCompareResult(data)
    } catch (e) {
      setScanError(e.message)
    } finally {
      setScanning(false)
    }
  }

  async function runAnalysis() {
    if (!scanFile) {
      setScanError('Please upload a plant image first.')
      return
    }

    setScanning(true)
    setScanError('')
    setAnalysis(null)
    setPlannerSavedMsg('')
    stopVoiceOutput()

    const form = new FormData()
    form.append('file', scanFile)
    form.append('symptoms', symptoms.join(','))
    form.append('language', language)

    if (selectedPlant) {
      form.append('plant_id', selectedPlant)
    }

    try {
      const res = await fetch(`${API_BASE}/analyze-image`, {
        method: 'POST',
        headers: authHeaders(),
        body: form
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || 'Analysis failed.')
      }

      setAnalysis(data)

      // Automatically speak the new analysis result.
      const spokenResult = buildAnalysisSpeech(data, voiceLanguage)
      speakText(spokenResult)

      if (selectedPlant) {
        await Promise.all([loadHistory(selectedPlant), loadScans(selectedPlant)])
      }
      loadDashboardStats()
    } catch (e) {
      const isNetworkErr = e?.name === 'TypeError' || /failed to fetch|networkerror/i.test(e?.message || '')
      setScanError(
        isNetworkErr ? `${e.message} Make sure the backend is running on port 8000.` : e.message
      )
    } finally {
      setScanning(false)
    }
  }

  async function runOfflineAnalysis() {
    if (!scanFile) {
      setScanError('Please upload a plant image first.')
      return
    }
    setScanning(true)
    setScanError('')
    setPlannerSavedMsg('')
    const form = new FormData()
    form.append('file', scanFile)
    form.append('language', language)
    if (selectedPlant) form.append('plant_id', selectedPlant)
    try {
      const res = await fetch(`${API_BASE}/analyze-image-offline`, { method: 'POST', headers: authHeaders(), body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Offline analysis failed.')
      setAnalysis(data)
      if (selectedPlant) {
        await Promise.all([loadHistory(selectedPlant), loadScans(selectedPlant)])
      }
      loadDashboardStats()
    } catch (e) {
      if (preview && /fetch|network/i.test(e.message || '')) {
        const img = new Image()
        img.src = preview
        await new Promise(resolve => { img.onload = resolve; img.onerror = resolve })
        const canvas = document.createElement('canvas')
        canvas.width = 64; canvas.height = 64
        const ctx = canvas.getContext('2d')
        ctx.drawImage(img, 0, 0, 64, 64)
        const pixels = ctx.getImageData(0, 0, 64, 64).data
        let green = 0, brownYellow = 0
        for (let i = 0; i < pixels.length; i += 4) {
          const [r, g, b] = [pixels[i], pixels[i + 1], pixels[i + 2]]
          if (g > r + 12 && g > b + 12) green++
          else if (r > 90 && g > 60 && b < g) brownYellow++
        }
        const total = 64 * 64
        const greenPct = Math.round((green / total) * 100)
        const stressPct = Math.round((brownYellow / total) * 100)
        setAnalysis({
          analysis_type: 'browser_offline_fallback',
          status: stressPct > 20 ? 'Possible leaf stress (browser fallback)' : 'Healthy-looking foliage (browser fallback)',
          urgency: 'Monitor closely',
          summary: `Backend unreachable. In-browser visual check found ~${greenPct}% green foliage and ~${stressPct}% yellow/brown tones.`,
          possible_causes: ['In-browser color heuristic only; this is not the MobileNetV2/TFLite disease model.'],
          actions: ['Reconnect to the backend when available for full leaf classification.', 'Inspect leaf undersides and soil moisture.'],
          disclaimer: 'Browser-only fallback screening while backend is offline; not a confirmed diagnosis.',
        })
      } else {
        setScanError(e.message)
      }
    } finally {
      setScanning(false)
    }
  }

  async function saveAnalysisToPlanner() {
    if (!analysis?.actions?.length) return
    setPlannerSavedMsg('')
    try {
      const tasks = analysis.actions.slice(0, 4).map((action, index) => ({
        title: action.slice(0, 115),
        category: 'General care',
        due_on: localDateString(index),
        recurrence: 'none',
      }))
      const data = await api('/care-tasks/bulk', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plant_id: selectedPlant ? Number(selectedPlant) : null,
          tasks,
        }),
      })
      setPlannerSavedMsg(`Added ${data.created?.length || tasks.length} step(s) to Care Planner.`)
      loadDashboardStats()
    } catch (e) {
      setScanError(e.message)
    }
  }

  async function loadHistory(id) {
    setHistory([])
    if (!id) {
      return
    }

    try {
      const res = await fetch(`${API_BASE}/plants/${id}/history`)

      if (res.ok) {
        setHistory(await res.json())
      }
    } catch {
      setHistory([])
    }
  }

  async function loadScans(id) {
    setScanRecords([])
    if (!id) {
      return
    }
    try {
      const res = await fetch(`${API_BASE}/plants/${id}/scans`)
      setScanRecords(res.ok ? await res.json() : [])
    } catch {
      setScanRecords([])
    }
  }

  useEffect(() => {
    loadHistory(selectedPlant)
    loadScans(selectedPlant)
  }, [selectedPlant])

  // Release the image preview URL when it changes or the app unmounts.
  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview)
      }
    }
  }, [preview])

  const filteredPlants = useMemo(
    () =>
      plants.filter(p =>
        `${p.name} ${p.plant_type}`
          .toLowerCase()
          .includes(query.toLowerCase())
      ),
    [plants, query]
  )

  const activePlant = plants.find(
    p => String(p.id) === String(selectedPlant)
  )

  const navGroups = [
    {
      label: 'OVERVIEW & CARE',
      items: [
        { name: 'Dashboard', icon: GardenCanopyIcon },
        { name: 'My Plants', icon: PottedPlantIcon },
        { name: 'Care Planner', icon: WateringScheduleIcon },
        { name: 'Growth Diary', icon: GrowthJournalIcon },
        { name: 'Care History', icon: GrowthJournalIcon },
      ],
    },
    {
      label: 'DIAGNOSTICS',
      items: [
        { name: 'Disease Check', icon: LeafScanIcon },
        { name: 'Live Video Check', icon: LiveBioCamIcon },
      ],
    },
    {
      label: 'GROW & SHOP',
      items: [
        { name: 'Seed Planner', icon: SeedSproutIcon },
        { name: 'GrowMart AI', icon: EcoMarketBasketIcon },
        { name: 'AI Friend', icon: BotanistAIIcon },
      ],
    },
  ]

  return (
    <div className={`app-shell theme-${theme}`}>
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="brand">
          <div className="brand-mark">
            <Leaf size={20} />
          </div>
          <div>
            <b>PlantCare AI</b>
            <small>Botanical Screening Studio</small>
          </div>
        </div>

        {navGroups.map(group => (
          <div className="nav-group" key={group.label}>
            <div className="nav-label">{group.label}</div>
            <nav>
              {group.items.map(item => (
                <button
                  key={item.name}
                  className={`nav-item ${active === item.name ? 'active' : ''}`}
                  aria-label={copy.nav[item.name] || item.name}
                  title={copy.nav[item.name] || item.name}
                  aria-current={active === item.name ? 'page' : undefined}
                  onClick={() => setActive(item.name)}
                >
                  <item.icon size={17} />
                  <span>{copy.nav[item.name] || item.name}</span>

                  {active === item.name && (
                    <ChevronRight size={15} className="nav-arrow" />
                  )}
                </button>
              ))}
            </nav>
          </div>
        ))}

        <div className="sidebar-bottom">
          <div className="tip-icon">
            <Flower2 size={20} />
          </div>
          <b>A little care every day</b>
          <p>Healthy plants begin with small, consistent steps.</p>
        </div>

        <div className="sidebar-foot">
          PLANTCARE AI · PROJECT EDITION
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <span className="eyebrow">{copy.eyebrow}</span>
            <h1>{copy.nav[active] || active}</h1>
          </div>

          <div className="top-actions">
            <span
              className="status-pill"
              title={`Backend: ${backendStatus} · Gemini AI: ${systemHealth?.gemini_configured ? 'Configured' : 'Fallback'}`}
            >
              <span className={`status-dot ${backendStatus === 'offline' ? 'offline' : ''}`} />
              <span>{backendStatus === 'checking' ? copy.checkingSystem : backendStatus === 'ready' ? copy.systemReady : copy.backendOffline}</span>
            </span>

            <button
              className="btn btn-outline"
              style={{ padding: '7px 11px', fontSize: 11 }}
              title="Toggle Beginner / Expert mode"
              aria-label="Toggle Beginner or Expert mode"
              onClick={() => {
                const next = userMode === 'beginner' ? 'expert' : 'beginner'
                setUserMode(next)
                localStorage.setItem('plantcare-mode', next)
              }}
            >
              {userMode === 'beginner' ? copy.beginner : copy.expert}
            </button>

            <button
              className="btn btn-outline"
              style={{ padding: '7px 11px', fontSize: 11 }}
              title="Switch English / Tamil"
              onClick={toggleAppLanguage}
            >
              <Languages size={14} /> {language === 'ta-IN' ? 'தமிழ்' : 'EN'}
            </button>

            {user ? (
              <button className="btn btn-outline" style={{ padding: '7px 11px', fontSize: 11 }} onClick={logoutUser} title="Sign out">
                {user.username} · {copy.signOut}
              </button>
            ) : (
              <button className="btn btn-outline" style={{ padding: '7px 11px', fontSize: 11 }} onClick={() => { setAuthError(''); setAuthMode('login') }}>
                {copy.signIn}
              </button>
            )}

            <button
              className="icon-btn"
              title="Refresh plants"
              aria-label="Refresh plants and system status"
              onClick={() => { loadPlants(); loadDashboardStats(); checkBackendStatus() }}
            >
              <RefreshCw size={17} />
            </button>
            <button
              className="icon-btn theme-toggle"
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
              aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
              onClick={() => setTheme(value => value === 'light' ? 'dark' : 'light')}
            >
              {theme === 'light' ? <Moon size={17} /> : <SunMedium size={17} />}
            </button>
          </div>
        </header>

        {error && (
          <div className="alert error">
            <AlertCircle size={18} />
            {error}
            <button onClick={() => setError('')}>
              <X size={16} />
            </button>
          </div>
        )}

        {/* DASHBOARD */}
        {active === 'Dashboard' && (
          <section className="page-content">
            <div className="welcome">
              <div>
                <span className="eyebrow light">
                  BOTANICAL FIELD LAB · SCREENING WORKSPACE
                </span>

                <h2>
                  {copy.welcomeTitle1}
                  <br />
                  <em>{copy.welcomeTitle2}</em>
                </h2>

                <p>
                  {copy.welcomeSub}
                </p>

                <div className="hero-actions">
                  <button
                    className="btn btn-light"
                    onClick={() => setActive('Disease Check')}
                  >
                    <Camera size={16} /> Scan a leaf
                  </button>
                  <button
                    className="btn btn-ghost-light"
                    onClick={() => {
                      setShowForm(true)
                      setActive('My Plants')
                    }}
                  >
                    <Plus size={16} /> {plants.length ? copy.addPlant : copy.addFirstPlant}
                  </button>
                  <button
                    className="btn btn-ghost-light"
                    onClick={() => setActive('Seed Planner')}
                  >
                    <Flower2 size={16} /> {copy.nav['Seed Planner']}
                  </button>
                  <button className="btn btn-ghost-light" onClick={exportAccountData}>Export my data</button>
                </div>
              </div>

              <div className="lab-telemetry">
                <div className="lab-telemetry-head">
                  <span>SYSTEM &amp; AI STATUS</span>
                  <span>{backendStatus === 'ready' ? 'ONLINE' : 'OFFLINE'}</span>
                </div>
                <div className="lab-telemetry-grid">
                  <div className="lab-cell">
                    <span>Disease classifier</span>
                    <b>{systemHealth?.ai_model_loaded ? `${systemHealth.model_classes} classes` : 'Checking'}</b>
                  </div>
                  <div className="lab-cell">
                    <span>Gemini AI key</span>
                    <b>{systemHealth?.gemini_configured ? 'Configured' : 'Fallback'}</b>
                  </div>
                  <div className="lab-cell">
                    <span>API protection</span>
                    <b>{systemHealth?.api_key_protection ? 'X-API-Key' : 'Local dev'}</b>
                  </div>
                  <div className="lab-cell">
                    <span>Due care tasks</span>
                    <b>{dashboardStats?.pending_due_tasks ?? 0}</b>
                  </div>
                </div>
              </div>
            </div>

            <div className="stat-grid">
              <Stat
                icon={<Sprout />}
                label={copy.registeredPlants}
                value={dashboardStats?.total_plants ?? plants.length}
                tone="green"
              />

              <Stat
                icon={<Activity />}
                label={copy.possibleDiseaseScans}
                value={dashboardStats?.possible_disease_predictions ?? 0}
                tone="orange"
              />

              <Stat
                icon={<ClipboardList />}
                label={copy.totalImageScans}
                value={dashboardStats?.total_scans ?? 0}
                tone="purple"
              />

              <Stat
                icon={<CheckCircle2 />}
                label={copy.pendingDueTasks}
                value={dashboardStats?.pending_due_tasks ?? 0}
                tone="green"
              />
              <Stat
                icon={<CheckCircle2 />}
                label="Care completion"
                value={dashboardStats?.care_completion_rate == null ? '—' : `${dashboardStats.care_completion_rate}%`}
                tone="purple"
              />
            </div>

            <VoiceAssistant
              language={voiceLanguage}
              setLanguage={changeVoiceLanguage}
              listening={isListening}
              speaking={isSpeaking}
              transcript={voiceTranscript}
              status={voiceStatus}
              onListen={startVoiceInput}
              onSpeak={() => speakText(buildAnalysisSpeech(analysis))}
              onStop={stopVoiceOutput}
              onStopListening={stopVoiceInput}
            />

            <div className="dashboard-split">
              <div>
                <div className="section-heading">
                  <div>
                    <h3>{copy.yourPlants}</h3>
                    <p>Quick view of your registered plants</p>
                  </div>

                  <button
                    className="text-btn"
                    onClick={() => setActive('My Plants')}
                  >
                    {copy.viewAll} <ChevronRight size={16} />
                  </button>
                </div>

                {loading ? (
                  <p className="muted">Loading your plants…</p>
                ) : plants.length ? (
                  <div className="plant-grid">
                    {plants.slice(0, 4).map(p => (
                      <PlantCard
                        key={p.id}
                        plant={p}
                        onOpen={() => {
                          setSelectedPlant(String(p.id))
                          setActive('Care History')
                        }}
                        onScan={() => {
                          setSelectedPlant(String(p.id))
                          setActive('Disease Check')
                        }}
                        onDelete={() => deletePlant(p.id)}
                      />
                    ))}
                  </div>
                ) : (
                  <EmptyState text="No plants added yet. Register a plant to begin tracking its care journey." />
                )}
              </div>

              <div className="panel">
                <div className="panel-title">
                  <div>
                    <h3>Recent screening activity</h3>
                    <p>Latest leaf checks recorded in SQLite</p>
                  </div>
                </div>
                {dashboardStats?.recent_scans?.length ? (
                  <div className="timeline">
                    {dashboardStats.recent_scans.slice(0, 5).map(scan => (
                      <div className="timeline-item" key={scan.id}>
                        <span className="timeline-dot" />
                        <div>
                          <b>{scan.predicted_disease || scan.status}</b>
                          <p className="muted">
                            {scan.confidence != null ? `${scan.confidence}% · ` : ''}
                            {scan.created_at?.slice(0, 16).replace('T', ' ')}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted">No scans recorded yet. Run a Disease Check to see screening activity here.</p>
                )}
              </div>
            </div>
          </section>
        )}

        {/* MY PLANTS */}
        {active === 'My Plants' && (
          <section className="page-content">
            <div className="section-heading page-heading">
              <div>
                <h3>Your plant collection</h3>
                <p>
                  Register plants and keep their growth details together.
                </p>
              </div>

              <button
                className="btn btn-primary"
                onClick={() => setShowForm(v => !v)}
              >
                <Plus size={17} /> Register plant
              </button>
            </div>

            {showForm && (
              <form className="panel form-panel" onSubmit={registerPlant}>
                <div className="panel-title">
                  <div>
                    <h3>New plant profile</h3>
                    <p>Enter the basic details of your plant.</p>
                  </div>

                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => setShowForm(false)}
                  >
                    <X size={18} />
                  </button>
                </div>

                <div className="form-grid">
                  <Field label="Plant name">
                    <input
                      required
                      maxLength="80"
                      value={plantName}
                      onChange={e => setPlantName(e.target.value)}
                      placeholder="e.g. Balcony Tomato"
                    />
                  </Field>

                  <Field label="Plant type">
                    <input
                      required
                      maxLength="80"
                      value={plantType}
                      onChange={e => setPlantType(e.target.value)}
                      placeholder="e.g. Tomato"
                    />
                  </Field>

                  <Field label="Planting date">
                    <input
                      required
                      type="date"
                      value={plantedOn}
                      onChange={e => setPlantedOn(e.target.value)}
                      max={localDateString()}
                    />
                  </Field>

                  <Field label="Plant location">
                    <input
                      value={location}
                      onChange={e => setLocation(e.target.value)}
                      placeholder="e.g. Balcony"
                    />
                  </Field>

                  <div className="full">
                    <Field label="Notes">
                      <textarea
                        value={notes}
                        onChange={e => setNotes(e.target.value)}
                        placeholder="Any details you want to remember…"
                        rows="3"
                      />
                    </Field>
                  </div>
                </div>

                <div className="form-actions">
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() => setShowForm(false)}
                  >
                    Cancel
                  </button>

                  <button className="btn btn-primary" type="submit">
                    <CheckCircle2 size={17} /> Save plant
                  </button>
                </div>
              </form>
            )}

            <div className="search-row">
              <div className="search-box">
                <Search size={17} />

                <input
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                  placeholder="Search plants…"
                />
              </div>

              <span className="muted">
                {filteredPlants.length} plants
              </span>
            </div>

            {loading ? (
              <p className="muted">Loading…</p>
            ) : filteredPlants.length ? (
              <div className="plant-grid">
                {filteredPlants.map(p => (
                  <PlantCard
                    key={p.id}
                    plant={p}
                    seedPlan={seedPlans.find(sp => sp.plant_id === p.id)}
                    onOpen={() => {
                      setSelectedPlant(String(p.id))
                      setActive('Care History')
                    }}
                    onScan={() => {
                      setSelectedPlant(String(p.id))
                      setActive('Disease Check')
                    }}
                    onDelete={() => deletePlant(p.id)}
                  />
                ))}
              </div>
            ) : (
              <EmptyState
                text={
                  query
                    ? 'No plants match your search.'
                    : 'No plants registered. Use “Register plant” to add one.'
                }
              />
            )}

            <div className="panel" style={{ marginTop: 24 }}>
              <div className="panel-title">
                <div>
                  <h3>Saved Seed Plans</h3>
                  <p>Seed-to-plant blueprints linked to your plant profiles</p>
                </div>
                <button type="button" className="text-btn" onClick={() => setActive('Seed Planner')}>
                  New seed plan <ChevronRight size={15} />
                </button>
              </div>
              {seedPlans.length ? (
                <div className="timeline">
                  {seedPlans.map(sp => (
                    <div className="timeline-item" key={sp.id} style={{ justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
                        <span className="timeline-dot" />
                        <div>
                          <b>{sp.seed_name} ({sp.plant_type}) · {sp.pot_type || sp.container}</b>
                          <p className="muted">
                            Climate: {sp.climate} · Soil: {sp.soil_mix || sp.soil_type} · Sunlight: {sp.sunlight} · Germination: {sp.germination_period || sp.expected_germination_date}
                          </p>
                          <small className="muted">
                            Water: {sp.water_guidance || 'Check top soil moisture'} · Created: {sp.created_at?.slice(0, 10)}
                          </small>
                        </div>
                      </div>
                      <button type="button" className="icon-btn danger" title="Delete seed plan" onClick={() => deleteSeedPlanItem(sp.id)}>
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">No saved seed plans yet. Generate one in Seed Planner and click “Save plan to My Plants”.</p>
              )}
            </div>
          </section>
        )}

        {/* DISEASE CHECK VOICE ASSISTANT */}
        {/* AI DISEASE CHECK */}
        {active === 'Disease Check' && (
          <section className="page-content scan-layout">
            <div className="scan-intro">
              <span className="eyebrow">
                AI-POWERED PLANT ANALYSIS
              </span>

              <h2>
                Detect plant diseases
                <br />
                <em>from leaf images.</em>
              </h2>

              <p>
                Upload a clear leaf photo to receive an AI disease prediction,
                confidence score, and prevention recommendations.
                You can also select visible symptoms for additional guidance.
              </p>

              <div className="notice">
                <BrainCircuit size={20} />
                <span>
                  Image classification is available when the trained model
                  is installed and loaded by the backend.
                </span>
              </div>

              <div className="notice">
                <ShieldCheck size={20} />
                <span>
                  AI predictions are preliminary guidance, not confirmed
                  plant disease diagnoses.
                </span>
              </div>
            </div>

            <div className="panel scan-panel">
              <div className="panel-title">
                <div>
                  <h3>New AI disease check</h3>
                  <p>JPG, PNG, WEBP · Maximum 5 MB</p>
                </div>

                <div className="step-number">01</div>
              </div>

              <Field label="Choose plant (optional)">
                <select
                  value={selectedPlant}
                  onChange={e => {
                    setSelectedPlant(e.target.value)
                    setAnalysis(null)
                  }}
                >
                  <option value="">General plant check</option>

                  {plants.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.name} — {p.plant_type}
                    </option>
                  ))}
                </select>
              </Field>

              <label className={`upload-zone ${preview ? 'has-image' : ''} ${scanning ? 'is-scanning' : ''}`}>
                {preview ? (
                  <>
                    <img src={preview} alt="Selected plant preview" />
                    <span className="image-overlay">Change image</span>
                  </>
                ) : (
                  <>
                    <div className="upload-icon">
                      <UploadCloud size={25} />
                    </div>

                    <b>Upload your plant leaf image</b>
                    <span>Click to browse your device</span>
                    <small>Use a clear photo in natural light</small>
                  </>
                )}

                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={handleScanImage}
                  hidden
                />
              </label>

              {preview && (
                <button
                  className="remove-image"
                  onClick={clearScan}
                  type="button"
                >
                  <Trash2 size={15} /> Remove image
                </button>
              )}

              <div className="camera-controls">
                {!cameraOpen ? (
                  <button type="button" className="btn btn-outline" onClick={startCamera}>
                    <Video size={16} /> Use live camera
                  </button>
                ) : (
                  <div className="camera-box">
                    <video ref={videoRef} autoPlay playsInline muted />
                    <div className="camera-frame-guide">Center one leaf inside the frame</div>
                    <div className="camera-actions">
                      <button type="button" className="btn btn-primary" onClick={captureCameraFrame}>
                        <Camera size={16} /> Capture leaf
                      </button>
                      <button type="button" className="btn btn-outline" onClick={stopCamera}>
                        <VideoOff size={16} /> Close camera
                      </button>
                    </div>
                  </div>
                )}
              </div>

              <div className="symptom-heading">
                <b>Visible symptoms (optional)</b>
                <span>Select all that apply</span>
              </div>

              <div className="symptom-grid">
                {SYMPTOMS.map(s => (
                  <button
                    type="button"
                    key={s}
                    onClick={() =>
                      setSymptoms(prev =>
                        prev.includes(s)
                          ? prev.filter(x => x !== s)
                          : [...prev, s]
                      )
                    }
                    className={`symptom-chip ${
                      symptoms.includes(s) ? 'selected' : ''
                    }`}
                  >
                    {symptoms.includes(s) && (
                      <CheckCircle2 size={14} />
                    )}
                    {s}
                  </button>
                ))}
              </div>

              {scanError && (
                <div className="alert error">
                  <AlertCircle size={17} />
                  {scanError}
                </div>
              )}

              <button
                className="btn btn-primary scan-button"
                disabled={scanning || !scanFile}
                onClick={runAnalysis}
              >
                {scanning ? (
                  <>
                    <RefreshCw size={17} className="spin" />
                    Analysing image…
                  </>
                ) : (
                  <>
                    <BrainCircuit size={17} />
                    Analyse plant image
                  </>
                )}
              </button>

              <button
                className="btn btn-outline scan-button"
                disabled={scanning || !scanFile}
                onClick={runOfflineAnalysis}
                type="button"
              >
                Run offline model
              </button>

              <button
                className="btn btn-outline scan-button"
                disabled={scanning || !scanFile}
                onClick={runCompareAnalysis}
                type="button"
              >
                Compare Online vs. Offline
              </button>

              {!scanFile && (
                <small className="muted" style={{ display: 'block', marginTop: 8 }}>
                  Attach a leaf photo above to enable online, offline, and comparison screening.
                </small>
              )}

              {activePlant && !/(tomato|potato)/i.test(`${activePlant.name} ${activePlant.plant_type}`) && (
                <div className="alert info" style={{ marginTop: 10 }}>
                  Note: The bundled classifier is trained only on Tomato and Potato leaf classes; results for {activePlant.plant_type} are screening-only.
                </div>
              )}

              {compareResult && (
                <div className="result-card" style={{ marginTop: 14 }}>
                  <div className="result-top">
                    <div>
                      <span className="eyebrow">ONLINE VS. OFFLINE COMPARISON</span>
                      <h3>{compareResult.agreement ? 'Models agree' : 'Models differ / low confidence'}</h3>
                    </div>
                    <span className="result-pill">{compareResult.agreement ? 'Consistent' : 'Review advised'}</span>
                  </div>
                  <p>{compareResult.summary}</p>
                  <div className="seed-detail-grid" style={{ marginTop: 10 }}>
                    <article>
                      <h4>Online (Keras)</h4>
                      <p><b>{compareResult.online.predicted_disease}</b></p>
                      <small className="muted">Confidence: {compareResult.online.confidence}% · Margin: {compareResult.online.prediction_margin}% · Reliability: {compareResult.online.reliability}</small>
                    </article>
                    <article>
                      <h4>Offline (TFLite)</h4>
                      <p><b>{compareResult.offline.predicted_disease}</b></p>
                      <small className="muted">Confidence: {compareResult.offline.confidence}% · Margin: {compareResult.offline.prediction_margin}% · Reliability: {compareResult.offline.reliability}</small>
                    </article>
                  </div>
                </div>
              )}

              {/* AI RESULT */}
              {analysis && (
                <div className="result-card">
                  <div className="result-top">
                    <div>
                      <span className="eyebrow">{analysis.result_category || 'ANALYSIS RESULT'}</span>
                      <h3>{analysis.status}</h3>
                    </div>

                    <span className="result-pill">
                      {analysis.urgency}
                    </span>
                  </div>

                  {/* PLANT COMPATIBILITY RESULT */}
                  {analysis.plant_type_match === true && (
                    <div className="compatibility-message compatibility-success">
                      <CheckCircle2 size={20} />

                      <div>
                        <b>Plant type matched</b>
                        <p>
                          Selected plant ({analysis.selected_plant_type})
                          matches the plant type predicted by the AI model.
                        </p>
                      </div>
                    </div>
                  )}

                  {analysis.plant_type_match === false && (
                    <div className="compatibility-message compatibility-error">
                      <AlertCircle size={20} />

                      <div>
                        <b>Plant type mismatch detected</b>
                        <p>{analysis.plant_type_warning}</p>

                        <small>
                          Please upload the correct plant image before relying
                          on this prediction.
                        </small>
                      </div>
                    </div>
                  )}

                  {analysis.vision_screening && (
                    <div className="alert info" style={{ marginTop: 10 }}>
                      <BrainCircuit size={17} />
                      <div>
                        <b>Multi-Crop AI Vision Inspection ({analysis.selected_plant_type})</b>
                        <p style={{ margin: '4px 0 0', whiteSpace: 'pre-line' }}>{analysis.vision_screening}</p>
                      </div>
                    </div>
                  )}

                  {analysis.plant_type_match === null &&
                    analysis.selected_plant_type &&
                    analysis.analysis_type === 'trained_image_classification' && (
                      <div className="compatibility-message compatibility-neutral">
                        <AlertCircle size={20} />

                        <div>
                          <b>Plant type could not be verified</b>
                          <p>
                            The model confidence is too low to check plant
                            compatibility. Please try a clearer image.
                          </p>
                        </div>
                      </div>
                    )}

                  <p>{analysis.summary}</p>

                  {treatmentEntry && (
                    <div className="alert info" style={{ marginTop: 12 }}>
                      <b>Treatment library status:</b> {treatmentEntry.evidence_status}. No verified treatment claim is being made; use this as preliminary screening guidance only.
                    </div>
                  )}

                  {analysis.scan_id && (
                    <details style={{ marginTop: 12 }}>
                      <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>Report a possible scan error</summary>
                      <div className="form-grid" style={{ marginTop: 10 }}>
                        <input aria-label="Scan feedback" value={feedbackText} onChange={e => setFeedbackText(e.target.value)} placeholder="What seems incorrect?" maxLength={500} />
                        <input aria-label="Suggested label" value={feedbackLabel} onChange={e => setFeedbackLabel(e.target.value)} placeholder="Suggested label (optional)" maxLength={120} />
                        <label className="field" style={{ display: 'flex', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={feedbackShare} onChange={e => setFeedbackShare(e.target.checked)} />Allow sharing for future model improvement review</label>
                        <button type="button" className="btn btn-outline" onClick={submitScanFeedback} disabled={!feedbackText.trim()}>Save feedback</button>
                      </div>
                      <p className="muted" style={{ marginTop: 8 }}>Sharing is opt-in. No expert review or training pipeline is connected yet.</p>
                      {feedbackMessage && <div className="alert info" style={{ marginTop: 8 }}>{feedbackMessage}</div>}
                    </details>
                  )}

                  {analysis.analysis_type === 'trained_image_classification' ? (
                    <div className="ai-prediction">
                      <div className="ai-result-heading">
                        <BrainCircuit size={21} />
                        <h4>AI image prediction</h4>
                      </div>

                      <h3>{analysis.predicted_disease}</h3>

                      {userMode === 'expert' ? (
                        <p>
                          Confidence: <strong>{analysis.confidence}%</strong>
                          {analysis.prediction_margin != null && <> · Margin: <strong>{analysis.prediction_margin}%</strong></>}
                          {analysis.reliability && <> · Reliability: <strong>{analysis.reliability}</strong></>}
                          {analysis.model_label && <> · Class: <code className="mono">{analysis.model_label}</code></>}
                        </p>
                      ) : (
                        <p>
                          Preliminary match: <strong>{analysis.confidence}%</strong> ({analysis.reliability === 'low' ? 'Uncertain — take a clearer photo' : 'Screening only'})
                        </p>
                      )}

                      {userMode === 'expert' && (
                        <div className="alert info" style={{ marginTop: 10 }}>
                          <b>Expert notes:</b> Model trained on 6 Potato/Tomato PlantVillage classes (7,561 images with 1,923 duplicate entries and cross-labeled Late-blight duplicates; clean 4-class candidate evaluation reached 97.34% accuracy). Not calibrated for field lighting or other crops.
                        </div>
                      )}

                      <div className="confidence-track">
                        <div
                          className="confidence-fill"
                          style={{
                            width: `${Math.min(
                              100,
                              Math.max(0, Number(analysis.confidence) || 0)
                            )}%`
                          }}
                        />
                      </div>

                      {analysis.image_quality?.non_leaf_warning && (
                        <div className="alert info" style={{ marginTop: 12 }}>
                          <AlertCircle size={16} /> {analysis.image_quality.non_leaf_warning}
                        </div>
                      )}
                    </div>
                  ) : analysis.analysis_type === 'soil_image_check' ? (
                    <div className="alert info">
                      <AlertCircle size={17} />
                      <span>{analysis.disclaimer}</span>
                    </div>
                  ) : (
                    <div className="demo-warning">
                      <AlertCircle size={17} />

                      <span>
                        Demo mode: {analysis.disclaimer}
                      </span>
                    </div>
                  )}

                  {analysis.possible_causes?.length > 0 && (
                    <>
                      <h4>Key reasons</h4>
                      <ul>
                        {analysis.possible_causes.slice(0, 2).map((x, i) => (
                          <li key={i}>{x}</li>
                        ))}
                      </ul>
                    </>
                  )}

                  {analysis.actions?.length > 0 && (
                    <>
                      <h4>Quick next steps</h4>
                      <ol>
                        {analysis.actions.slice(0, 3).map((x, i) => (
                          <li key={i}>{x}</li>
                        ))}
                      </ol>
                    </>
                  )}

                  {analysis.human_review_recommended && (
                    <div className="compatibility-message compatibility-neutral">
                      <AlertCircle size={18} />
                      <div>
                        <b>Human review recommended</b>
                        <p>Result is uncertain. Retake a clear leaf photo or ask an expert before treating.</p>
                      </div>
                    </div>
                  )}

                  <details open={userMode === 'expert'} style={{ marginTop: 12 }}>
                    <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>
                      View technical details, heatmap &amp; prevention notes
                    </summary>
                    <div style={{ marginTop: 10, display: 'grid', gap: 10 }}>
                      {Array.isArray(analysis.top_predictions) && analysis.top_predictions.length > 0 && (
                        <div className="top-predictions">
                          <h4>Top model probabilities</h4>
                          {analysis.top_predictions.map(item => (
                            <div key={item.label} className="top-pred-row">
                              <span>{item.disease}</span>
                              <div className="top-pred-bar">
                                <i style={{ width: `${Math.min(100, Math.max(0, item.confidence))}%` }} />
                              </div>
                              <b>{item.confidence}%</b>
                            </div>
                          ))}
                        </div>
                      )}

                      {analysis.attention_overlay && (
                        <div className="attention-panel">
                          <div className="attention-head">
                            <h4>Explainable AI attention view</h4>
                            <label className="attention-slider">
                              <span>Overlay: {Math.round(attentionOpacity * 100)}%</span>
                              <input
                                type="range"
                                min="0"
                                max="1"
                                step="0.05"
                                value={attentionOpacity}
                                onChange={e => setAttentionOpacity(Number(e.target.value))}
                              />
                            </label>
                          </div>
                          <div className="attention-stack">
                            {preview && <img src={preview} alt="Original leaf" className="attention-base" />}
                            <img
                              src={analysis.attention_overlay}
                              alt="Grad-CAM model attention overlay"
                              className="attention-overlay"
                              style={{ opacity: preview ? attentionOpacity : 1 }}
                            />
                          </div>
                          <small>{analysis.explainability_note}</small>
                        </div>
                      )}

                      {analysis.symptoms?.length > 0 && (
                        <>
                          <h4>Symptoms</h4>
                          <ul>{analysis.symptoms.map((x, i) => <li key={i}>{x}</li>)}</ul>
                        </>
                      )}
                      {analysis.prevention?.length > 0 && (
                        <>
                          <h4>Prevention</h4>
                          <ol>{analysis.prevention.map((x, i) => <li key={i}>{x}</li>)}</ol>
                        </>
                      )}
                      {analysis.monitoring_steps?.length > 0 && (
                        <>
                          <h4>Monitoring</h4>
                          <ul>{analysis.monitoring_steps.map((x, i) => <li key={i}>{x}</li>)}</ul>
                        </>
                      )}
                      {analysis.expert_advice && <div className="alert info">{analysis.expert_advice}</div>}
                      {analysis.severity && (
                        <div className="alert">
                          Severity estimate: <b>{analysis.severity.label}</b>. {analysis.severity.explanation}
                        </div>
                      )}
                      {analysis.scope_note && <small className="muted">Model scope: {analysis.scope_note}</small>}
                      <small>{analysis.disclaimer}</small>
                    </div>
                  </details>

                  <div style={{
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: 10,
                    marginTop: 18
                  }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => speakText(buildAnalysisSpeech(analysis))}
                    >
                      <Volume2 size={17} /> Read result aloud
                    </button>

                    {selectedPlant && analysis.scan_id && (
                      <a
                        className="btn btn-outline"
                        href={`${API_BASE}/plants/${selectedPlant}/report/${analysis.scan_id}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Download PDF report
                      </a>
                    )}

                    {analysis.actions?.length > 0 && (
                      <button
                        type="button"
                        className="btn btn-outline"
                        onClick={saveAnalysisToPlanner}
                      >
                        <CalendarPlus size={17} /> Add steps to Care Planner
                      </button>
                    )}

                    <button
                      type="button"
                      className="btn btn-outline"
                      onClick={() => setActive('AI Friend')}
                    >
                      <BrainCircuit size={17} /> Ask AI Friend about photo
                    </button>

                    <button
                      type="button"
                      className="btn btn-outline"
                      onClick={stopVoiceOutput}
                    >
                      <VolumeX size={17} /> Stop audio
                    </button>
                  </div>
                  {plannerSavedMsg && <div className="alert info" style={{ marginTop: 12 }}>{plannerSavedMsg}</div>}
                </div>
              )}
            </div>
          </section>
        )}

        {/* CARE HISTORY */}
        {active === 'Care History' && (
          <section className="page-content">
            <div className="section-heading page-heading">
              <div>
                <h3>Plant care history</h3>
                <p>Review registration and disease-check records.</p>
              </div>
            </div>

            <div className="panel history-panel">
              <Field label="Select plant">
                <select
                  value={selectedPlant}
                  onChange={e => setSelectedPlant(e.target.value)}
                >
                  <option value="">Choose a plant</option>

                  {plants.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.name} — {p.plant_type}
                    </option>
                  ))}
                </select>
              </Field>

              {activePlant ? (
                <>
                  <div className="history-profile" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                      <div className="plant-avatar">
                        <Sprout size={28} />
                      </div>

                      <div>
                        <b>{activePlant.name}</b>

                        <span>
                          {activePlant.plant_type} ·{' '}
                          {daysOld(activePlant.planted_on)} {daysOld(activePlant.planted_on) === 1 ? 'day' : 'days'} ·{' '}
                          {activePlant.current_stage || stageFor(daysOld(activePlant.planted_on))}
                        </span>
                      </div>
                    </div>

                    <a
                      className="btn btn-outline"
                      href={`${API_BASE}/plants/${activePlant.id}/dossier`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <FileText size={16} /> Download Full Dossier (PDF)
                    </a>
                  </div>

                  {history.length ? (
                    <div className="timeline">
                      {history.map(item => (
                        <div className="timeline-item" key={item.id}>
                          <span className="timeline-dot" />

                          <div>
                            <b>{item.activity}</b>
                            <p>{item.details}</p>

                            <small>
                              {new Date(
                                item.created_at + 'Z'
                              ).toLocaleString()}
                            </small>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <EmptyState text="No care records yet." />
                  )}

                  {scanRecords.length > 0 && (
                    <div className="panel" style={{ marginTop: 18 }}>
                      <h4>Scan history</h4>
                      {scanRecords.map(scan => (
                        <div className="timeline-item" key={scan.id}>
                          <span className="timeline-dot" />
                          <div>
                            <b>{scan.predicted_disease || scan.status}</b>
                            <p>{scan.created_at} · Confidence: {scan.confidence ?? 'N/A'}%</p>
                            <a className="text-btn" href={`${API_BASE}/plants/${activePlant.id}/report/${scan.id}`} target="_blank" rel="noreferrer">Download report</a>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <EmptyState text="Select a plant to view its care history." />
              )}
            </div>
          </section>
        )}

        {active === 'AI Friend' && (
          <AIFriend analysis={analysis} activePlant={activePlant} scanFile={scanFile} speakText={speakText} language={language} />
        )}

        {active === 'Live Video Check' && <LiveVideoReport plants={plants} language={language} />}
        {active === 'GrowMart AI' && <PlantationMarket language={language} />}
        {active === 'Care Planner' && <CarePlanner plants={plants} language={language} />}
        {active === 'Growth Diary' && <GrowthDiary plants={plants} language={language} />}
        {active === 'Seed Planner' && (
          <SeedPlanner
            initialSeed={plannerSeed}
            language={language}
            plants={plants}
            onTasksCreated={loadDashboardStats}
            onPlantCreated={() => { loadPlants(); loadDashboardStats(); loadSeedPlans() }}
          />
        )}

        <footer className="footer">
          PlantCare AI <span>·</span> Software-only plant monitoring project
        </footer>
      </main>

      <nav className="mobile-bottom-nav" aria-label="Mobile navigation">
        {[
          { name: 'Dashboard', label: language === 'ta-IN' ? 'முகப்பு' : 'Home', icon: GardenCanopyIcon },
          { name: 'My Plants', label: language === 'ta-IN' ? 'செடிகள்' : 'Plants', icon: PottedPlantIcon },
          { name: 'GrowMart AI', label: language === 'ta-IN' ? 'கடை' : 'GrowMart', icon: EcoMarketBasketIcon },
          { name: 'Disease Check', label: language === 'ta-IN' ? 'பரிசோதனை' : 'Scan', icon: LeafScanIcon },
        ].map(tab => (
          <button
            key={tab.name}
            type="button"
            className={`mobile-nav-btn ${active === tab.name ? 'active' : ''}`}
            onClick={() => { setActive(tab.name); setMobileMoreOpen(false) }}
          >
            <tab.icon size={18} />
            <span>{tab.label}</span>
          </button>
        ))}
        <button
          type="button"
          className={`mobile-nav-btn ${mobileMoreOpen ? 'active' : ''}`}
          aria-expanded={mobileMoreOpen}
          onClick={() => setMobileMoreOpen(v => !v)}
        >
          <Plus size={18} style={{ transform: mobileMoreOpen ? 'rotate(45deg)' : 'none', transition: 'transform 0.2s' }} />
          <span>{language === 'ta-IN' ? 'மேலும்' : 'More'}</span>
        </button>
      </nav>

      {mobileMoreOpen && (
        <div className="mobile-more-backdrop" onClick={() => setMobileMoreOpen(false)}>
          <div className="mobile-more-sheet" onClick={e => e.stopPropagation()} role="dialog" aria-label="All sections">
            <div className="panel-title" style={{ marginBottom: 10 }}>
              <b>{language === 'ta-IN' ? 'அனைத்து பகுதிகள்' : 'All Sections'}</b>
              <button type="button" className="icon-btn" aria-label="Close sections menu" onClick={() => setMobileMoreOpen(false)}><X size={16} /></button>
            </div>
            <div className="mobile-more-grid">
              {navGroups.flatMap(g => g.items).map(item => (
                <button
                  key={item.name}
                  type="button"
                  className={`mobile-more-item ${active === item.name ? 'active' : ''}`}
                  onClick={() => { setActive(item.name); setMobileMoreOpen(false) }}
                >
                  <item.icon size={16} />
                  <span>{copy.nav[item.name] || item.name}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {authMode && (
        <div className="auth-modal-backdrop" role="dialog" aria-modal="true" aria-label="Account sign in">
          <form className="panel auth-modal" onSubmit={submitAuth}>
            <div className="panel-title">
              <div>
                <h3>{authMode === 'login' ? copy.signInTitle : copy.createAccountTitle}</h3>
                <p>{copy.signInSub}</p>
              </div>
              <button type="button" className="icon-btn" aria-label="Close sign in dialog" onClick={() => setAuthMode('')}><X size={16} /></button>
            </div>
            <Field label={authMode === 'login' ? copy.usernameOrEmail : copy.username}>
              <input required value={authForm.username} onChange={e => setAuthForm({ ...authForm, username: e.target.value })} placeholder="e.g. gardener1" />
            </Field>
            {authMode === 'register' && (
              <Field label={copy.email}>
                <input required type="email" value={authForm.email} onChange={e => setAuthForm({ ...authForm, email: e.target.value })} placeholder="you@example.com" />
              </Field>
            )}
            <Field label={copy.password}>
              <input required minLength={6} type="password" value={authForm.password} onChange={e => setAuthForm({ ...authForm, password: e.target.value })} placeholder="At least 6 characters" />
            </Field>
            {authError && <div className="alert error" style={{ margin: '10px 0' }}>{authError}</div>}
            <div className="form-actions" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
              <button type="button" className="text-btn" onClick={() => { setAuthError(''); setAuthMode(authMode === 'login' ? 'register' : 'login') }}>
                {authMode === 'login' ? copy.needAccount : copy.haveAccount}
              </button>
              <button type="submit" className="btn btn-primary">{authMode === 'login' ? copy.signIn : copy.createAccount}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}

// VOICE ASSISTANT COMPONENT
function VoiceAssistant({
  language,
  setLanguage,
  listening,
  speaking,
  transcript,
  status,
  onListen,
  onSpeak,
  onStop,
  onStopListening
}) {
  return (
    <section
      className="panel"
      style={{ marginBottom: 22, padding: 20 }}
    >
      <div className="panel-title" style={{ marginBottom: 12 }}>
        <div>
          <h3>
            <Languages
              size={19}
              style={{
                verticalAlign: 'middle',
                marginRight: 7
              }}
            />
            PlantCare AI Voice Assistant
          </h3>

          <p>Speak in Tamil or English, or listen to the assistant.</p>
        </div>

        <span className="step-number">VOICE</span>
      </div>

      <label
        className="field"
        style={{
          maxWidth: 260,
          display: 'block',
          marginBottom: 14
        }}
      >
        <span>Voice language</span>

        <select
          value={language}
          onChange={e => setLanguage(e.target.value)}
        >
          <option value="en-IN">English</option>
          <option value="ta-IN">தமிழ் (Tamil)</option>
        </select>
      </label>

      <div style={{
        display: 'flex',
        flexWrap: 'wrap',
        gap: 10
      }}>
        <button
          type="button"
          className="btn btn-primary"
          onClick={onListen}
          disabled={listening}
        >
          <Mic size={17} />
          {listening ? 'Listening…' : 'Speak to PlantCare AI'}
        </button>

        {listening && (
          <button
            type="button"
            className="btn btn-outline"
            onClick={onStopListening}
          >
            <X size={17} /> Stop listening
          </button>
        )}

        <button
          type="button"
          className="btn btn-outline"
          onClick={onSpeak}
          disabled={speaking}
        >
          <Volume2 size={17} /> Speak response
        </button>

        <button
          type="button"
          className="btn btn-outline"
          onClick={onStop}
          disabled={!speaking}
        >
          <VolumeX size={17} /> Stop audio
        </button>
      </div>

      {transcript && (
        <p style={{ margin: '13px 0 4px' }}>
          <strong>You said:</strong> {transcript}
        </p>
      )}

      <p
        className="muted"
        aria-live="polite"
        style={{ marginTop: 10 }}
      >
        {status}
      </p>

      <small className="muted">
        Voice recognition depends on browser support, microphone permission,
        and internet connectivity. Questions about your latest scan use its
        results; general questions route to AI Friend with a safe local fallback.
      </small>
    </section>
  )
}

function Stat({ icon, label, value, tone }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${tone}`}>{icon}</div>

      <div>
        <span>{label}</span>
        <b>{value}</b>
      </div>
    </div>
  )
}

function Field({ label, children }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  )
}

function EmptyState({ text }) {
  return (
    <div className="empty-state">
      <div>
        <Sprout size={25} />
      </div>

      <p>{text}</p>
    </div>
  )
}

function PlantCard({ plant, seedPlan, onOpen, onScan, onDelete }) {
  const days = daysOld(plant.planted_on)

  return (
    <article className="plant-card">
      <div className="plant-card-top">
        <div className="plant-avatar">
          <Sprout size={22} />
        </div>

        <button
          className="icon-btn danger"
          title="Delete plant"
          onClick={onDelete}
        >
          <Trash2 size={15} />
        </button>
      </div>

      <h3>{plant.name}</h3>
      <p>{plant.plant_type}</p>

      <div className="plant-meta">
        <span>
          <Activity size={14} />
          {days} {days === 1 ? 'day' : 'days'} old
        </span>

        <span className="stage-tag">
          {plant.current_stage || stageFor(days)}
        </span>
      </div>

      {seedPlan && (
        <small className="plant-location" style={{ color: 'var(--sage)', fontWeight: 600 }}>
          Seed plan: {seedPlan.seed_name} · Germ: {seedPlan.expected_germination_date}
        </small>
      )}

      {plant.location && (
        <small className="plant-location">
          {plant.location}
        </small>
      )}

      <div className="plant-card-actions">
        <button className="card-link" onClick={onOpen}>
          Care history <ChevronRight size={14} />
        </button>
        {onScan && (
          <button className="card-link" onClick={onScan}>
            <Camera size={13} /> Scan leaf
          </button>
        )}
      </div>
    </article>
  )
}

export default App
