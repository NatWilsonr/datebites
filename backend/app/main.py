from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
from datetime import date, datetime
import os
import logging
import psycopg
from psycopg.rows import dict_row

# Configurar logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="DateBites API", version="1.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://frontend:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@db:5432/datebites")


def get_db_connection():
    """Crea conexión a la base de datos."""
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


@app.get("/health")
def health():
    """Health check con estadísticas básicas."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) as count FROM promotions")
                result = cur.fetchone()
                count = result["count"] if result else 0
                
                last_seed = None
                if count > 0:
                    cur.execute("SELECT MAX(last_verified_date) as last_seed FROM promotions")
                    result = cur.fetchone()
                    last_seed = result["last_seed"] if result and result["last_seed"] else None
                
                return {
                    "status": "ok",
                    "counts": {
                        "promotions": count
                    },
                    "last_seed": str(last_seed) if last_seed else None
                }
    except Exception as e:
        logger.error(f"Health check error: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


@app.get("/promotions/filters")
def get_filters():
    """Retorna opciones DISTINCT para filtros: categories, channels, brands, promo_types, days."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Categorías
                cur.execute("SELECT DISTINCT category FROM promotions WHERE category IS NOT NULL AND category != '' ORDER BY category")
                categories = [row["category"] for row in cur.fetchall()]
                
                # Canales
                cur.execute("SELECT DISTINCT channel FROM promotions WHERE channel IS NOT NULL AND channel != '' ORDER BY channel")
                channels = [row["channel"] for row in cur.fetchall()]
                
                # Marcas
                cur.execute("SELECT DISTINCT brand_name FROM promotions WHERE brand_name IS NOT NULL AND brand_name != '' ORDER BY brand_name")
                brands = [row["brand_name"] for row in cur.fetchall()]
                
                # Tipos de promo
                cur.execute("SELECT DISTINCT promo_type FROM promotions WHERE promo_type IS NOT NULL AND promo_type != '' ORDER BY promo_type")
                promo_types = [row["promo_type"] for row in cur.fetchall()]
                
                # Días únicos (extraer de days_applicable)
                cur.execute("SELECT DISTINCT days_applicable FROM promotions WHERE days_applicable IS NOT NULL AND days_applicable != ''")
                days_set = set()
                for row in cur.fetchall():
                    days_str = row["days_applicable"]
                    if days_str:
                        # Separar por | y agregar cada día
                        for day in days_str.split("|"):
                            day_clean = day.strip()
                            if day_clean:
                                days_set.add(day_clean)
                days = sorted(list(days_set))
                
                return {
                    "categories": categories,
                    "channels": channels,
                    "brands": brands,
                    "promo_types": promo_types,
                    "days": days
                }
    except Exception as e:
        logger.error(f"Error getting filters: {e}")
        raise HTTPException(status_code=500, detail=f"Error obteniendo filtros: {str(e)}")


@app.get("/promotions/meta")
def get_meta():
    """Alias para /promotions/filters para compatibilidad."""
    return get_filters()


