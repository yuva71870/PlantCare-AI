import { useEffect, useState } from 'react'
import { Calculator, CheckCircle2, Maximize2, Minus, Package, Plus, Search, ShoppingBag, ShoppingCart, Sprout, Star, Trash2, X } from 'lucide-react'
import { api } from './api'

const CURATED_IDS = new Set([
  'sun-seeker-robot-base',
  'mist-dome-terrarium',
  'hex-self-watering-pots',
  'indoor-led-plant-tower',
  'vertical-tower-4',
  'sand-pot-bed',
  'stacked-pot-rack',
  'drip-irrigation-kit',
  'nursery-tray-16',
  'ecoseed-carton-kit',
  'mix-sandy-loam-10',
  'seed-tomato-pack',
  'kit-tomato-35',
])

function getProductBadge(item) {
  const id = item.id || ''
  if (id === 'sun-seeker-robot-base') return { badge: 'Smart Robot · 360° Sun & Cliff Sensors', rating: '4.9', reviews: 214, tip: 'Glides to sunny patches, rotates for even growth, and shifts rim LED green → amber when dry.' }
  if (id === 'mist-dome-terrarium') return { badge: 'Smart Terrarium · Mist & Grow Ring', rating: '4.8', reviews: 146, tip: 'Desktop glass dome with misted root chamber, grow ring, and humidity readout.' }
  if (id === 'hex-self-watering-pots') return { badge: 'Self-Watering · 5-Pack Hex LECA', rating: '4.7', reviews: 189, tip: 'Interlocking desk pots with LECA pebbles and clear water-level gauge.' }
  if (id === 'indoor-led-plant-tower') return { badge: 'Smart Indoor Tower · 4 Ring LEDs', rating: '4.9', reviews: 131, tip: '4 angled pods with individual grow-light halos and moisture-status base.' }
  if (id === 'vertical-tower-4') return { badge: 'Vertical Pot · Save Space', rating: '4.8', reviews: 164, tip: 'Grows 12–16 plants vertically in a 45 cm footprint.' }
  if (id === 'sand-pot-bed') return { badge: 'Sand Pot · Lightweight & Drainage', rating: '4.9', reviews: 118, tip: 'Raised terrace bed for Tomato + Lettuce companion growing.' }
  if (id === 'stacked-pot-rack') return { badge: 'Stacked Pot · Multi-Plant', rating: '4.7', reviews: 104, tip: '3-tier rack with 9 pots for Basil, Marigold & herbs.' }
  if (id === 'drip-irrigation-kit') return { badge: 'Drip Irrigation · Water Saving', rating: '4.8', reviews: 132, tip: 'Targeted root-zone watering for towers and raised beds.' }
  if (id === 'nursery-tray-16') return { badge: 'EcoSeed · 16-Cell Reusable Tray', rating: '4.7', reviews: 128, tip: 'Includes humidity dome & mist bottle for high-sprout starts.' }
  if (id === 'ecoseed-carton-kit') return { badge: 'EcoSeed · Biodegradable Pulp', rating: '4.6', reviews: 95, tip: 'Zero-waste egg-carton cups; crack eggshell base before transplanting.' }
  if (id === 'mix-sandy-loam-10') return { badge: 'Sand + Organic Compost · -40% Load', rating: '4.9', reviews: 210, tip: 'Pre-blended cocopeat, compost & washed sand for pots and towers.' }
  if (id === 'kit-tomato-35') return { badge: 'Complete 35 cm Starter', rating: '4.8', reviews: 142, tip: '35 cm pot + sandy loam mix + heirloom Tomato seeds.' }
  return { badge: 'Beginner Starter', rating: '4.5', reviews: 78, tip: item.description || 'Tested for Indian balcony & terrace gardens.' }
}

