# DateBites - Promos & Dates

Sistema de recolección y gestión de promociones para CDMX con interfaz web para explorar y filtrar promociones.

## Arquitectura

- **Backend**: FastAPI (Python)
- **Frontend**: Vite + React
- **Base de datos**: PostgreSQL 16
- **Admin**: Adminer

## Servicios Docker

- `db`: PostgreSQL 16 con healthcheck
- `adminer`: Interfaz web para administrar la base de datos (puerto 8080)
- `api`: Backend FastAPI (puerto 8001)
- `frontend`: Frontend React (puerto 5173)
- `init_promos`: Servicio one-shot que ejecuta collector + seeder al iniciar
- `collect_promos`: Collector de promociones (servicio con profile "jobs")
- `seed_promos`: Carga de promociones desde CSV (servicio con profile "jobs")

## Pipeline de Datos

El sistema tiene un pipeline automatizado que se ejecuta al levantar los servicios:

1. **init_promos**: Se ejecuta automáticamente al hacer `docker compose up -d`
   - Espera a que PostgreSQL esté listo (healthcheck)
   - Ejecuta `collect_promos` para actualizar `seed/promos_cdmx.csv`
   - Ejecuta `seed_promos` para cargar promociones a PostgreSQL
   - El servicio `api` espera a que `init_promos` complete exitosamente

2. **collect_promos**: Scrapea fuentes oficiales, descubre links y actualiza el CSV maestro
3. **seed_promos**: Lee `seed/promos_cdmx.csv` y hace UPSERT a PostgreSQL

### Actualizar Datos

Para refrescar los datos del sistema manualmente:

```bash
bash scripts/refresh_data.sh
```

Este script:
- Levanta los servicios base (db, api, adminer)
- Ejecuta el collector de promociones
- Carga las promociones desde el CSV maestro a la base de datos
- Muestra un resumen de resultados

### Smoke Test

Para validar que todo el pipeline funciona correctamente:

```bash
bash scripts/smoke_test.sh
```

O usar el smoke test rápido:

```bash
bash scripts/smoke.sh
```

Este script verifica:
- `/health` responde OK
- `/promotions` retorna datos
- DB tiene >= 300 promociones

## Inicio Rápido

1. **Levantar todos los servicios** (incluye init_promos automático):
   ```bash
   docker compose up -d --build
   ```

2. **Ver logs del init_promos** (para verificar que se ejecutó correctamente):
   ```bash
   docker compose logs init_promos
   ```

3. **Acceder a servicios**:
   - Frontend: http://localhost:5173
   - API: http://localhost:8001
   - Adminer: http://localhost:8080
   - API Docs: http://localhost:8001/docs

## Verificación Rápida

Para verificar que todo funciona correctamente:

```bash
# Smoke test completo
bash scripts/smoke.sh
```

Este script verifica:
- `/health` responde OK
- `/promotions` retorna datos
- DB tiene >= 300 promociones

## Cómo Probar que Funciona

### 1. Verificar que la base de datos se pobló

```bash
# Ver conteo total
docker compose exec db psql -U postgres -d datebites -c "SELECT COUNT(*) FROM promotions;"

# Ver por categoría
docker compose exec db psql -U postgres -d datebites -c "SELECT category, COUNT(*) FROM promotions GROUP BY category ORDER BY COUNT(*) DESC;"

# Verificar que no hay source_url vacío
docker compose exec db psql -U postgres -d datebites -c "SELECT COUNT(*) FROM promotions WHERE source_url IS NULL OR source_url = '';"
```

### 2. Probar API