@app.get("/promotions")
def get_promotions(
    category: Optional[str] = Query(None, description="Filtrar por categoría"),
    channel: Optional[str] = Query(None, description="Filtrar por canal"),
    brand_name: Optional[str] = Query(None, description="Filtrar por marca"),
    promo_type: Optional[str] = Query(None, description="Filtrar por tipo (múltiple separado por |)"),
    day: Optional[str] = Query(None, description="Filtrar por día (debe estar en days_applicable)"),
    time_from: Optional[str] = Query(None, description="Hora desde (HH:MM)"),
    time_to: Optional[str] = Query(None, description="Hora hasta (HH:MM)"),
    q: Optional[str] = Query(None, description="Búsqueda por texto"),
    active_only: bool = Query(False, description="Solo promociones activas (hoy entre start_date y end_date)"),
    sort: str = Query("recent", description="Orden: recent o brand"),
    order: str = Query("desc", description="Orden: asc o desc"),
    limit: int = Query(50, ge=1, le=200, description="Límite de resultados"),
    offset: int = Query(0, ge=0, description="Offset para paginación")
):
    """
    Obtiene promociones con filtros opcionales.
    Respuesta: { items: [...], total: N }
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Construir query base
                conditions = []
                params = []
                
                # Filtro por categoría
                if category:
                    conditions.append("category = %s")
                    params.append(category)
                
                # Filtro por canal
                if channel:
                    conditions.append("channel = %s")
                    params.append(channel)
                
                # Filtro por marca
                if brand_name:
                    conditions.append("brand_name = %s")
                    params.append(brand_name)
                
                # Filtro por tipo de promo (múltiple separado por |)
                if promo_type:
                    types_list = [t.strip() for t in promo_type.split("|") if t.strip()]
                    if types_list:
                        placeholders = ",".join(["%s"] * len(types_list))
                        conditions.append(f"promo_type = ANY(ARRAY[{placeholders}])")
                        params.extend(types_list)
                
                # Filtro por día (buscar en days_applicable)
                if day:
                    conditions.append("days_applicable LIKE %s")
                    params.append(f"%{day}%")
                
                # Filtro por rango de horas
                if time_from or time_to:
                    conditions.append("time_window IS NOT NULL AND time_window != ''")
                    if time_from:
                        conditions.append("(time_window LIKE %s OR time_window ~ %s)")
                        params.append(f"%{time_from}%")
                        params.append(rf"^{time_from}|.*-{time_from}")
                    if time_to:
                        conditions.append("(time_window LIKE %s OR time_window ~ %s)")
                        params.append(f"%{time_to}%")
                        params.append(rf"^{time_to}|.*-{time_to}")
                
                # Búsqueda por texto
                if q:
                    search_term = f"%{q}%"
                    conditions.append("""(
                        brand_name ILIKE %s OR
                        promo_title ILIKE %s OR
                        promo_description ILIKE %s OR
                        conditions ILIKE %s
                    )""")
                    params.extend([search_term] * 4)
                
                # Filtro active_only (hoy entre start_date y end_date, tolera NULLs)
                if active_only:
                    today = date.today()
                    conditions.append("""(
                        (start_date IS NULL OR start_date <= %s) AND
                        (end_date IS NULL OR end_date >= %s)
                    )""")
                    params.extend([today, today])
                
                # Construir WHERE clause
                where_clause = " AND ".join(conditions) if conditions else "1=1"
                
                # Ordenamiento
                if sort == "brand":
                    order_by = f"brand_name {order.upper()}, promo_title {order.upper()}"
                else:  # recent (default)
                    order_by = f"last_verified_date {order.upper()}, created_at {order.upper()}, brand_name, promo_title"
                
                # Query principal
                query = f"""
                    SELECT * FROM promotions 
                    WHERE {where_clause} 
                    ORDER BY {order_by} 
                    LIMIT %s OFFSET %s
                """
                params.extend([limit, offset])
                
                # Ejecutar query
                cur.execute(query, params)
                results = cur.fetchall()
                
                # Convertir resultados y formatear fechas
                items = []
                for row in results:
                    promo = dict(row)
                    # Convertir fechas a string
                    if promo.get("start_date"):
                        promo["start_date"] = str(promo["start_date"])
                    if promo.get("end_date"):
                        promo["end_date"] = str(promo["end_date"])
                    if promo.get("last_verified_date"):
                        promo["last_verified_date"] = str(promo["last_verified_date"])
                    if promo.get("created_at"):
                        promo["created_at"] = promo["created_at"].isoformat()
                    if promo.get("updated_at"):
                        promo["updated_at"] = promo["updated_at"].isoformat()
                    items.append(promo)
                
                # Contar total (sin paginación)
                count_query = f"SELECT COUNT(*) as total FROM promotions WHERE {where_clause}"
                cur.execute(count_query, params[:-2])  # Remover limit y offset
                total = cur.fetchone()["total"]
                
                logger.info(f"Query executed: {len(items)} items, total: {total}")
                
                return {
                    "items": items,
                    "total": total
                }
                
    except Exception as e:
        logger.error(f"Error in get_promotions: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error obteniendo promociones: {str(e)}")
