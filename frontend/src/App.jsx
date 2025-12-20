import { useState, useEffect } from 'react'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || '/api'

function App() {
  const [activeTab, setActiveTab] = useState('promos')
  const [filters, setFilters] = useState({
    category: '',
    channel: '',
    brand_name: '',
    promo_type: '',
    day: '',
    time_from: '',
    time_to: '',
    q: ''
  })
  const [promotions, setPromotions] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [meta, setMeta] = useState({
    categories: [],
    channels: [],
    promo_types: [],
    brands: [],
    days: []
  })
  const [showConditions, setShowConditions] = useState({})
  const [total, setTotal] = useState(0)

  // Cargar metadatos al inicio
  useEffect(() => {
    fetch(`${API_URL}/promotions/filters`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then((data) => setMeta(data))
      .catch((err) => {
        console.error('Error cargando meta:', err)
        setError(`Error cargando filtros: ${err.message}`)
      })
  }, [])

  // Cargar promociones automáticamente al inicio
  useEffect(() => {
    const loadInitial = async () => {
      setLoading(true)
      setError(null)
      try {
        const response = await fetch(`${API_URL}/promotions?limit=50`)
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`)
        }
        const data = await response.json()
        const items = data.items || data.promotions || []
        setPromotions(items)

        const t = Number(data.total)
        setTotal(Number.isFinite(t) ? t : items.length)

        if (items.length === 0) {
          setError('No se encontraron promociones. Intenta aplicar filtros diferentes.')
        }
      } catch (error) {
        console.error('Error cargando promociones iniciales:', error)
        setError(`Error cargando promociones: ${error.message}`)
        setPromotions([])
      } finally {
        setLoading(false)
      }
    }
    loadInitial()
  }, [])

  // Aplicar filtros (acepta override para evitar el bug del reset)
  const handleApply = async (overrideFilters) => {
    const f = overrideFilters ?? filters

    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()

      if (f.category && f.category !== 'Todas') params.append('category', f.category)
      if (f.channel && f.channel !== 'Todos') params.append('channel', f.channel)
      if (f.brand_name && f.brand_name !== 'Todas') params.append('brand_name', f.brand_name)
      if (f.promo_type) params.append('promo_type', f.promo_type)
      if (f.day && f.day !== 'Todos') params.append('day', f.day)
      if (f.time_from) params.append('time_from', f.time_from)
      if (f.time_to) params.append('time_to', f.time_to)
      if (f.q && f.q.trim() !== '') params.append('q', f.q.trim())

      params.append('limit', '50')

      const response = await fetch(`${API_URL}/promotions?${params}`)
      if (!response.ok) {
        const errorText = await response.text()
        throw new Error(`HTTP ${response.status}: ${errorText}`)
      }

      const data = await response.json()
      const items = data.items || data.promotions || []
      setPromotions(items)

      const t = Number(data.total)
      setTotal(Number.isFinite(t) ? t : items.length)

      if (items.length === 0) {
        setError('No se encontraron promociones con estos filtros. Intenta con otros criterios.')
      }
    } catch (error) {
      console.error('Error cargando promociones:', error)
      setError(`Error: ${error.message}`)
      setPromotions([])
    } finally {
      setLoading(false)
    }
  }

  // Reiniciar filtros (sin race condition)
  const handleReset = () => {
    const emptyFilters = {
      category: '',
      channel: '',
      brand_name: '',
      promo_type: '',
      day: '',
      time_from: '',
      time_to: '',
      q: ''
    }

    setFilters(emptyFilters)
    setError(null)
    setPromotions([])
    setShowConditions({})
    handleApply(emptyFilters)
  }

  // Presets para Dates
  const datePresets = {
    Casual: { category: 'restaurantes', promo_type: 'combo|2x1' },
    Cine: { category: 'cine', promo_type: '2x1' },
    Cena: { category: 'restaurantes', time_from: '18:00', time_to: '22:00' },
    'Low budget': { promo_type: 'descuento|2x1', category: 'restaurantes' }
  }

  const handlePreset = (presetName) => {
    const preset = datePresets[presetName]
    setFilters((prev) => ({ ...prev, ...preset }))
  }

  const toggleConditions = (id) => {
    setShowConditions((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const promoTypeChips =
    meta.promo_types && meta.promo_types.length > 0
      ? meta.promo_types
      : ['2x1', 'cupón', 'combo', 'descuento', 'app-only', 'bundle', 'loyalty']

  const fallbackDays = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
  const days = meta?.days?.length ? meta.days : fallbackDays

  // Helpers para cards (para “limpiar” datos tipo @handle)
  const clean = (v) => (v ?? '').toString().trim()
  const isHandle = (s) => s.startsWith('@') && s.length > 1
  const pretty = (s) => clean(s).replaceAll('|', ' · ')

  const getCardTitle = (p) =>
    clean(p.brand_name) || clean(p.source_name) || clean(p.source_domain) || 'Promoción'

  const getHandle = (p) => {
    const t = clean(p.promo_title)
    return isHandle(t) ? t : ''
  }

  const getDescription = (p) => {
    const d = clean(p.promo_description)
    const t = clean(p.promo_title)
    const h = getHandle(p)
    if (!d) return ''
    if (d === t) return ''
    if (h && d === h) return ''
    return d
  }

  const getBadges = (p) =>
    [p.category, p.promo_type, p.locations, p.channel].map(pretty).filter(Boolean).slice(0, 4)


  const sanitizeItems = (items) => {
    const cleaned = items.filter((p) => {
      const title = (p.promo_title || '').trim()
      const desc = (p.promo_description || '').trim()
      const url = (p.source_url || '').toLowerCase()
      const promoType = (p.promo_type || '').trim()
      const price = (p.price_or_discount || '').trim()
      const time = (p.time_window || '').trim()

      // 1) Quitar cards tipo "@handle" sin info real
      if (title.startsWith('@') && (desc === '' || desc === title)) return false

      // 2) Quitar “términos y condiciones” que no traen tipo/price/horario
      if (url.includes('terminos') && !promoType && !price && !time) return false

      return true
    })

    // 3) Evitar 30 tarjetas iguales del mismo brand (cap por marca)
    const cap = 8
    const count = new Map()
    const out = []
    for (const p of cleaned) {
      const k = p.brand_name || p.source_name || p.source_domain || 'Otra'
      const n = count.get(k) || 0
      if (n >= cap) continue
      count.set(k, n + 1)
      out.push(p)
    }
    return out
  }



  return (
    <div className="app">
      {/* Header fijo */}
      <header className="header">
        <button className="btn-header" onClick={handleReset}>
          Reiniciar
        </button>
        <h1 className="title">Promos & Dates</h1>
        <button className="btn-header btn-primary" onClick={() => handleApply()}>
          Aplicar
        </button>
      </header>

      <div className="container">
        {/* Panel de filtros */}
        <aside className="filters-panel">
          {/* Ubicación */}
          <section className="filter-section">
            <h3>Ubicación</h3>
            <div className="location-display">CDMX</div>
          </section>

          {/* Horario */}
          <section className="filter-section">
            <h3>Horario</h3>
            <div className="time-inputs">
              <div>
                <label>Desde</label>
                <input
                  type="time"
                  value={filters.time_from}
                  onChange={(e) => setFilters((prev) => ({ ...prev, time_from: e.target.value }))}
                />
              </div>
              <div>
                <label>Hasta</label>
                <input
                  type="time"
                  value={filters.time_to}
                  onChange={(e) => setFilters((prev) => ({ ...prev, time_to: e.target.value }))}
                />
              </div>
            </div>
          </section>

          {/* Tabs */}
          <section className="filter-section">
            <div className="tabs">
              <button
                className={`tab ${activeTab === 'promos' ? 'active' : ''}`}
                onClick={() => setActiveTab('promos')}
              >
                Promos
              </button>
              <button
                className={`tab ${activeTab === 'dates' ? 'active' : ''}`}
                onClick={() => setActiveTab('dates')}
              >
                Dates
              </button>
            </div>

            {/* Contenido de tabs */}
            {activeTab === 'promos' && (
              <div className="tab-content">
                {/* Categoría */}
                <div className="filter-group">
                  <label>Categoría</label>
                  <select
                    value={filters.category}
                    onChange={(e) => setFilters((prev) => ({ ...prev, category: e.target.value }))}
                  >
                    <option value="">Todas</option>
                    {meta.categories?.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Canal */}
                <div className="filter-group">
                  <label>Canal</label>
                  <select
                    value={filters.channel}
                    onChange={(e) => setFilters((prev) => ({ ...prev, channel: e.target.value }))}
                  >
                    <option value="">Todos</option>
                    {meta.channels?.map((ch) => (
                      <option key={ch} value={ch}>
                        {ch}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Marca */}
                <div className="filter-group">
                  <label>Marca</label>
                  <select
                    value={filters.brand_name}
                    onChange={(e) =>
                      setFilters((prev) => ({ ...prev, brand_name: e.target.value }))
                    }
                  >
                    <option value="">Todas</option>
                    {meta.brands?.map((brand) => (
                      <option key={brand} value={brand}>
                        {brand}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Día */}
                <div className="filter-group">
                  <label>Día</label>
                  <select
                    value={filters.day}
                    onChange={(e) => setFilters((prev) => ({ ...prev, day: e.target.value }))}
                  >
                    <option value="">Todos</option>
                    {days.map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Servicios (chips) */}
                <div className="filter-group">
                  <label>Servicios</label>
                  <div className="chips">
                    {promoTypeChips.map((type) => (
                      <button
                        key={type}
                        className={`chip ${filters.promo_type.includes(type) ? 'active' : ''}`}
                        onClick={() => {
                          const current = filters.promo_type.split('|').filter((t) => t)
                          const newTypes = current.includes(type)
                            ? current.filter((t) => t !== type).join('|')
                            : [...current, type].join('|')
                          setFilters((prev) => ({ ...prev, promo_type: newTypes }))
                        }}
                      >
                        {type}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Búsqueda */}
                <div className="filter-group">
                  <label>Buscar</label>
                  <input
                    type="text"
                    placeholder="Buscar promociones..."
                    value={filters.q}
                    onChange={(e) => setFilters((prev) => ({ ...prev, q: e.target.value }))}
                  />
                </div>
              </div>
            )}

            {activeTab === 'dates' && (
              <div className="tab-content">
                <div className="filter-group">
                  <label>Presets</label>
                  <div className="chips">
                    {Object.keys(datePresets).map((preset) => (
                      <button
                        key={preset}
                        className="chip preset"
                        onClick={() => handlePreset(preset)}
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Botón aplicar en mobile */}
          <button className="btn-apply-mobile" onClick={() => handleApply()}>
            Aplicar filtros
          </button>
        </aside>

        {/* Resultados */}
        <main className="results">
          {loading && <div className="loading">Cargando...</div>}

          {!loading && error && (
            <div className="empty-state">
              <p>{error}</p>
            </div>
          )}

          {!loading && !error && promotions.length === 0 && (
            <div className="empty-state">
              <p>No hay promociones. Aplica filtros para ver resultados.</p>
            </div>
          )}

          {!loading && promotions.length > 0 && (
            <>
              <div className="results-header">
                <h2>
                  Mostrando {promotions.length} de {total || promotions.length} promociones
                </h2>
              </div>

              <div className="promo-cards">
                {promotions.map((promo, idx) => {
                  const key = promo.id || idx
                  const title = getCardTitle(promo)
                  const handle = getHandle(promo)
                  const desc = getDescription(promo)
                  const badges = getBadges(promo)

                  return (
                    <div key={key} className="promo-card">
                      <div className="card-header">
                        <h3 className="brand-name">{title}</h3>
                        {promo.price_or_discount && (
                          <span className="price-badge">{promo.price_or_discount}</span>
                        )}
                      </div>

                      {handle && <div className="handle">{handle}</div>}

                      {badges.length > 0 && (
                        <div className="badges">
                          {badges.map((b) => (
                            <span key={b} className="badge">
                              {b}
                            </span>
                          ))}
                        </div>
                      )}

                      {desc && <p className="promo-description">{desc}</p>}

                      <div className="card-details">
                        {promo.days_applicable && (
                          <div className="detail-item">
                            <strong>Días:</strong> {promo.days_applicable}
                          </div>
                        )}

                        {promo.time_window && (
                          <div className="detail-item">
                            <strong>Horario:</strong> {promo.time_window}
                          </div>
                        )}

                        {promo.conditions && (
                          <div className="detail-item">
                            <button className="btn-toggle" onClick={() => toggleConditions(key)}>
                              {showConditions[key] ? 'Ocultar' : 'Ver'} condiciones
                            </button>
                            {showConditions[key] && <p className="conditions">{promo.conditions}</p>}
                          </div>
                        )}

                        <div className="meta-row">
                          <span className="meta-item">
                            Fuente: {promo.source_domain || promo.source_name || '—'}
                          </span>
                          {promo.last_verified_date && (
                            <span className="meta-item">Verificado: {promo.last_verified_date}</span>
                          )}
                        </div>

                        {promo.source_url && (
                          <div className="detail-item">
                            <a
                              href={promo.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="source-link"
                            >
                              Abrir fuente →
                            </a>
                          </div>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  )
}

export default App