```bash
# Health check
curl http://localhost:8001/health

# Obtener metadatos
curl http://localhost:8001/promotions/meta

# Obtener promociones (sin filtros)
curl "http://localhost:8001/promotions?limit=5"

# Filtrar por categoría
curl "http://localhost:8001/promotions?category=restaurantes&limit=5"

# Filtrar por canal
curl "http://localhost:8001/promotions?channel=website&limit=5"

# Filtrar por tipo
curl "http://localhost:8001/promotions?promo_type=2x1&limit=5"

# Búsqueda por texto
curl "http://localhost:8001/promotions?q=Tim%20Hortons&limit=5"

# Filtrar por día
curl "http://localhost:8001/promotions?day=Lunes&limit=5"

# Filtrar por horario
curl "http://localhost:8001/promotions?time_from=18:00&time_to=21:00&limit=5"

# Combinar filtros
curl "http://localhost:8001/promotions?category=restaurantes&channel=website&promo_type=2x1&limit=10"
```

### 3. Probar Frontend

1. Abrir http://localhost:5173 en el navegador
2. Verificar que se carga la página "Promos & Dates"
3. Aplicar filtros:
   - Seleccionar categoría (ej: restaurantes)
   - Seleccionar canal (ej: website)
   - Seleccionar tipo de promo (chips: 2x1, combo, etc.)
   - Seleccionar día
   - Configurar horario (desde/hasta)
   - Buscar por texto
4. Hacer clic en "Aplicar" y verificar que se muestran resultados
5. Verificar responsive:
   - Abrir en móvil (o reducir ventana)
   - Verificar que los filtros están arriba y resultados abajo
   - Verificar que hay botón "Aplicar filtros" en mobile

### 4. Verificar logs

```bash
# Ver logs de init_promos
docker compose logs init_promos

# Ver logs de API
docker compose logs api

# Ver logs de frontend
docker compose logs frontend
```

## API Endpoints

### GET /health
Retorna estado de la API y estadísticas básicas.

**Ejemplo:**
```bash
curl http://localhost:8001/health
```

**Respuesta:**
```json
{
  "status": "ok",
  "counts": {
    "promotions": 62
  },
  "last_seed": "2025-12-16"
}
```

### GET /promotions/meta
Retorna metadatos: categorías, canales y tipos de promo únicos.

**Ejemplo:**
```bash
curl http://localhost:8001/promotions/meta
```

**Respuesta:**
```json
{
  "categories": ["cafeterías", "cine", "helados", "restaurantes"],
  "channels": ["app", "in_store", "loyalty", "partner", "website"],
  "promo_types": ["2x1", "app-only", "bundle", "combo", "cupón", "descuento", "loyalty", "membresía", "precio especial"]
}
```

### GET /promotions
Obtiene promociones con filtros opcionales.

**Query Parameters:**
- `category` (string): Filtrar por categoría
- `channel` (string): Filtrar por canal
- `promo_type` (string): Filtrar por tipo (puede ser múltiple separado por `|`, ej: `2x1|combo`)
- `day` (string): Filtrar por día (debe estar en `days_applicable`)
- `time_from` (string): Hora desde (formato `HH:MM`)
- `time_to` (string): Hora hasta (formato `HH:MM`)
- `q` (string): Búsqueda por texto (busca en brand_name, promo_title, promo_description, conditions)
- `limit` (int): Límite de resultados (default: 50, max: 200)
- `offset` (int): Offset para paginación (default: 0)

**Ejemplos:**
```bash
# Sin filtros
curl "http://localhost:8001/promotions?limit=10"

# Filtrar por categoría y tipo
curl "http://localhost:8001/promotions?category=restaurantes&promo_type=2x1|combo&limit=10"

# Búsqueda por texto
curl "http://localhost:8001/promotions?q=Tim%20Hortons&limit=10"

# Filtrar por horario
curl "http://localhost:8001/promotions?time_from=18:00&time_to=21:00&limit=10"
```

**Respuesta:**
```json
{
  "total": 25,
  "limit": 10,
  "offset": 0,
  "promotions": [
    {
      "id": 1,
      "brand_name": "Tim Hortons",
      "category": "restaurantes",
      "promo_title": "2x1 en bebida participante",
      "promo_description": "...",
      "promo_type": "2x1",
      "days_applicable": "Lunes|Martes",
      "time_window": "18:00-21:00",
      "locations": "CDMX",
      "channel": "in_store",
      "conditions": "...",
      "start_date": "2025-09-24",
      "end_date": "2025-12-31",
      "price_or_discount": "2x1",
      "source_name": "Tim Hortons México",
      "source_url": "https://...",
      "last_verified_date": "2025-12-16"
    }
  ]
}
```

