#!/bin/bash
set -e

echo "=========================================="
echo "Smoke Test - DateBites"
echo "=========================================="
echo ""

# Colores
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

print_step() {
    echo -e "${YELLOW}[STEP]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 1. Verificar /health
print_step "1. Verificando /health..."
HEALTH_RESPONSE=$(curl -s http://localhost:8001/health)
if echo "$HEALTH_RESPONSE" | grep -q '"status":"ok"'; then
    COUNT=$(echo "$HEALTH_RESPONSE" | grep -o '"promotions":[0-9]*' | grep -o '[0-9]*')
    print_success "/health OK - Promociones: $COUNT"
else
    print_error "/health falló"
    echo "$HEALTH_RESPONSE"
    exit 1
fi

# 2. Verificar /promotions
print_step "2. Verificando /promotions..."
PROMO_RESPONSE=$(curl -s "http://localhost:8001/promotions?limit=5")
if echo "$PROMO_RESPONSE" | grep -q '"items"'; then
    TOTAL=$(echo "$PROMO_RESPONSE" | grep -o '"total":[0-9]*' | grep -o '[0-9]*')
    print_success "/promotions OK - Total: $TOTAL"
else
    print_error "/promotions falló"
    echo "$PROMO_RESPONSE"
    exit 1
fi

# 3. Verificar DB COUNT(*) >= 300
print_step "3. Verificando DB COUNT(*) >= 300..."
DB_COUNT=$(docker compose exec -T db psql -U postgres -d datebites -t -c "SELECT COUNT(*) FROM promotions;" | tr -d ' ')
if [ -z "$DB_COUNT" ] || [ "$DB_COUNT" = "0" ]; then
    print_error "No se encontraron promociones en la base de datos"
    exit 1
fi
if [ "$DB_COUNT" -ge 300 ]; then
    print_success "DB tiene $DB_COUNT promociones (>= 300)"
else
    print_error "DB tiene solo $DB_COUNT promociones (necesita >= 300)"
    print_step "Ejecuta: docker compose run --rm collect_promos && CSV_PATH=seed/promos_cdmx.csv docker compose run --rm seed_promos"
    exit 1
fi

# 4. Verificar que /promotions retorna datos
print_step "4. Verificando que /promotions retorna datos..."
ITEMS_COUNT=$(echo "$PROMO_RESPONSE" | grep -o '"items":\[' | wc -l || echo "0")
if [ "$TOTAL" -gt 0 ]; then
    print_success "/promotions retorna datos (total: $TOTAL)"
else
    print_error "/promotions no retorna datos"
    exit 1
fi

echo ""
echo "=========================================="
echo -e "${GREEN}✓ SMOKE TEST PASÓ${NC}"
echo "=========================================="
echo "Health: OK"
echo "Promotions endpoint: OK"
echo "DB count: $DB_COUNT (>= 300)"
echo "=========================================="

