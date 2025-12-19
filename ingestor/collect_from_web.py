#!/usr/bin/env python3
"""
Collector de promociones desde fuentes web oficiales.

Lee el CSV maestro, descarga promos desde internet, actualiza el CSV maestro
y descubre nuevos links para scraping futuro.
"""

import os
import csv
import re
import hashlib
import tempfile
import shutil
from datetime import date, datetime
from urllib.parse import urlparse, urljoin, urlunparse
from typing import Dict, List, Optional, Set, Tuple
import yaml
import requests
from bs4 import BeautifulSoup

# Configuración por defecto
DEFAULT_MASTER_CSV = "seed/promos_cdmx.csv"
DEFAULT_DISCOVERED_LINKS_CSV = "seed/discovered_links.csv"
DEFAULT_KEYWORDS = "promo,promoción,oferta,2x1,descuento,combo,cupón,términos,tyc"
DEFAULT_MAX_PAGES_PER_DOMAIN = 20

# Columnas del CSV maestro (16 columnas exactas)
CSV_COLUMNS = [
    "brand_name", "category", "promo_title", "promo_description", "promo_type",
    "days_applicable", "time_window", "locations", "channel", "conditions",
    "start_date", "end_date", "price_or_discount", "source_name", "source_url",
    "last_verified_date"
]

# Regex para validar fechas YYYY-MM-DD
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# User agent para requests
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def parse_date(v: str) -> Optional[str]:
    """Valida y retorna fecha en formato YYYY-MM-DD, o None si no es válida."""
    v = (v or "").strip()
    return v if DATE_RE.match(v) else None


