import os
import csv
import re
import hashlib
import urllib.parse
from datetime import datetime, date

import psycopg


CSV_PATH = os.environ.get("CSV_PATH", "seed/promos_cdmx.csv")
DSN = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@db:5432/datebites")

REQUIRED = [
    "brand_name",
    "category",
    "promo_title",
    "locations",
    "channel",
    "source_name",
    "source_url",
]

CSV_FIELDS = [
    "brand_name","category","promo_title","promo_description","promo_type","days_applicable",
    "time_window","locations","channel","conditions","start_date","end_date",
    "price_or_discount","source_name","source_url","last_verified_date"
]

INSERT_COLS = [
    "dedupe_key","source_domain","promo_title_norm",
    "brand_name","category","promo_title","promo_description","promo_type",
    "days_applicable","time_window","locations","channel","conditions",
    "start_date","end_date","price_or_discount","source_name","source_url","last_verified_date"
]

def parse_date(s: str | None):
    if not s:
        return None
    s = s.strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        # Si viene basura, lo dejamos NULL en vez de tronar todo
        return None

def norm_title(s: str | None) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s

def get_domain(url: str | None) -> str:
    try:
        netloc = urllib.parse.urlparse((url or "").strip()).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""

def make_dedupe_key(domain: str, source_url: str, title_norm: str, start_date, end_date, channel: str) -> str:
    """Genera dedupe_key incluyendo domain, source_url, title_norm, dates y channel."""
    base = f"{domain}|{source_url.strip()}|{title_norm}|{start_date or ''}|{end_date or ''}|{channel or ''}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()



UPSERT_SQL = f"""
INSERT INTO promotions ({", ".join(INSERT_COLS)})
VALUES (
  %(dedupe_key)s, %(source_domain)s, %(promo_title_norm)s,
  %(brand_name)s, %(category)s, %(promo_title)s, %(promo_description)s, %(promo_type)s,
  %(days_applicable)s, %(time_window)s, %(locations)s, %(channel)s, %(conditions)s,
  %(start_date)s, %(end_date)s, %(price_or_discount)s, %(source_name)s, %(source_url)s, %(last_verified_date)s
)
ON CONFLICT (dedupe_key) DO UPDATE SET
  source_domain      = EXCLUDED.source_domain,
  promo_title_norm   = EXCLUDED.promo_title_norm,
  brand_name         = EXCLUDED.brand_name,
  category           = EXCLUDED.category,
  promo_title        = EXCLUDED.promo_title,
  promo_description  = EXCLUDED.promo_description,
  promo_type         = EXCLUDED.promo_type,
  days_applicable    = EXCLUDED.days_applicable,
  time_window        = EXCLUDED.time_window,
  locations          = EXCLUDED.locations,
  channel            = EXCLUDED.channel,
  conditions         = EXCLUDED.conditions,
  start_date         = EXCLUDED.start_date,
  end_date           = EXCLUDED.end_date,
  price_or_discount  = EXCLUDED.price_or_discount,
  source_name        = EXCLUDED.source_name,
  source_url         = EXCLUDED.source_url,
  last_verified_date = EXCLUDED.last_verified_date,
  updated_at         = NOW()
;
"""

def main():
    if not os.path.exists(CSV_PATH):
        raise SystemExit(f"CSV no encontrado: {CSV_PATH}")

    rows = []
    skipped = []
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in CSV_FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit(f"CSV header incompleto. Faltan columnas: {missing}")

        for i, r in enumerate(reader, start=2):
            # valida requeridos
            bad = [k for k in REQUIRED if not (r.get(k) or "").strip()]
            if bad:
                reason = f"faltan campos requeridos: {bad}"
                skipped.append((i, reason))
                print(f"[SKIP] línea {i}: {reason}")
                continue

            source_url = (r.get("source_url") or "").strip()
            if not source_url:
                reason = "source_url vacío"
                skipped.append((i, reason))
                print(f"[SKIP] línea {i}: {reason}")
                continue

            domain = get_domain(source_url)
            title_norm = norm_title(r.get("promo_title"))
            channel = (r.get("channel") or "").strip()

            sd = parse_date(r.get("start_date"))
            ed = parse_date(r.get("end_date"))
            lvd = parse_date(r.get("last_verified_date")) or date.today()

            # Default locations = "CDMX" si viene vacío
            locations = (r.get("locations") or "").strip()
            if not locations:
                locations = "CDMX"

            payload = {
                "dedupe_key": make_dedupe_key(domain, source_url, title_norm, sd, ed, channel),
                "source_domain": domain or "unknown",
                "promo_title_norm": title_norm or "unknown",

                "brand_name": (r.get("brand_name") or "").strip(),
                "category": (r.get("category") or "").strip(),
                "promo_title": (r.get("promo_title") or "").strip(),
                "promo_description": (r.get("promo_description") or "").strip(),
                "promo_type": (r.get("promo_type") or "").strip(),
                "days_applicable": (r.get("days_applicable") or "").strip(),
                "time_window": (r.get("time_window") or "").strip(),
                "locations": locations,
                "channel": channel,
                "conditions": (r.get("conditions") or "").strip(),
                "start_date": sd,
                "end_date": ed,
                "price_or_discount": (r.get("price_or_discount") or "").strip(),
                "source_name": (r.get("source_name") or "").strip(),
                "source_url": source_url,
                "last_verified_date": lvd,
            }
            rows.append(payload)

    if not rows:
        raise SystemExit("No hay filas válidas para insertar.")

    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.executemany(UPSERT_SQL, rows)
        conn.commit()

    print("\n" + "=" * 60)
    print("REPORTE FINAL - SEED")
    print("=" * 60)
    print(f"✅ Upserted: {len(rows)} filas desde {CSV_PATH}")
    if skipped:
        print(f"⏭️  Skipped: {len(skipped)} filas")
        for line_num, reason in skipped[:10]:  # Mostrar máximo 10
            print(f"  • línea {line_num}: {reason}")
        if len(skipped) > 10:
            print(f"  • ... y {len(skipped) - 10} más")
    else:
        print("⏭️  Skipped: 0 filas")
    print("=" * 60)

if __name__ == "__main__":
    main()
