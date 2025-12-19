#!/bin/bash
set -e

echo "=========================================="
echo "Refresh Data - DateBites Pipeline"
echo "=========================================="
echo ""

# Colores para output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_step() {
    echo -e "${YELLOW}[STEP]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

# Paso 1: Levantar servicios base (sin jobs)
print_step "1. Levantando servicios base (db, api, adminer)..."
docker compose up -d --build db api adminer
print_success "Servicios base levantados"

# Esperar a que la DB esté lista
print_step "Esperando a que la base de datos esté lista..."
sleep 5

# Paso 2: Ejecutar collector
print_step "2. Ejecutando collector de promociones..."
if docker compose run --rm collect_promos; then
    print_success "Collector ejecutado exitosamente"
else
    echo "❌ Error: El collector falló"
    exit 1
fi

# Paso 3: Seed desde CSV maestro
print_step "3. Cargando promociones desde CSV maestro a la base de datos..."
if CSV_PATH=seed/promos_cdmx.csv docker compose run --rm seed_promos; then
    print_success "Seed completado"
else
    echo "❌ Error: El seed falló"
    exit 1
fi

# Paso 4: Verificaciones
print_step "4. Verificando datos en la base de datos..."

# Total de filas
TOTAL=$(docker compose exec -T db psql -U postgres -d datebites -t -c "SELECT COUNT(*) FROM promotions;" | tr -d ' ')
echo "  • Total de promociones: $TOTAL"

# Filas por categoría
echo "  • Promociones por categoría:"
docker compose exec -T db psql -U postgres -d datebites -c "SELECT category, COUNT(*) as count FROM promotions GROUP BY category ORDER BY count DESC;"

# Verificar que no hay source_url vacío
EMPTY_URLS=$(docker compose exec -T db psql -U postgres -d datebites -t -c "SELECT COUNT(*) FROM promotions WHERE source_url IS NULL OR source_url = '';" | tr -d ' ')
if [ "$EMPTY_URLS" != "0" ]; then
    echo "  ⚠️  Advertencia: Hay $EMPTY_URLS promociones con source_url vacío"
else
    echo "  ✓ No hay promociones con source_url vacío"
fi

# Contar filas en CSV
CSV_ROWS=0
if [ -f "seed/promos_cdmx.csv" ]; then
    CSV_LINES=$(wc -l < seed/promos_cdmx.csv | tr -d ' ')
    CSV_ROWS=$((CSV_LINES - 1))  # Restar header
    echo "  • Filas en CSV maestro: $CSV_ROWS"
fi

# Obtener conteo por categoría
echo ""
echo "=========================================="
echo -e "${GREEN}✓ REFRESH OK${NC}"
echo "=========================================="
echo "CSV rows: $CSV_ROWS"
echo "DB rows: $TOTAL"
echo ""
echo "By category:"
docker compose exec -T db psql -U postgres -d datebites -t -c "SELECT category || ': ' || COUNT(*) FROM promotions GROUP BY category ORDER BY COUNT(*) DESC;" | sed 's/^/  /'
echo "=========================================="