def norm_text(s: str) -> str:
    """Normaliza texto: lower + trim + colapsar espacios."""
    s = (s or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def get_domain(url: str) -> str:
    """Extrae el dominio de una URL, removiendo www."""
    try:
        host = urlparse(url).netloc.lower().strip()
        return host[4:] if host.startswith("www.") else host
    except:
        return ""


def make_dedupe_key(domain: str, source_url: str, title_norm: str, start: str, end: str, channel: str) -> str:
    """
    Genera la llave de deduplicación usando SHA256.
    Incluye: source_domain + source_url + promo_title_norm + start_date + end_date + channel
    """
    base = f"{domain}|{source_url.strip()}|{title_norm}|{start or ''}|{end or ''}|{channel or ''}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def load_allowed_domains(config_path: str = "ingestor/allowed_domains.yml") -> Set[str]:
    """Carga la lista de dominios permitidos."""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            return set(data.get("domains", []))
    except Exception as e:
        print(f"Error cargando allowed_domains.yml: {e}")
        return set()


def load_source_registry(config_path: str = "ingestor/source_registry.yml") -> Dict[str, Dict]:
    """Carga el registro de fuentes por dominio."""
    registry = {}
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            for source in data.get("sources", []):
                domain = source.get("domain", "").lower()
                if domain:
                    registry[domain] = {
                        "brand_name": source.get("brand_name", ""),
                        "category": source.get("category", ""),
                        "channel": source.get("channel", ""),
                        "source_name": source.get("source_name", ""),
                    }
    except Exception as e:
        print(f"Error cargando source_registry.yml: {e}")
    return registry


def load_master_csv(csv_path: str) -> Tuple[Dict[str, Dict], List[str]]:
    """
    Carga el CSV maestro en memoria como dict por dedupe_key.
    Retorna (dict_por_dedupe_key, lista_de_columnas).
    """
    master = {}
    if not os.path.exists(csv_path):
        print(f"CSV maestro no existe, se creará: {csv_path}")
        return master, CSV_COLUMNS

    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        columns = list(reader.fieldnames or CSV_COLUMNS)
        
        # Validar que sean exactamente 16 columnas
        if len(columns) != 16:
            raise ValueError(f"CSV debe tener exactamente 16 columnas, pero tiene {len(columns)}: {columns}")
        
        # Verificar que las columnas coincidan con CSV_COLUMNS
        missing = set(CSV_COLUMNS) - set(columns)
        if missing:
            raise ValueError(f"CSV falta columnas requeridas: {missing}")
        
        for row in reader:
            source_url = (row.get("source_url") or "").strip()
            if not source_url:
                continue

            domain = get_domain(source_url)
            title = (row.get("promo_title") or "").strip()
            title_norm = norm_text(title)
            start = parse_date(row.get("start_date", ""))
            end = parse_date(row.get("end_date", ""))
            channel = (row.get("channel") or "").strip()

            dedupe_key = make_dedupe_key(domain, source_url, title_norm, start or "", end or "", channel)
            
            # Guardar fila completa
            master[dedupe_key] = {col: (row.get(col) or "").strip() for col in columns}

    print(f"✓ Cargadas {len(master)} promos desde CSV maestro ({len(columns)} columnas)")
    return master, CSV_COLUMNS  # Siempre retornar CSV_COLUMNS para mantener orden consistente


def load_discovered_links(csv_path: str) -> Set[str]:
    """Carga links ya descubiertos para evitar duplicados."""
    discovered = set()
    if not os.path.exists(csv_path):
        return discovered

    try:
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                url = (row.get("source_url") or "").strip()
                if url:
                    discovered.add(url)
    except Exception as e:
        print(f"Error cargando discovered_links.csv: {e}")

    return discovered


def save_discovered_link(csv_path: str, url: str, discovered_from: str, domain: str):
    """Guarda un nuevo link descubierto."""
    file_exists = os.path.exists(csv_path)
    
    with open(csv_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["source_url", "discovered_from", "source_domain", "last_seen_date"])
        if not file_exists:
            writer.writeheader()
        
        writer.writerow({
            "source_url": url,
            "discovered_from": discovered_from,
            "source_domain": domain,
            "last_seen_date": str(date.today())
        })


def fetch_page(url: str, timeout: int = 10) -> Optional[Tuple[str, int, str]]:
    """
    Descarga una página y retorna (content, status_code, content_type) o None.
    Para PDFs y otros binarios, retorna None ya que no podemos parsear HTML.
    """
    try:
        headers = {"User-Agent": USER_AGENT}
        response = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        response.raise_for_status()
        
        content_type = response.headers.get("Content-Type", "").lower()
        
        # Si es PDF u otro binario, no podemos procesarlo como HTML
        if "application/pdf" in content_type or url.lower().endswith(".pdf"):
            print(f"  Saltando PDF: {url}")
            return None
        
        # Solo procesar HTML/texto
        if "text/html" not in content_type and "text/plain" not in content_type:
            # Intentar parsear como HTML de todas formas si la URL parece HTML
            if not url.lower().endswith((".pdf", ".jpg", ".png", ".gif", ".zip", ".exe")):
                pass  # Continuar
            else:
                return None
        
        return (response.text, response.status_code, content_type)
    except Exception as e:
        print(f"  Error fetching {url}: {e}")
        return None


def extract_promo_candidates(html: str, keywords: List[str]) -> List[Dict]:
    """
    Extrae múltiples candidatos de promos desde HTML.
    Busca en estructuras comunes: cards, listas, artículos, etc.
    """
    candidates = []
    seen_titles = set()  # Evitar duplicados
    
    try:
        soup = BeautifulSoup(html, "html.parser")
        text_content = soup.get_text(separator=" ", strip=True)
        
        # Estrategia 1: Buscar elementos estructurados (cards, items, etc.)
        # Buscar divs/articles/sections que contengan keywords y tengan estructura de promo
        promo_containers = soup.find_all(["div", "article", "section", "li"], 
                                         class_=lambda x: x and any(
                                             kw in x.lower() for kw in ["promo", "offer", "coupon", "deal", "card", "item"]
                                         ))
        
        for container in promo_containers:
            container_text = container.get_text(separator=" ", strip=True).lower()
            if any(kw.lower() in container_text for kw in keywords):
                # Buscar título dentro del contenedor
                title_elem = container.find(["h1", "h2", "h3", "h4", "h5", "h6", "strong", "b"])
                title = title_elem.get_text(strip=True) if title_elem else ""
                
                if not title:
                    # Intentar extraer del primer párrafo o texto destacado
                    first_p = container.find("p")
                    if first_p:
                        title = first_p.get_text(strip=True)[:200]
                
                if not title:
                    # Usar texto completo truncado
                    title = container_text[:200]
                
                title_clean = title.strip()[:200]
                if title_clean and title_clean not in seen_titles:
                    seen_titles.add(title_clean)
                    snippet = container.get_text(separator=" ", strip=True)[:500]
                    candidates.append({
                        "title": title_clean,
                        "snippet": snippet,
                        "keyword": "extracted"
                    })
        
        # Estrategia 2: Buscar todos los headings que contengan keywords
        if len(candidates) < 5:  # Si no encontramos suficientes, buscar más
            for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
                heading_text = heading.get_text(strip=True)
                heading_lower = heading_text.lower()
                
                if any(kw.lower() in heading_lower for kw in keywords):
                    if heading_text not in seen_titles:
                        seen_titles.add(heading_text)
                        # Buscar contexto alrededor del heading
                        parent = heading.find_parent(["div", "article", "section", "li"])
                        snippet = parent.get_text(separator=" ", strip=True)[:500] if parent else heading_text
                        
                        candidates.append({
                            "title": heading_text[:200],
                            "snippet": snippet,
                            "keyword": "heading"
                        })
        
        # Estrategia 3: Buscar listas (ul/ol) con items que contengan keywords
        if len(candidates) < 10:
            for list_elem in soup.find_all(["ul", "ol"]):
                items = list_elem.find_all("li")
                for item in items:
                    item_text = item.get_text(strip=True)
                    item_lower = item_text.lower()
                    
                    if any(kw.lower() in item_lower for kw in keywords):
                        # Extraer título (primer línea o texto destacado)
                        title_elem = item.find(["strong", "b", "span"])
                        title = title_elem.get_text(strip=True) if title_elem else item_text.split("\n")[0][:200]
                        
                        if title not in seen_titles:
                            seen_titles.add(title)
                            candidates.append({
                                "title": title[:200],
                                "snippet": item_text[:500],
                                "keyword": "list_item"
                            })
        
        # Estrategia 4: Fallback - buscar en títulos y meta si no encontramos nada
        if not candidates:
            title_tag = soup.find("title")
            if title_tag:
                title_text = title_tag.get_text(strip=True)
                for keyword in keywords:
                    if keyword.lower() in title_text.lower():
                        meta_desc = soup.find("meta", attrs={"name": "description"})
                        snippet = meta_desc.get("content", "") if meta_desc else ""
                        candidates.append({
                            "title": title_text,
                            "snippet": snippet,
                            "keyword": keyword
                        })
                        break
        
        print(f"  Extraídas {len(candidates)} promociones candidatas")

    except Exception as e:
        print(f"  Error extrayendo promos: {e}")

    return candidates


# Denylist de patrones de URL que no debemos seguir
DENYLIST_PATTERNS = [
    "facturar", "historia", "franquicias", "contacto", "cart", "tiendas",
    "login", "register", "signup", "signin", "account", "perfil",
    "politica", "privacidad", "terminos", "legal", "aviso",
    "nosotros", "about", "equipo", "carreras", "empleo",
    "blog", "noticias", "prensa", "media",
    "facebook", "twitter", "instagram", "youtube", "social",
    ".pdf", ".jpg", ".png", ".gif", ".zip", ".exe",
    "mailto:", "tel:", "javascript:", "#"
]

# Keywords que deben estar en URLs para seguir links
LINK_KEYWORDS = [
    "promo", "promociones", "oferta", "ofertas", "cupon", "cupones",
    "descuento", "descuentos", "rewards", "beneficios", "beneficio",
    "terms", "tyc", "terminos", "condiciones"
]


def normalize_url(url: str) -> str:
    """Normaliza URL para evitar loops (ej. /es/es/es)."""
    parsed = urlparse(url)
    path = parsed.path
    
    # Remover segmentos duplicados consecutivos
    parts = path.split("/")
    normalized_parts = []
    prev_part = None
    for part in parts:
        if part and part != prev_part:
            normalized_parts.append(part)
            prev_part = part
    
    normalized_path = "/" + "/".join(normalized_parts)
    return urlunparse((parsed.scheme, parsed.netloc, normalized_path, parsed.params, "", ""))


def should_follow_link(url: str) -> bool:
    """Determina si debemos seguir un link basado en denylist y keywords."""
    url_lower = url.lower()
    
    # Verificar denylist
    for pattern in DENYLIST_PATTERNS:
        if pattern in url_lower:
            return False
    
    # Verificar que tenga al menos una keyword
    has_keyword = any(kw in url_lower for kw in LINK_KEYWORDS)
    
    return has_keyword


def extract_links(html: str, current_url: str, allowed_domains: Set[str]) -> List[str]:
    """
    Extrae links <a href> que pertenezcan a dominios permitidos.
    Aplica normalización y filtrado con denylist/keywords.
    """
    links = []
    seen_urls = set()
    
    try:
        soup = BeautifulSoup(html, "html.parser")
        current_domain = get_domain(current_url)
        
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"]
            if not href:
                continue
            
            # Resolver URL relativa
            absolute_url = urljoin(current_url, href)
            parsed = urlparse(absolute_url)
            
            # Solo HTTP/HTTPS
            if parsed.scheme not in ["http", "https"]:
                continue
            
            # Normalizar URL
            normalized_url = normalize_url(absolute_url)
            
            # Remover fragmentos y queries para normalizar más
            clean_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))
            domain = get_domain(clean_url)
            
            # Verificar si el dominio está permitido
            if domain not in allowed_domains:
                continue
            
            # Verificar si debemos seguir este link
            if not should_follow_link(clean_url):
                continue
            
            # Evitar duplicados
            if clean_url not in seen_urls:
                seen_urls.add(clean_url)
                links.append(clean_url)

    except Exception as e:
        print(f"  Error extrayendo links: {e}")

    return links


