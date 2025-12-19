#!/bin/bash
set -e

echo "=========================================="
echo "Init Promos - Pipeline completo"
echo "=========================================="
echo ""

# Esperar a que Postgres esté listo usando Python
echo "Esperando a que PostgreSQL esté listo..."
python3 << 'EOF'
import time
import psycopg
import os

dsn = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@db:5432/datebites")
max_retries = 30
retry_count = 0

while retry_count < max_retries:
    try:
        conn = psycopg.connect(dsn, connect_timeout=2)
        conn.close()
        print("✓ PostgreSQL listo")
        exit(0)
    except Exception:
        retry_count += 1
        time.sleep(2)
        print(f"  Esperando PostgreSQL... ({retry_count}/{max_retries})")

print("❌ Error: No se pudo conectar a PostgreSQL después de 60 segundos")
exit(1)
EOF

echo ""

# Paso 1: Ejecutar collector (opcional, puede fallar si no hay internet)
echo "Paso 1: Ejecutando collector..."
python ingestor/collect_from_web.py || {
    echo "⚠️  Collector falló, continuando con CSV existente..."
}
echo ""

# Paso 2: Verificar que existe el CSV maestro
if [ ! -f "seed/promos_cdmx.csv" ]; then
    echo "❌ Error: seed/promos_cdmx.csv no existe"
    exit 1
fi

# Verificar que el CSV tiene contenido
CSV_LINES=$(wc -l < seed/promos_cdmx.csv | tr -d ' ')
if [ "$CSV_LINES" -lt "2" ]; then
    echo "❌ Error: seed/promos_cdmx.csv está vacío o solo tiene header"
    exit 1
fi

echo "✓ CSV maestro válido con $((CSV_LINES - 1)) filas"
echo ""

# Paso 3: Ejecutar seeder
echo "Paso 2: Cargando promociones a la base de datos..."
export CSV_PATH=seed/promos_cdmx.csv
python ingestor/seed_from_csv.py
echo ""

echo "=========================================="
echo "✓ Init Promos completado"
echo "=========================================="