export default function PlantationMarket({ language = 'en-IN' }) {
  const ta = language === 'ta-IN'
  const [products, setProducts] = useState([])
  const [orders, setOrders] = useState([])
  const [filter, setFilter] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [bundleSpace, setBundleSpace] = useState('small')
  const [bundleCrops, setBundleCrops] = useState(['Tomato & Chilli', 'Leafy Greens'])
  const [targetCrop, setTargetCrop] = useState('Tomato')
  const [orderItem, setOrderItem] = useState(null)
  const [bundleModalOpen, setBundleModalOpen] = useState(false)
  const [cartModalOpen, setCartModalOpen] = useState(false)
  const [cart, setCart] = useState([])
  const [potCount, setPotCount] = useState(4)
  const [potDiameterCm, setPotDiameterCm] = useState(30)
  const [potDepthCm, setPotDepthCm] = useState(30)
  const [orderForm, setOrderForm] = useState({ buyer_name: '', contact: '', quantity: 1, notes: '' })
  const [busy, setBusy] = useState(false)
  const [success, setSuccess] = useState('')
  const [error, setError] = useState('')

  function loadOrders() {
    api('/marketplace/orders')
      .then(list => setOrders(Array.isArray(list) ? list : []))
      .catch(() => setOrders([]))
  }

  useEffect(() => {
    api('/marketplace/items')
      .then(items => setProducts(Array.isArray(items) ? items.filter(i => CURATED_IDS.has(i.id)) : []))
      .catch(() => setProducts([]))
    loadOrders()
  }, [])

  function computeCustomBundle() {
    const byId = Object.fromEntries(products.map(p => [p.id, p]))
    const towerQty = bundleSpace === 'large' ? 2 : 1
    const soilQty = bundleSpace === 'small' ? 1 : bundleSpace === 'medium' ? 2 : 3
    const items = []
    if (byId['vertical-tower-4']) items.push({ item: byId['vertical-tower-4'], qty: towerQty })
    if (byId['mix-sandy-loam-10']) items.push({ item: byId['mix-sandy-loam-10'], qty: soilQty })
    if (byId['nursery-tray-16']) items.push({ item: byId['nursery-tray-16'], qty: 1 })
    if (bundleCrops.includes('Tomato & Chilli') && byId['seed-tomato-pack']) items.push({ item: byId['seed-tomato-pack'], qty: 1 })
    if ((bundleCrops.includes('Leafy Greens') || bundleCrops.includes('Herbs & Marigold')) && byId['ecoseed-carton-kit']) {
      items.push({ item: byId['ecoseed-carton-kit'], qty: 1 })
    }
    const subtotal = items.reduce((sum, x) => sum + (Number(x.item.price_inr) || 0) * x.qty, 0)
    return { items, subtotal, spaceFreedSqFt: towerQty * 14, pocketsCount: towerQty * 12 }
  }

  async function placeSingleOrder(e) {
    e.preventDefault()
    if (!orderItem || busy) return
    setBusy(true); setError('')
    try {
      const res = await api('/marketplace/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          item_id: orderItem.id,
          buyer_name: orderForm.buyer_name,
          contact: orderForm.contact,
          quantity: Number(orderForm.quantity) || 1,
          notes: orderForm.notes || 'Ordered from Plantation Market',
        }),
      })
      setSuccess(`Order confirmed (#${res.order_id || res.id || 'CONFIRMED'}) for ${orderItem.title} × ${orderForm.quantity}.`)
      setOrderItem(null)
      setOrderForm({ buyer_name: '', contact: '', quantity: 1, notes: '' })
      loadOrders()
    } catch (err) {
      setError(err.message || 'Unable to place order.')
    } finally {
      setBusy(false)
    }
  }

  async function placeBundleOrder(e) {
    e.preventDefault()
    const bundle = computeCustomBundle()
    if (!bundle.items.length || busy) return
    setBusy(true); setError('')
    try {
      const ids = []
      for (const entry of bundle.items) {
        const res = await api('/marketplace/orders', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            item_id: entry.item.id,
            buyer_name: orderForm.buyer_name,
            contact: orderForm.contact,
            quantity: entry.qty,
            notes: orderForm.notes || `Custom Plantation Bundle (${bundleSpace}, ${bundleCrops.join(', ')})`,
          }),
        })
        ids.push(`#${res.order_id || res.id}`)
      }
      setSuccess(`Complete Plantation Bundle ordered (${ids.join(', ')}) — ${bundle.items.length} products (~${bundle.spaceFreedSqFt} sq.ft terrace area freed).`)
      setBundleModalOpen(false)
      setOrderForm({ buyer_name: '', contact: '', quantity: 1, notes: '' })
      loadOrders()
    } catch (err) {
      setError(err.message || 'Unable to place bundle order.')
    } finally {
      setBusy(false)
    }
  }

  const filtered = products
    .filter(item => {
      if (filter === 'all') return true
      if (filter === 'ecoseed') return item.id === 'nursery-tray-16' || item.id === 'ecoseed-carton-kit'
      if (filter === 'tower') return ['vertical-tower-4', 'sand-pot-bed', 'stacked-pot-rack', 'kit-tomato-35'].includes(item.id)
      if (filter === 'soil') return ['mix-sandy-loam-10', 'seed-tomato-pack', 'drip-irrigation-kit'].includes(item.id)
      return true
    })
    .filter(item => {
      const q = searchQuery.trim().toLowerCase()
      if (!q) return true
      return `${item.title} ${item.partner_name} ${item.description} ${item.category}`.toLowerCase().includes(q)
    })

  const soilLitersTotal = Math.round(
    (Math.max(1, Number(potCount) || 1) * Math.PI * Math.pow((Math.max(10, Number(potDiameterCm) || 30)) / 2, 2) * Math.max(10, Number(potDepthCm) || 30)) / 1000
  )
  const recommendedSoilBags = Math.max(1, Math.ceil(soilLitersTotal / 15))
  const soilMixItem = products.find(p => p.id === 'mix-sandy-loam-10')

  function addToCart(item, qty = 1) {
    if (!item) return
    setCart(prev => {
      const existing = prev.find(x => x.item.id === item.id)
      if (existing) {
        return prev.map(x => x.item.id === item.id ? { ...x, qty: Math.min(50, x.qty + qty) } : x)
      }
      return [...prev, { item, qty }]
    })
    setSuccess(`Added ${qty}× ${item.title} to your Plantation Cart.`)
  }

  function updateCartQty(itemId, delta) {
    setCart(prev => prev
      .map(x => x.item.id === itemId ? { ...x, qty: x.qty + delta } : x)
      .filter(x => x.qty > 0))
  }

  async function checkoutCart(e) {
    e.preventDefault()
    if (!cart.length || busy) return
    setBusy(true); setError('')
    try {
      const ids = []
      for (const entry of cart) {
        const res = await api('/marketplace/orders', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            item_id: entry.item.id,
            buyer_name: orderForm.buyer_name,
            contact: orderForm.contact,
            quantity: entry.qty,
            notes: orderForm.notes || 'Plantation Cart Checkout',
          }),
        })
        ids.push(`#${res.order_id || res.id}`)
      }
      setSuccess(`Cart order confirmed (${ids.join(', ')}) for ${cart.length} product(s).`)
      setCart([])
      setCartModalOpen(false)
      setOrderForm({ buyer_name: '', contact: '', quantity: 1, notes: '' })
      loadOrders()
    } catch (err) {
      setError(err.message || 'Unable to checkout cart.')
    } finally {
      setBusy(false)
    }
  }

  const cartCount = cart.reduce((sum, x) => sum + x.qty, 0)
  const cartTotal = cart.reduce((sum, x) => sum + (Number(x.item.price_inr) || 0) * x.qty, 0)

  const CROP_RECOMMENDATIONS = {
    Tomato: {
      ids: ['kit-tomato-35', 'nursery-tray-16', 'mix-sandy-loam-10', 'seed-tomato-pack'],
      note: '35 cm deep pot + 16-cell seedling tray with mist bottle + sandy-loam mix + heirloom Tomato seeds.',
    },
    Chilli: {
      ids: ['vertical-tower-4', 'nursery-tray-16', 'mix-sandy-loam-10', 'seed-tomato-pack'],
      note: 'Sunny upper-tier tower pockets + nursery tray + fast-draining sand mix + Chilli seeds.',
    },
    'Spinach & Greens': {
      ids: ['vertical-tower-4', 'ecoseed-carton-kit', 'mix-sandy-loam-10'],
      note: '4-tier vertical tower (12–16 pockets) + biodegradable EcoSeed starter + lightweight cocopeat mix.',
    },
    'Herbs & Marigold': {
      ids: ['ecoseed-carton-kit', 'nursery-tray-16', 'mix-sandy-loam-10'],
      note: 'Zero-waste EcoSeed egg-carton starter + reusable tray + aerated organic soil mix.',
    },
  }

  const activeCropRec = CROP_RECOMMENDATIONS[targetCrop] || CROP_RECOMMENDATIONS.Tomato
  const recommendedCropItems = activeCropRec.ids
    .map(id => products.find(p => p.id === id))
    .filter(Boolean)
  const recommendedCropTotal = recommendedCropItems.reduce((sum, p) => sum + (Number(p.price_inr) || 0), 0)

  function addAllCropSuppliesToCart() {
    if (!recommendedCropItems.length) return
    recommendedCropItems.forEach(item => addToCart(item, 1))
    setSuccess(`Added all ${recommendedCropItems.length} ${targetCrop} supplies (₹${recommendedCropTotal}) to your GrowMart Cart.`)
  }

  const customBundle = computeCustomBundle()

  return (
    <section className="page-content">
      <div className="seed-hero" style={{ marginBottom: 18 }}>
        <div>
          <span className="eyebrow light">GROWMART AI · {ta ? 'ஸ்மார்ட் செடி & பொருட்கள் அங்காடி' : 'SMART PLANT & SUPPLY STORE'}</span>
          <h2>{ta ? <>உங்கள் செடி வளரத் <em>தேவையான அனைத்தும்.</em></> : <>Shop everything your <em>plant needs to grow.</em></>}</h2>
          <p>
            {ta
              ? 'நீங்கள் வளர்க்க விரும்பும் செடியைத் தேர்ந்தெடுத்தால், அதற்குத் தேவையான பாட், மண் கலவை, நாற்றங்கால் தட்டு மற்றும் விதைகளை GrowMart AI உடனே பரிந்துரைக்கும்.'
              : 'Pick the plant you want to grow and GrowMart AI recommends the exact pot, soil mix, nursery tray, and seeds available in our store—ready to add to your cart in one click.'}
          </p>
        </div>
        <div className="seed-hero-orb"><ShoppingBag size={22} /><Sprout size={40} /></div>
      </div>

      {/* SIGNATURE PLANTCARE AI TERRACE SETUPS BANNER */}
      <div className="panel" style={{ marginBottom: 18, padding: 14 }}>
        <div className="grid-two" style={{ alignItems: 'center' }}>
          <img
            src="/images/growmart-terrace-showcase.jpg"
            alt="PlantCare AI Sand Pot, Vertical Pot, Stacked Pot & Drip Irrigation Setups"
            style={{ width: '100%', maxHeight: 240, objectFit: 'cover', borderRadius: 14, border: '1px solid var(--line)' }}
          />
          <div style={{ display: 'grid', gap: 8 }}>
            <span className="eyebrow">{ta ? 'பிளாண்ட்கேர் AI மாடித் தோட்ட அமைப்புகள்' : 'SIGNATURE TERRACE SETUPS'}</span>
            <h3 style={{ margin: 0 }}>{ta ? 'Sand Pot · Vertical Pot · Stacked Pot' : 'Sand Pot · Vertical Pot · Stacked Pot'}</h3>
            <p className="muted" style={{ margin: 0 }}>
              {ta
                ? 'குறைந்த இடத்தில் அதிக செடிகள் வளர்க்க Sand Pot Bed, 4-Tier Vertical Tower, 3-Tier Stacked Pot Rack மற்றும் Drip Irrigation கருவிகளைக் கீழே ஆர்டர் செய்யலாம்.'
                : 'Choose lightweight Sand Pot beds for Tomatoes & Lettuce, Vertical Pots to save terrace space, or Stacked Pot racks for herbs & flowers—paired with water-saving drip irrigation.'}
            </p>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <span className="stage-tag">Sand Pot (Drainage)</span>
              <span className="stage-tag">Vertical Pot (Save Space)</span>
              <span className="stage-tag">Stacked Pot (Multi-Plant)</span>
              <span className="stage-tag">Drip Irrigation</span>
            </div>
          </div>
        </div>
      </div>

      {/* NEW: WHAT DO YOU WANT TO GROW? -> CROP-TO-CART RECOMMENDER */}
      <div className="panel" style={{ marginBottom: 18, border: '1.5px solid var(--accent)' }}>
        <div className="panel-title">
          <div>
            <h3><Sprout size={17} style={{ verticalAlign: 'middle', marginRight: 6 }} />What Do You Want to Grow? (Smart Crop-to-Cart)</h3>
            <p>{activeCropRec.note}</p>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {Object.keys(CROP_RECOMMENDATIONS).map(crop => (
              <button
                key={crop}
                type="button"
                className={`symptom-chip ${targetCrop === crop ? 'selected' : ''}`}
                onClick={() => setTargetCrop(crop)}
              >
                {crop}
              </button>
            ))}
          </div>
        </div>

        {recommendedCropItems.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {recommendedCropItems.map(item => (
                <div key={`rec-${item.id}`} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 10px', borderRadius: 10, border: '1px solid var(--line)', background: 'var(--surface-subtle)' }}>
                  {item.image_url && <img src={item.image_url} alt={item.title} style={{ width: 38, height: 38, objectFit: 'cover', borderRadius: 8 }} />}
                  <div>
                    <b style={{ fontSize: 12.5 }}>{item.title}</b>
                    <small className="muted" style={{ display: 'block' }}>₹{item.price_inr} · In Stock</small>
                  </div>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-primary" onClick={addAllCropSuppliesToCart}>
              <ShoppingCart size={15} /> Add All {targetCrop} Supplies to Cart (₹{recommendedCropTotal})
            </button>
          </div>
        )}
      </div>

      {success && <div className="alert info" style={{ marginBottom: 14 }}><CheckCircle2 size={17} color="#2d6a4f" /><span>{success}</span></div>}

      {/* PLANTATION CART BAR */}
      <div className="panel" style={{ marginBottom: 18, display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <ShoppingCart size={20} />
          <div>
            <b>Plantation Cart ({cartCount} item{cartCount === 1 ? '' : 's'})</b>
            <small className="muted" style={{ display: 'block' }}>
              {cart.length ? `Subtotal: ₹${cartTotal} · Ready to checkout` : 'Add products below or calculate exact soil bags first.'}
            </small>
          </div>
        </div>
        {cart.length > 0 && (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-outline" onClick={() => setCart([])}>Clear Cart</button>
            <button type="button" className="btn btn-primary" onClick={() => { setCartModalOpen(true); setError('') }}>
              Checkout Cart (₹{cartTotal})
            </button>
          </div>
        )}
      </div>

      {/* NEW: SOIL VOLUME & BAG CALCULATOR (CM -> LITRES -> EXACT BAGS TO BUY) */}
      <div className="panel" style={{ marginBottom: 18 }}>
        <div className="panel-title">
          <div>
            <h3><Calculator size={17} style={{ verticalAlign: 'middle', marginRight: 6 }} />Pot Soil Volume &amp; Bag Calculator</h3>
            <p>Enter your pot dimensions in cm to calculate exact litres of cocopeat, compost &amp; sand—and add the exact bags to your cart.</p>
          </div>
          <span className="stage-tag">{soilLitersTotal} L total</span>
        </div>
        <div className="form-grid" style={{ marginBottom: 12 }}>
          <label className="field">
            <span>Number of pots</span>
            <input type="number" min={1} max={100} value={potCount} onChange={e => setPotCount(e.target.value)} />
          </label>
          <label className="field">
            <span>Pot diameter (cm)</span>
            <input type="number" min={10} max={100} value={potDiameterCm} onChange={e => setPotDiameterCm(e.target.value)} />
          </label>
          <label className="field">
            <span>Pot depth (cm)</span>
            <input type="number" min={10} max={100} value={potDepthCm} onChange={e => setPotDepthCm(e.target.value)} />
          </label>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <span className="stage-tag">40% Cocopeat: {Math.round(soilLitersTotal * 0.4)} L</span>
            <span className="stage-tag">30% Compost: {Math.round(soilLitersTotal * 0.3)} L</span>
            <span className="stage-tag">30% River Sand: {Math.round(soilLitersTotal * 0.3)} L</span>
            <span className="stage-tag">Recommended: {recommendedSoilBags} × 10 kg bag{recommendedSoilBags > 1 ? 's' : ''}</span>
          </div>
          {soilMixItem && (
            <button type="button" className="btn btn-primary" onClick={() => addToCart(soilMixItem, recommendedSoilBags)}>
              <ShoppingCart size={15} /> Add {recommendedSoilBags} Bag{recommendedSoilBags > 1 ? 's' : ''} to Cart (₹{soilMixItem.price_inr * recommendedSoilBags})
            </button>
          )}
        </div>
      </div>

      {/* SMART PLANTATION KIT BUILDER */}
      <div className="panel" style={{ marginBottom: 18, border: '1.5px solid var(--accent)' }}>
        <div className="panel-title">
          <div>
            <h3><Package size={17} style={{ verticalAlign: 'middle', marginRight: 6 }} />Smart Plantation Kit Builder (Custom Bundle)</h3>
            <p>Select your available space and crops to auto-calculate and order a complete space-saving starter kit.</p>
          </div>
          <span className="stage-tag"><Maximize2 size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />Frees ~{customBundle.spaceFreedSqFt} sq.ft</span>
        </div>

        <div className="form-grid" style={{ marginBottom: 12 }}>
          <label className="field">
            <span>Available Space</span>
            <select value={bundleSpace} onChange={e => setBundleSpace(e.target.value)}>
              <option value="small">Small Balcony (2×2 ft · 1 Vertical Tower)</option>
              <option value="medium">Terrace Corner (3×3 ft · Extra Soil)</option>
              <option value="large">Full Terrace (6×3 ft · 2 Vertical Towers)</option>
            </select>
          </label>
          <div className="field">
            <span>Crops to Grow</span>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', paddingTop: 4 }}>
              {['Tomato & Chilli', 'Leafy Greens', 'Herbs & Marigold'].map(c => {
                const active = bundleCrops.includes(c)
                return (
                  <button
                    key={c}
                    type="button"
                    className={`symptom-chip ${active ? 'selected' : ''}`}
                    onClick={() => setBundleCrops(prev => prev.includes(c) ? (prev.length > 1 ? prev.filter(x => x !== c) : prev) : [...prev, c])}
                  >
                    {c}
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        {customBundle.items.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <ul className="compact-list" style={{ margin: 0 }}>
              {customBundle.items.map(entry => (
                <li key={entry.item.id}>
                  <b>{entry.qty}×</b> {entry.item.title} <span className="mono">(₹{entry.item.price_inr * entry.qty})</span>
                </li>
              ))}
            </ul>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => { setBundleModalOpen(true); setError(''); setSuccess('') }}
            >
              <ShoppingBag size={15} /> Order Complete Bundle (₹{customBundle.subtotal})
            </button>
          </div>
        )}
      </div>

      {/* VISUAL E-COMMERCE SHELVES (LIKE MODERN PLANT STORE) */}
      <div className="panel">
        <div className="panel-title">
          <div>
            <h3>{ta ? 'பிரபலமான பொருட்கள் (Popular options)' : 'Popular options'}</h3>
            <p>{ta ? 'டவர் ஸ்டாண்ட், EcoSeed தட்டுகள், மண் கலவை மற்றும் விதைகள்.' : 'Curated vertical tower stands, EcoSeed trays, egg-carton starters, soil mixes & seeds.'}</p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <div style={{ position: 'relative' }}>
              <Search size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', opacity: 0.6 }} />
              <input
                type="search"
                aria-label="Search GrowMart products"
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                placeholder={ta ? 'பொருள் தேடுக…' : 'Search pots, soil, seeds…'}
                style={{ paddingLeft: 30, minWidth: 185 }}
              />
            </div>
            {[['all', ta ? 'அனைத்தும்' : 'All'], ['ecoseed', 'EcoSeed'], ['tower', ta ? 'டவர் & பாட்' : 'Tower & Pots'], ['soil', ta ? 'மண் & விதை' : 'Soil & Seeds']].map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`symptom-chip ${filter === key ? 'selected' : ''}`}
                onClick={() => setFilter(key)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(195px, 1fr))', gap: 14 }}>
          {filtered.map(item => {
            const info = getProductBadge(item)
            return (
              <article
                key={item.id}
                style={{
                  border: '1px solid var(--line)',
                  borderRadius: 14,
                  padding: 10,
                  background: 'var(--surface-subtle)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                }}
              >
                {item.image_url && (
                  <img
                    src={item.image_url}
                    alt={item.title}
                    loading="lazy"
                    decoding="async"
                    style={{ width: '100%', height: 148, objectFit: 'cover', borderRadius: 10 }}
                  />
                )}
                <b style={{ fontSize: 13.5, lineHeight: 1.3 }}>{item.title}</b>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                  <span style={{ fontSize: 16, fontWeight: 800 }} className="mono">₹{item.price_inr}</span>
                  <small style={{ display: 'inline-flex', alignItems: 'center', gap: 3, fontWeight: 600, color: '#b7791f' }}>
                    <Star size={12} fill="#e9c46a" color="#b7791f" /> {info.rating} ({info.reviews})
                  </small>
                </div>
                <small className="muted">{item.partner_name} · Free delivery · 7-day return</small>
                <span className="stage-tag" style={{ width: 'fit-content', fontSize: 11 }}>{info.badge}</span>
                <div style={{ display: 'flex', gap: 6, marginTop: 'auto', paddingTop: 6 }}>
                  <button
                    type="button"
                    className="btn btn-outline"
                    style={{ flex: 1, padding: '6px 8px', fontSize: 12 }}
                    onClick={() => addToCart(item, 1)}
                  >
                    + Cart
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ flex: 1, padding: '6px 8px', fontSize: 12 }}
                    onClick={() => { setOrderItem(item); setError(''); setSuccess('') }}
                  >
                    Buy Now
                  </button>
                </div>
              </article>
            )
          })}
        </div>

        {/* UNDER ₹300 SHELF */}
        {products.some(p => Number(p.price_inr) <= 300) && (
          <div style={{ marginTop: 22, paddingTop: 16, borderTop: '1px solid var(--line)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <h3 style={{ margin: 0 }}>Under ₹300</h3>
              <span className="stage-tag">Budget Starters</span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(195px, 1fr))', gap: 14 }}>
              {products.filter(p => Number(p.price_inr) <= 300).map(item => (
                <article
                  key={`u300-${item.id}`}
                  style={{
                    border: '1px solid var(--line)',
                    borderRadius: 14,
                    padding: 10,
                    background: 'var(--surface-subtle)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}
                >
                  {item.image_url && (
                    <img
                      src={item.image_url}
                      alt={item.title}
                      loading="lazy"
                      decoding="async"
                      style={{ width: '100%', height: 130, objectFit: 'cover', borderRadius: 10 }}
                    />
                  )}
                  <b style={{ fontSize: 13.5, lineHeight: 1.3 }}>{item.title}</b>
                  <div style={{ fontSize: 15, fontWeight: 800 }} className="mono">₹{item.price_inr}</div>
                  <small className="muted">{item.partner_name}</small>
                  <div style={{ display: 'flex', gap: 6, marginTop: 'auto', paddingTop: 4 }}>
                    <button
                      type="button"
                      className="btn btn-outline"
                      style={{ flex: 1, padding: '6px 8px', fontSize: 12 }}
                      onClick={() => addToCart(item, 1)}
                    >
                      + Cart
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ flex: 1, padding: '6px 8px', fontSize: 12 }}
                      onClick={() => { setOrderItem(item); setError(''); setSuccess('') }}
                    >
                      Buy Now
                    </button>
                  </div>
                </article>
              ))}
            </div>
          </div>
        )}
      </div>

      {orderItem && (
        <div className="auth-modal-backdrop" role="dialog" aria-modal="true" aria-label="Order plantation product">
          <div className="auth-modal" style={{ maxWidth: 440 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>Order {orderItem.title}</h3>
              <button type="button" className="icon-btn" aria-label="Close order modal" onClick={() => setOrderItem(null)}>
                <X size={16} />
              </button>
            </div>
            <p className="muted" style={{ margin: '0 0 12px' }}>
              {orderItem.partner_name} · ₹{orderItem.price_inr}
            </p>
            {error && <div className="alert error" style={{ marginBottom: 10 }}>{error}</div>}
            <form onSubmit={placeSingleOrder} style={{ display: 'grid', gap: 10 }}>
              <label className="field">
                <span>Your name</span>
                <input required minLength={2} value={orderForm.buyer_name} onChange={e => setOrderForm({ ...orderForm, buyer_name: e.target.value })} placeholder="e.g. Yuva" />
              </label>
              <label className="field">
                <span>Phone or email</span>
                <input required minLength={4} value={orderForm.contact} onChange={e => setOrderForm({ ...orderForm, contact: e.target.value })} placeholder="e.g. 9876543210" />
              </label>
              <label className="field">
                <span>Quantity</span>
                <input type="number" min={1} max={50} value={orderForm.quantity} onChange={e => setOrderForm({ ...orderForm, quantity: e.target.value })} />
              </label>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? 'Placing order…' : `Confirm Order (₹${(Number(orderItem.price_inr) || 0) * (Number(orderForm.quantity) || 1)})`}
              </button>
            </form>
          </div>
        </div>
      )}

      {bundleModalOpen && (
        <div className="auth-modal-backdrop" role="dialog" aria-modal="true" aria-label="Order custom plantation bundle">
          <div className="auth-modal" style={{ maxWidth: 460 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>Order Custom Plantation Bundle</h3>
              <button type="button" className="icon-btn" aria-label="Close bundle modal" onClick={() => setBundleModalOpen(false)}>
                <X size={16} />
              </button>
            </div>
            <p className="muted" style={{ margin: '0 0 10px' }}>
              {customBundle.items.length} items · {customBundle.pocketsCount} vertical pockets · Frees ~{customBundle.spaceFreedSqFt} sq.ft
            </p>
            {error && <div className="alert error" style={{ marginBottom: 10 }}>{error}</div>}
            <form onSubmit={placeBundleOrder} style={{ display: 'grid', gap: 10 }}>
              <label className="field">
                <span>Your name</span>
                <input required minLength={2} value={orderForm.buyer_name} onChange={e => setOrderForm({ ...orderForm, buyer_name: e.target.value })} placeholder="e.g. Yuva" />
              </label>
              <label className="field">
                <span>Phone or email</span>
                <input required minLength={4} value={orderForm.contact} onChange={e => setOrderForm({ ...orderForm, contact: e.target.value })} placeholder="e.g. 9876543210" />
              </label>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? 'Ordering bundle…' : `Confirm Bundle Order (₹${customBundle.subtotal})`}
              </button>
            </form>
          </div>
        </div>
      )}

      {cartModalOpen && (
        <div className="auth-modal-backdrop" role="dialog" aria-modal="true" aria-label="Plantation cart checkout">
          <div className="auth-modal" style={{ maxWidth: 480 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>Plantation Cart ({cartCount} items)</h3>
              <button type="button" className="icon-btn" aria-label="Close cart modal" onClick={() => setCartModalOpen(false)}>
                <X size={16} />
              </button>
            </div>
            <div style={{ display: 'grid', gap: 8, marginBottom: 12 }}>
              {cart.map(entry => (
                <div key={entry.item.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '8px 10px', borderRadius: 10, border: '1px solid var(--line)' }}>
                  <div style={{ minWidth: 0 }}>
                    <b style={{ fontSize: 13 }}>{entry.item.title}</b>
                    <small className="muted" style={{ display: 'block' }}>₹{entry.item.price_inr} each</small>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <button type="button" className="icon-btn" aria-label="Decrease quantity" onClick={() => updateCartQty(entry.item.id, -1)}><Minus size={13} /></button>
                    <b className="mono">{entry.qty}</b>
                    <button type="button" className="icon-btn" aria-label="Increase quantity" onClick={() => updateCartQty(entry.item.id, 1)}><Plus size={13} /></button>
                    <button type="button" className="icon-btn" aria-label="Remove item" onClick={() => updateCartQty(entry.item.id, -entry.qty)}><Trash2 size={13} /></button>
                  </div>
                </div>
              ))}
            </div>
            {error && <div className="alert error" style={{ marginBottom: 10 }}>{error}</div>}
            <form onSubmit={checkoutCart} style={{ display: 'grid', gap: 10 }}>
              <label className="field">
                <span>Your name</span>
                <input required minLength={2} value={orderForm.buyer_name} onChange={e => setOrderForm({ ...orderForm, buyer_name: e.target.value })} placeholder="e.g. Yuva" />
              </label>
              <label className="field">
                <span>Phone or email</span>
                <input required minLength={4} value={orderForm.contact} onChange={e => setOrderForm({ ...orderForm, contact: e.target.value })} placeholder="e.g. 9876543210" />
              </label>
              <button type="submit" className="btn btn-primary" disabled={busy || !cart.length}>
                {busy ? 'Placing order…' : `Confirm Cart Order (₹${cartTotal})`}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* LIVE ORDER HISTORY & RECEIPT TRACKER */}
      <div className="panel" style={{ marginTop: 18 }}>
        <div className="panel-title">
          <div>
            <h3>Recent Plantation Orders</h3>
            <p>Live order receipts and status recorded in your local database.</p>
          </div>
          <span className="stage-tag">{orders.length} orders</span>
        </div>
        {orders.length > 0 ? (
          <ul className="compact-list">
            {orders.slice(0, 8).map(o => (
              <li key={o.id}>
                <b>#{o.id}</b> · {o.item_title || o.item_id} × {o.quantity} (<span className="mono">₹{o.total_inr}</span>) — <span className="stage-tag">{o.status}</span> <small className="muted">({o.created_at?.slice(0, 10)})</small>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No orders placed yet. Build a bundle or add items to your cart above.</p>
        )}
      </div>
    </section>
  )
}