def infer_promo_fields(candidate: Dict, registry: Dict[str, Dict], domain: str, source_url: str) -> Optional[Dict]:
    """
    Infiere campos de promo desde un candidato usando el registry.
    Si no se puede inferir marca/categoría, retorna None.
    """
    domain_lower = domain.lower()
    source_info = registry.get(domain_lower)
    
    if not source_info:
        return None  # No crear promo sin información del dominio
    
    title = candidate.get("title", "").strip()
    if not title:
        return None
    
    # Construir fila con las 16 columnas exactas
    promo = {
        "brand_name": source_info["brand_name"],
        "category": source_info["category"],
        "promo_title": title[:500],  # Limitar longitud
        "promo_description": candidate.get("snippet", "")[:1000].strip(),  # Limitar longitud
        "promo_type": "",  # Se puede inferir después desde keywords
        "days_applicable": "",
        "time_window": "",
        "locations": "CDMX",  # Default siempre
        "channel": source_info["channel"],
        "conditions": "",
        "start_date": "",  # Vacío por defecto, se puede inferir después
        "end_date": "",  # Vacío por defecto
        "price_or_discount": "",
        "source_name": source_info["source_name"],
        "source_url": source_url,
        "last_verified_date": str(date.today())
    }
    
    # Intentar inferir tipo desde keywords en título/descripción
    title_lower = title.lower()
    desc_lower = promo["promo_description"].lower()
    
    if "2x1" in title_lower or "2x1" in desc_lower:
        promo["promo_type"] = "2x1"
    elif "combo" in title_lower or "combo" in desc_lower:
        promo["promo_type"] = "combo"
    elif "descuento" in title_lower or "%" in title_lower:
        promo["promo_type"] = "descuento"
    elif "cupón" in title_lower or "cupon" in title_lower:
        promo["promo_type"] = "cupón"
    
    return promo


