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
  const [meta, setMeta] = useState({ categories: [], channels: [], promo_types: [], brands: [], days: [] })
  const [showConditions, setShowConditions] = useState({})

  // Cargar metadatos al inicio
  useEffect(() => {
    fetch(`${API_URL}/promotions/filters`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.json()
      })
      .then(data => setMeta(data))
      .catch(err => {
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
        setPromotions(data.items || data.promotions || [])
        if ((data.items || data.promotions || []).length === 0) {
          setError("No se encontraron promociones. Intenta aplicar filtros diferentes.")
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
  }, []) // Solo al montar

  // Aplicar filtros
  const handleApply = async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      // Solo agregar filtros que no estén vacíos y no sean "Todas"/"Todos"
      if (filters.category && filters.category !== '' && filters.category !== 'Todas') {
        params.append('category', filters.category)
      }
      if (filters.channel && filters.channel !== '' && filters.channel !== 'Todos') {
        params.append('channel', filters.channel)
      }
      if (filters.brand_name && filters.brand_name !== '' && filters.brand_name !== 'Todas') {
        params.append('brand_name', filters.brand_name)
      }
      if (filters.promo_type && filters.promo_type !== '') {
        params.append('promo_type', filters.promo_type)
      }
      if (filters.day && filters.day !== '' && filters.day !== 'Todos') {
        params.append('day', filters.day)
      }
      if (filters.time_from && filters.time_from !== '') {
        params.append('time_from', filters.time_from)
      }
      if (filters.time_to && filters.time_to !== '') {
        params.append('time_to', filters.time_to)
      }
      if (filters.q && filters.q.trim() !== '') {
        params.append('q', filters.q.trim())
      }
      params.append('limit', '50')

      const response = await fetch(`${API_URL}/promotions?${params}`)
      if (!response.ok) {
        const errorText = await response.text()
        throw new Error(`HTTP ${response.status}: ${errorText}`)
      }
      const data = await response.json()
      // La API ahora retorna { items: [...], total: N }
      const items = data.items || data.promotions || []
      setPromotions(items)
      if (items.length === 0) {
        setError("No se encontraron promociones con estos filtros. Intenta con otros criterios.")
      }
    } catch (error) {
      console.error('Error cargando promociones:', error)
      setError(`Error: ${error.message}`)
      setPromotions([])
    } finally {
      setLoading(false)
    }
  }

  // Reiniciar filtros
  const handleReset = () => {
    setFilters({
      category: '',
      channel: '',
      brand_name: '',
      promo_type: '',
      day: '',
      time_from: '',
      time_to: '',
      q: ''
    })
    setError(null)
    setPromotions([])
    // Recargar sin filtros
    handleApply()
  }

  // Presets para Dates
  const datePresets = {
    'Casual': { category: 'restaurantes', promo_type: 'combo|2x1' },
    'Cine': { category: 'cine', promo_type: '2x1' },
    'Cena': { category: 'restaurantes', time_from: '18:00', time_to: '22:00' },
    'Low budget': { promo_type: 'descuento|2x1', category: 'restaurantes' }
  }

  const handlePreset = (presetName) => {
    const preset = datePresets[presetName]
    setFilters(prev => ({ ...prev, ...preset }))
  }

  const toggleConditions = (id) => {
    setShowConditions(prev => ({ ...prev, [id]: !prev[id] }))
  }

  const promoTypeChips = meta.promo_types && meta.promo_types.length > 0 
    ? meta.promo_types 
    : ['2x1', 'cupón', 'combo', 'descuento', 'app-only', 'bundle', 'loyalty']

  return (
    <div className="app">
      {/* Header fijo */}
      <header className="header">
        <button className="btn-header" onClick={handleReset}>Reiniciar</button>
        <h1 className="title">Promos & Dates</h1>
        <button className="btn-header btn-primary" onClick={handleApply}>Aplicar</button>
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
                  onChange={(e) => setFilters(prev => ({ ...prev, time_from: e.target.value }))}
                />
              </div>
              <div>
                <label>Hasta</label>
                <input
                  type="time"
                  value={filters.time_to}
                  onChange={(e) => setFilters(prev => ({ ...prev, time_to: e.target.value }))}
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
                    onChange={(e) => setFilters(prev => ({ ...prev, category: e.target.value }))}
                  >
                    <option value="">Todas</option>
                    {meta.categories && meta.categories.map(cat => (
                      <option key={cat} value={cat}>{cat}</option>
                    ))}
                  </select>
                </div>

                {/* Canal */}
                <div className="filter-group">
                  <label>Canal</label>
                  <select
                    value={filters.channel}
                    onChange={(e) => setFilters(prev => ({ ...prev, channel: e.target.value }))}
                  >
                    <option value="">Todos</option>
                    {meta.channels && meta.channels.map(ch => (
                      <option key={ch} value={ch}>{ch}</option>
                    ))}
                  </select>
                </div>

                {/* Marca */}
                <div className="filter-group">
                  <label>Marca</label>
                  <select
                    value={filters.brand_name}
                    onChange={(e) => setFilters(prev => ({ ...prev, brand_name: e.target.value }))}
                  >
                    <option value="">Todas</option>
                    {meta.brands && meta.brands.map(brand => (
                      <option key={brand} value={brand}>{brand}</option>
                    ))}
                  </select>
                </div>

                {/* Día */}
                <div className="filter-group">
                  <label>Día</label>
                  <select
                    value={filters.day}
                    onChange={(e) => setFilters(prev => ({ ...prev, day: e.target.value }))}
                  >
                    <option value="">Todos</option>
                    {days.map(d => (
                      <option key={d} value={d}>{d}</option>
                    ))}
                  </select>
                </div>

                {/* Servicios (chips) */}
                <div className="filter-group">
                  <label>Servicios</label>
                  <div className="chips">
                    {promoTypeChips.map(type => (
                      <button
                        key={type}
                        className={`chip ${filters.promo_type.includes(type) ? 'active' : ''}`}
                        onClick={() => {
                          const current = filters.promo_type.split('|').filter(t => t)
                          const newTypes = current.includes(type)
                            ? current.filter(t => t !== type).join('|')
                            : [...current, type].join('|')
                          setFilters(prev => ({ ...prev, promo_type: newTypes }))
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
                    onChange={(e) => setFilters(prev => ({ ...prev, q: e.target.value }))}
                  />
                </div>
              </div>
            )}

            {activeTab === 'dates' && (
              <div className="tab-content">
                <div className="filter-group">
                  <label>Presets</label>
                  <div className="chips">
                    {Object.keys(datePresets).map(preset => (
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
          <button className="btn-apply-mobile" onClick={handleApply}>
            Aplicar filtros
          </button>
        </aside>

        {/* Resultados */}
        <main className="results">
          {loading && <div className="loading">Cargando...</div>}
          {!loading && promotions.length === 0 && (
            <div className="empty-state">
              <p>No hay promociones. Aplica filtros para ver resultados.</p>
            </div>
          )}
          {!loading && promotions.length > 0 && (
            <>
              <div className="results-header">
                <h2>{promotions.length} promociones encontradas</h2>
              </div>
              <div className="promo-cards">
                {promotions.map((promo, idx) => (
                  <div key={promo.id || idx} className="promo-card">
                    <div className="card-header">
                      <h3 className="brand-name">{promo.brand_name}</h3>
                      {promo.price_or_discount && (
                        <span className="price-badge">{promo.price_or_discount}</span>
                      )}
                    </div>
                    <h4 className="promo-title">{promo.promo_title}</h4>
                    {promo.promo_description && (
                      <p className="promo-description">{promo.promo_description}</p>
                    )}
                    <div className="card-details">
                      <div className="detail-item">
                        <strong>Ubicación:</strong> {promo.locations}
                      </div>
                      <div className="detail-item">
                        <strong>Canal:</strong> {promo.channel}
                      </div>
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
                          <button
                            className="btn-toggle"
                            onClick={() => toggleConditions(promo.id || idx)}
                          >
                            {showConditions[promo.id || idx] ? 'Ocultar' : 'Ver'} condiciones
                          </button>
                          {showConditions[promo.id || idx] && (
                            <p className="conditions">{promo.conditions}</p>
                          )}
                        </div>
                      )}
                      {promo.source_url && (
                        <div className="detail-item">
                          <a href={promo.source_url} target="_blank" rel="noopener noreferrer" className="source-link">
                            Ver promoción →
                          </a>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  )
}

export default App
