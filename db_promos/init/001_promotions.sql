CREATE TABLE IF NOT EXISTS promotions (
  id BIGSERIAL PRIMARY KEY,

  dedupe_key TEXT NOT NULL UNIQUE,
  source_domain TEXT NOT NULL,
  promo_title_norm TEXT NOT NULL,

  brand_name TEXT NOT NULL,
  category TEXT NOT NULL,
  promo_title TEXT NOT NULL,
  promo_description TEXT,
  promo_type TEXT,
  days_applicable TEXT,
  time_window TEXT,
  locations TEXT NOT NULL,
  channel TEXT NOT NULL,
  conditions TEXT,
  start_date DATE,
  end_date DATE,
  price_or_discount TEXT,
  source_name TEXT NOT NULL,
  source_url TEXT NOT NULL,
  last_verified_date DATE NOT NULL,

  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Opcional: índices para búsqueda
CREATE INDEX IF NOT EXISTS idx_promotions_category ON promotions(category);
CREATE INDEX IF NOT EXISTS idx_promotions_brand_name ON promotions(brand_name);
CREATE INDEX IF NOT EXISTS idx_promotions_last_verified_date ON promotions(last_verified_date);