def scrape_url(url: str, keywords: List[str], allowed_domains: Set[str], 
                registry: Dict[str, Dict], discovered_links: Set[str],
                discovered_links_csv: str) -> Tuple[List[Dict], List[str]]:
    """
    Scrapea una URL y retorna (lista_de_promos, lista_de_nuevos_links).
    """
    promos = []
    new_links = []
    
    print(f"Scrapeando: {url}")
    result = fetch_page(url)
    if not result:
        return promos, new_links
    
    html, status_code, content_type = result
    print(f"  Status: {status_code}, Content-Type: {content_type}")
    
    # Extraer candidatos de promos
    candidates = extract_promo_candidates(html, keywords)
    domain = get_domain(url)
    
    for candidate in candidates:
        promo = infer_promo_fields(candidate, registry, domain, url)
        if promo:
            promos.append(promo)
    
    # Extraer links
    links = extract_links(html, url, allowed_domains)
    for link in links:
        if link not in discovered_links:
            new_links.append(link)
            discovered_links.add(link)
            save_discovered_link(discovered_links_csv, link, url, get_domain(link))
    
    return promos, new_links


def merge_promo_into_master(master: Dict[str, Dict], promo: Dict, columns: List[str]) -> Tuple[bool, bool]:
    """
    Merge una promo en el dict maestro.
    Retorna (es_nueva, fue_actualizada).
    """
    source_url = promo.get("source_url", "").strip()
    if not source_url:
        return False, False
    
    domain = get_domain(source_url)
    title = promo.get("promo_title", "").strip()
    title_norm = norm_text(title)
    start = parse_date(promo.get("start_date", ""))
    end = parse_date(promo.get("end_date", ""))
    channel = promo.get("channel", "").strip()
    
    dedupe_key = make_dedupe_key(domain, source_url, title_norm, start or "", end or "", channel)
    today = str(date.today())
    
    is_new = dedupe_key not in master
    was_updated = False
    
    if is_new:
        # Nueva promo: agregar completa
        master[dedupe_key] = {col: promo.get(col, "").strip() for col in columns}
        master[dedupe_key]["last_verified_date"] = today
    else:
        # Existente: actualizar solo campos no vacíos del nuevo scrapeo + siempre last_verified_date
        existing = master[dedupe_key]
        for col in columns:
            if col == "last_verified_date":
                continue  # Se actualiza siempre al final
            new_val = promo.get(col, "").strip()
            if new_val:  # Si el nuevo valor no está vacío, actualizar
                if existing.get(col) != new_val:
                    existing[col] = new_val
                    was_updated = True
        existing["last_verified_date"] = today
    
    return is_new, was_updated


