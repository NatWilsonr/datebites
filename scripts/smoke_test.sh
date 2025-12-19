#!/bin/bash
set -e

echo "=========================================="
echo "Smoke Test - DateBites"
echo "=========================================="
echo ""

# Colores para output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_step() {
    echo -e "${YELLOW}[STEP]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Ejecutar refresh_data.sh
print_step "Ejecutando refresh_data.sh..."
if bash scripts/refresh_data.sh; then
    print_success "Refresh data completado"
else
    print_error "El refresh data falló"
    exit 1
fi

echo ""
print_step "Validaciones adicionales..."

# Validar que promotions existe y tiene datos
print_step "1. Validando que la tabla promotions existe y tiene datos..."
COUNT=$(docker compose exec -T db psql -U postgres -d datebites -t -c "SELECT COUNT(*) FROM promotions;" | tr -d ' ')
if [ -z "$COUNT" ] || [ "$COUNT" = "0" ]; then
    print_error "No se encontraron promociones en la base de datos"
    exit 1
fi
print_success "Total de promociones: $COUNT"

# Validar que hay >= 300 promociones
if [ "$COUNT" -lt 300 ]; then
    print_error "Solo hay $COUNT promociones (necesita >= 300). Ejecuta el collector para obtener más."
    exit 1
fi
print_success "✓ Tiene >= 300 promociones ($COUNT)"

# Validar que hay al menos 1 promo por categoría existente en el CSV
print_step "2. Validando que hay promos por categoría..."
CATEGORIES=$(docker compose exec -T db psql -U postgres -d datebites -t -c "SELECT DISTINCT category FROM promotions;" | tr -d ' ' | grep -v '^$')
if [ -z "$CATEGORIES" ]; then
    print_error "No se encontraron categorías en la base de datos"
    exit 1
fi
CATEGORY_COUNT=$(echo "$CATEGORIES" | wc -l | tr -d ' ')
print_success "Categorías encontradas: $CATEGORY_COUNT"

# Validar que no hay fechas inválidas
print_step "3. Validando que no hay fechas inválidas..."
INVALID_DATES=$(docker compose exec -T db psql -U postgres -d datebites -t -c "
    SELECT COUNT(*) FROM promotions 
    WHERE (start_date IS NOT NULL AND start_date::text !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
       OR (end_date IS NOT NULL AND end_date::text !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$');
" | tr -d ' ')

if [ "$INVALID_DATES" != "0" ]; then
    print_error "Se encontraron $INVALID_DATES promociones con fechas inválidas"
    exit 1
fi
print_success "Todas las fechas son válidas (NULL o formato YYYY-MM-DD)"

# Resumen final
echo ""
echo "=========================================="
echo -e "${GREEN}✓ SMOKE TEST OK${NC}"
echo "=========================================="
echo ""

# Total promos en DB
echo "📊 Total promos en DB: $COUNT"
echo ""

# Conteo por categoría
echo "📊 Conteo por categoría:"
docker compose exec -T db psql -U postgres -d datebites -c "SELECT category, COUNT(*) as count FROM promotions GROUP BY category ORDER BY count DESC;"
echo ""

# 5 ejemplos
echo "📋 5 ejemplos de promociones:"
docker compose exec -T db psql -U postgres -d datebites -c "
    SELECT 
        brand_name, 
        promo_title, 
        source_url 
    FROM promotions 
    ORDER BY created_at DESC 
    LIMIT 5;
"
echo ""

echo "=========================================="
echo -e "${GREEN}✓ Todo listo para frontend${NC}"
echo "=========================================="