## Estructura del Proyecto

```
datebites/
├── backend/          # Backend FastAPI
│   ├── app/
│   │   └── main.py  # API endpoints
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/         # Frontend React
│   ├── src/
│   │   ├── App.jsx  # Componente principal Explore
│   │   └── App.css  # Estilos responsive
│   ├── Dockerfile
│   ├── package.json
│   └── vite.config.js
├── ingestor/         # Scripts de ingesta de datos
│   ├── collect_from_web.py    # Collector de promociones
│   ├── seed_from_csv.py       # Carga desde CSV a DB
│   ├── allowed_domains.yml    # Dominios permitidos
│   └── source_registry.yml    # Registro de fuentes
├── seed/             # Datos semilla
│   └── promos_cdmx.csv        # CSV maestro de promociones
├── scripts/          # Scripts de automatización
│   ├── init_promos.sh         # Pipeline completo (collector + seeder)
│   ├── refresh_data.sh        # Refrescar datos manualmente
│   └── smoke_test.sh          # Smoke test
└── db_promos/        # Scripts de inicialización de DB
    └── init/
        └── 001_promotions.sql
```

## Variables de Entorno

### Backend (api)
- `DATABASE_URL`: URL de conexión a PostgreSQL (default: `postgresql://postgres:postgres@db:5432/datebites`)

### Frontend
- `VITE_API_URL`: URL de la API (default: `/api` para usar proxy)

### Collector (collect_promos / init_promos)
- `MASTER_CSV`: Ruta al CSV maestro (default: `seed/promos_cdmx.csv`)
- `DISCOVERED_LINKS_CSV`: Ruta al CSV de links descubiertos (default: `seed/discovered_links.csv`)
- `MAX_PAGES_PER_DOMAIN`: Máximo de páginas por dominio (default: 20)
- `KEYWORDS`: Keywords para buscar promociones (default: `promo,promoción,oferta,2x1,descuento,combo,cupón,términos,tyc`)

### Seed (seed_promos / init_promos)
- `CSV_PATH`: Ruta al CSV a cargar (default: `seed/promos_cdmx.csv`)
- `DATABASE_URL`: URL de conexión a PostgreSQL

## Notas

- El servicio `init_promos` se ejecuta automáticamente al hacer `docker compose up -d` y completa antes de que `api` inicie
- Los servicios `collect_promos` y `seed_promos` están en el profile "jobs" y no se levantan con `docker compose up -d` por defecto
- El CSV maestro se actualiza de forma atómica (temp file + rename) y se crea un backup automático
- Los links descubiertos se guardan en `seed/discovered_links.csv` (ignorado en git)
- El frontend usa proxy en desarrollo para evitar problemas de CORS

## Troubleshooting

### La base de datos no tiene promociones

1. Verificar logs de `init_promos`:
   ```bash
   docker compose logs init_promos
   ```

2. Verificar que existe el CSV:
   ```bash
   ls -lh seed/promos_cdmx.csv
   ```

3. Ejecutar manualmente el seeder:
   ```bash
   CSV_PATH=seed/promos_cdmx.csv docker compose run --rm seed_promos
   ```

### El frontend no carga datos

1. Verificar que la API está funcionando:
   ```bash
   curl http://localhost:8001/health
   ```

2. Verificar logs de la API:
   ```bash
   docker compose logs api
   ```

3. Verificar CORS en el navegador (consola del desarrollador)

### Error de conexión a la base de datos

1. Verificar que PostgreSQL está corriendo:
   ```bash
   docker compose ps db
   ```

2. Verificar healthcheck:
   ```bash
   docker compose exec db pg_isready -U postgres -d datebites
   ```