def write_master_csv_atomic(csv_path: str, master: Dict[str, Dict], columns: List[str]):
    """
    Escribe el CSV maestro de forma atómica (temp file + rename).
    Hace backup opcional antes de escribir.
    Valida que sean exactamente 16 columnas.
    Ordena por brand_name, category, promo_title.
    Usa csv.DictWriter para escribir de forma segura.
    """
    # Validar que sean exactamente 16 columnas
    if len(columns) != 16:
        raise ValueError(f"El CSV debe tener exactamente 16 columnas, pero tiene {len(columns)}: {columns}")
    
    # Validar que las columnas coincidan con CSV_COLUMNS
    if set(columns) != set(CSV_COLUMNS):
        missing = set(CSV_COLUMNS) - set(columns)
        extra = set(columns) - set(CSV_COLUMNS)
        raise ValueError(f"Columnas incorrectas. Faltan: {missing}, Extra: {extra}")
    
    # Hacer backup si el archivo existe
    backup_path = csv_path.replace(".csv", ".backup.csv")
    if os.path.exists(csv_path):
        try:
            shutil.copy2(csv_path, backup_path)
            print(f"✓ Backup creado: {backup_path}")
        except Exception as e:
            print(f"⚠ Advertencia: no se pudo crear backup: {e}")
    
    # Crear lista de filas ordenadas
    rows = []
    for dedupe_key, row in master.items():
        # Asegurar que todas las filas tengan las 16 columnas exactas
        clean_row = {col: (row.get(col) or "").strip() for col in columns}
        rows.append(clean_row)
    
    # Ordenar por brand_name, category, promo_title
    rows.sort(key=lambda r: (
        r.get("brand_name", "").lower(),
        r.get("category", "").lower(),
        r.get("promo_title", "").lower()
    ))
    
    # Escribir a archivo temporal usando csv.DictWriter
    temp_fd, temp_path = tempfile.mkstemp(suffix=".csv", dir=os.path.dirname(csv_path) or ".")
    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8", newline="") as f:
            # Usar csv.DictWriter con quoting para manejar comas correctamente
            writer = csv.DictWriter(
                f, 
                fieldnames=CSV_COLUMNS, 
                extrasaction='ignore',
                quoting=csv.QUOTE_MINIMAL  # Quote solo cuando sea necesario (comas, newlines, etc.)
            )
            writer.writeheader()
            for row in rows:
                # Asegurar que solo escribimos las columnas esperadas
                clean_row = {col: (row.get(col, "") or "") for col in CSV_COLUMNS}
                writer.writerow(clean_row)
        
        # Renombrar atómicamente
        shutil.move(temp_path, csv_path)
        print(f"✓ CSV maestro escrito atómicamente: {csv_path}")
        print(f"  • {len(rows)} filas")
        print(f"  • {len(CSV_COLUMNS)} columnas: {', '.join(CSV_COLUMNS)}")
    except Exception as e:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise e


def get_initial_seed_urls(registry: Dict[str, Dict]) -> List[str]:
    """Genera lista inicial de URLs semilla desde el registry."""
    # URLs base conocidas por dominio
    seed_urls = [
        "https://timhortonsmx.com/es/promocionestyc.html",
        "https://pide.burgerking.com.mx/noches-bk/",
        "https://www.burgerking.com.mx/ofertas/rewards/",
        "https://kfc.com.mx/es/coupons",
        "https://soporte.dominos.com.mx/documents/tycosdominos.pdf",
        "https://www.subway.com/es-mx/promociones",
        "https://www.pizzahut.com.mx/promociones/terminos-condiciones-nueva-app-7f4d9e",
        "https://rewards.starbucks.mx/termsAndConditions",
        "https://www.gruponutrisa.mx/terminos-y-condiciones/",
        "https://cinepolis.com/club-cinepolis-id/",
        "https://www.visa.com.mx/es_mx/promociones/cinemex/161163",
        "https://rappicard.mx/beneficios/cinemex/",
        "https://www.fiftyfiftycard.mx/",
    ]
    return seed_urls


def main():
    # Cargar configuración desde env vars
    master_csv = os.environ.get("MASTER_CSV", DEFAULT_MASTER_CSV)
    discovered_links_csv = os.environ.get("DISCOVERED_LINKS_CSV", DEFAULT_DISCOVERED_LINKS_CSV)
    check_only = os.environ.get("CHECK_ONLY", "0") == "1"
    max_pages_per_domain = int(os.environ.get("MAX_PAGES_PER_DOMAIN", DEFAULT_MAX_PAGES_PER_DOMAIN))
    keywords_str = os.environ.get("KEYWORDS", DEFAULT_KEYWORDS)
    keywords = [k.strip() for k in keywords_str.split(",") if k.strip()]
    
    print("=" * 60)
    print("Collector de Promociones")
    print("=" * 60)
    print(f"MASTER_CSV: {master_csv}")
    print(f"DISCOVERED_LINKS_CSV: {discovered_links_csv}")
    print(f"CHECK_ONLY: {check_only}")
    print(f"MAX_PAGES_PER_DOMAIN: {max_pages_per_domain}")
    print(f"KEYWORDS: {keywords}")
    print()
    
    # Cargar configuraciones
    allowed_domains = load_allowed_domains()
    print(f"Dominios permitidos: {len(allowed_domains)}")
    
    registry = load_source_registry()
    print(f"Fuentes registradas: {len(registry)}")
    
    # Cargar CSV maestro
    master, columns = load_master_csv(master_csv)
    
    # Cargar links descubiertos
    discovered_links = load_discovered_links(discovered_links_csv)
    print(f"Links ya descubiertos: {len(discovered_links)}")
    
    if check_only:
        print("\n[MODO CHECK_ONLY: Solo validación, no se escriben CSVs]")
        return
    
    # Estadísticas
    stats = {
        "new_promos": 0,
        "updated_promos": 0,
        "new_links": 0,
        "domains_scraped": {},
    }
    
    # URLs semilla iniciales
    seed_urls = get_initial_seed_urls(registry)
    urls_to_process = list(seed_urls)
    processed_urls = set()
    domain_page_count = {}
    max_total_pages = max_pages_per_domain * len(allowed_domains) * 2  # Aumentar límite para obtener más promos
    
    print(f"\nProcesando {len(urls_to_process)} URLs semilla...")
    print(f"Límite máximo de páginas: {max_total_pages}")
    
    # Procesar URLs
    iteration = 0
    while urls_to_process and len(processed_urls) < max_total_pages:
        iteration += 1
        url = urls_to_process.pop(0)
        if url in processed_urls:
            continue
        
        domain = get_domain(url)
        if domain not in allowed_domains:
            continue
        
        # Contar páginas por dominio
        domain_page_count[domain] = domain_page_count.get(domain, 0) + 1
        if domain_page_count[domain] > max_pages_per_domain:
            continue
        
        processed_urls.add(url)
        
        # Scrapear
        promos, new_links = scrape_url(
            url, keywords, allowed_domains, registry,
            discovered_links, discovered_links_csv
        )
        
        # Merge promos en master
        for promo in promos:
            is_new, was_updated = merge_promo_into_master(master, promo, columns)
            if is_new:
                stats["new_promos"] += 1
            elif was_updated:
                stats["updated_promos"] += 1
            
            # Contar por dominio
            promo_domain = get_domain(promo.get("source_url", ""))
            stats["domains_scraped"][promo_domain] = stats["domains_scraped"].get(promo_domain, 0) + 1
        
        # Agregar nuevos links a la cola (si pertenecen a dominios registrados)
        for link in new_links:
            link_domain = get_domain(link)
            if link_domain in registry and link not in processed_urls and len(processed_urls) < max_total_pages:
                urls_to_process.append(link)
                stats["new_links"] += 1
        
        print(f"  [{iteration}] Promos encontradas: {len(promos)}, Links nuevos: {len(new_links)}, Total promos: {len(master)}")
        
        # Si ya tenemos suficientes promos, podemos parar antes
        if len(master) >= 320:
            print(f"  ✓ Objetivo alcanzado: {len(master)} promociones (>= 320)")
            break
    
    # Escribir CSV maestro
    print("\nEscribiendo CSV maestro...")
    write_master_csv_atomic(master_csv, master, columns)
    
    # Reporte final
    print("\n" + "=" * 60)
    print("REPORTE FINAL - COLLECTOR")
    print("=" * 60)
    print(f"📊 Filas nuevas agregadas al CSV: {stats['new_promos']}")
    print(f"🔄 Filas actualizadas en CSV: {stats['updated_promos']}")
    print(f"🔗 Links nuevos descubiertos: {stats['new_links']}")
    print(f"📁 Total filas en CSV maestro: {len(master)}")
    if stats["domains_scraped"]:
        print(f"\nTop 10 dominios por número de promos:")
        sorted_domains = sorted(stats["domains_scraped"].items(), key=lambda x: x[1], reverse=True)
        for domain, count in sorted_domains[:10]:
            print(f"  • {domain}: {count} promos")
    
    print("\n✅ Collector completado exitosamente")
    print(f"\n📝 CSV maestro actualizado: {master_csv}")
    print(f"📝 Links descubiertos guardados en: {discovered_links_csv}")


if __name__ == "__main__":
    main()

