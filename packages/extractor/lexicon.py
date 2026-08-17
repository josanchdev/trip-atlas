"""Vocabulario compartido por los resolvers de texto.

Nada de esto es inteligente: son listas. Están aquí, y no dentro de un
resolver, porque `caption` y `hashtag` miran el mismo texto buscando cosas
distintas y no tiene sentido mantener dos copias que se van separando.

Los TikToks vienen mezclados en inglés y español ("this hotel in China",
"sitios para comer en Japón"), así que los alias van en los dos idiomas y la
salida es siempre la forma en español, que es la que pinta el prototipo.
"""

from __future__ import annotations

import re
import unicodedata

from .models import Category

# ── normalización ───────────────────────────────────────────────────


def fold(text: str) -> str:
    """Minúsculas sin acentos, para comparar sin sufrir."""
    stripped = unicodedata.normalize("NFD", text)
    stripped = "".join(c for c in stripped if unicodedata.category(c) != "Mn")
    return stripped.casefold()


# ── categorías ──────────────────────────────────────────────────────
# El peso dice cuánto vale un acierto. "resort" nombra un sitio; "stay" puede
# aparecer en cualquier frase. Sin pesos, una palabra suelta de relleno gana a
# la que de verdad clasifica.

CATEGORY_KEYWORDS: dict[Category, dict[str, float]] = {
    "hotel": {
        "hotel": 1.0, "resort": 1.0, "hostel": 1.0, "hostal": 1.0, "ryokan": 1.0,
        "guesthouse": 1.0, "riad": 1.0, "parador": 1.0, "motel": 1.0, "albergue": 1.0,
        "villa": 0.7, "bungalow": 0.7, "lodge": 0.7, "glamping": 0.9, "camping": 0.8,
        "airbnb": 0.8, "alojamiento": 0.9, "hospedaje": 0.9, "overwater": 0.7,
        "suite": 0.5, "dormir": 0.6, "stay": 0.4, "staycation": 0.7, "checkin": 0.4,
    },
    "food": {
        "restaurante": 1.0, "restaurant": 1.0, "cafeteria": 0.9, "cafe": 0.8,
        "coffee": 0.7, "bakery": 0.9, "panaderia": 0.9, "pasteleria": 0.9,
        "heladeria": 0.9, "gelato": 0.7, "izakaya": 1.0, "ramen": 0.9, "sushi": 0.9,
        "taberna": 0.8, "bistro": 0.9, "trattoria": 0.9, "pizzeria": 0.9,
        "marisqueria": 0.9, "asador": 0.9, "michelin": 0.8, "brunch": 0.8,
        "desayuno": 0.7, "breakfast": 0.7, "almuerzo": 0.6, "lunch": 0.5,
        "cena": 0.6, "dinner": 0.5, "comer": 0.8, "comida": 0.6, "food": 0.6,
        "foodie": 0.8, "eat": 0.5, "eats": 0.6, "streetfood": 0.9, "tapas": 0.8,
        "menu": 0.5, "degustacion": 0.7, "gastronomia": 0.8,
    },
    "nature": {
        "playa": 0.9, "beach": 0.9, "montana": 0.8, "mountain": 0.8, "hike": 0.9,
        "hiking": 0.9, "senderismo": 0.9, "trail": 0.7, "ruta": 0.5,
        "cascada": 0.9, "waterfall": 0.9, "lago": 0.8, "lake": 0.8, "rio": 0.6,
        "parque": 0.8, "park": 0.7, "nationalpark": 1.0, "reserva": 0.6,
        "templo": 1.0, "temple": 1.0, "santuario": 0.9, "shrine": 1.0,
        "museo": 1.0, "museum": 1.0, "galeria": 0.7, "gallery": 0.7,
        "jardin": 0.8, "garden": 0.8, "isla": 0.8, "island": 0.8,
        "mirador": 0.9, "viewpoint": 0.9, "vistas": 0.8, "views": 0.7,
        "atardecer": 0.7, "sunset": 0.7, "amanecer": 0.7, "sunrise": 0.7,
        "cueva": 0.8, "cave": 0.8, "canon": 0.7, "canyon": 0.8, "volcan": 0.9,
        "castillo": 0.9, "castle": 0.9, "palacio": 0.9, "palace": 0.9,
        "ruinas": 0.9, "ruins": 0.9, "acuario": 0.9, "aquarium": 0.9,
        "onsen": 0.9, "termas": 0.8, "snorkel": 0.8, "buceo": 0.8, "diving": 0.8,
        "actividades": 0.6, "activities": 0.6, "thingstodo": 0.8,
        "sightseeing": 0.8, "excursion": 0.7, "visitar": 0.5, "ver": 0.3,
    },
    "shop": {
        "tienda": 0.8, "shop": 0.7, "shopping": 0.9, "store": 0.6,
        "boutique": 0.9, "mall": 0.9, "outlet": 0.8, "souvenir": 0.8,
        "souvenirs": 0.8, "thrift": 0.9, "vintage": 0.7, "libreria": 0.9,
        "bookstore": 0.9, "artesania": 0.8, "mercadillo": 0.8,
    },
}

#: "market" cae en comer o en comprar según el resto del texto. Ante la duda,
#: en el viaje que describe este proyecto un mercado se visita para comer.
AMBIGUOUS_MARKET = {"mercado", "market", "mercat", "nightmarket"}

CATEGORY_MIN_SCORE = 0.6


def guess_category(text: str) -> tuple[Category, float] | None:
    """Categoría más apoyada por el texto, con su confianza.

    Devuelve `None` si nada la sostiene: es mejor que la ficha salga con
    `other` por defecto a colocarla mal en la leyenda.
    """
    words = set(re.findall(r"[a-z0-9]+", fold(text)))
    if not words:
        return None

    scores: dict[Category, float] = {}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        hit = sum(weight for word, weight in keywords.items() if word in words)
        if hit:
            scores[cat] = hit
    if words & AMBIGUOUS_MARKET:
        scores["food"] = scores.get("food", 0.0) + 0.6

    if not scores:
        return None
    best = max(scores, key=lambda c: scores[c])
    top = scores[best]
    if top < CATEGORY_MIN_SCORE:
        return None

    # Dos categorías empatadas es una señal peor que una sola clara.
    runner_up = max((v for c, v in scores.items() if c != best), default=0.0)
    conf = min(0.85, 0.45 + 0.2 * top) - min(0.2, 0.15 * runner_up)
    return best, round(max(conf, 0.3), 2)


# ── países ──────────────────────────────────────────────────────────
# Alias en inglés y español → nombre en español, que es el que pinta la ficha.
# No es el mundo entero: son los destinos que aparecen en vídeos de viajes.
# Añadir uno es una línea.

COUNTRY_ALIASES: dict[str, str] = {}


def _country(spanish: str, *aliases: str) -> None:
    COUNTRY_ALIASES[fold(spanish)] = spanish
    for alias in aliases:
        COUNTRY_ALIASES[fold(alias)] = spanish


_country("China", "china", "prc", "mainland china")
_country("Japón", "japan", "japon", "nippon")
_country("Corea del Sur", "south korea", "korea", "corea", "coreadelsur", "skorea")
_country("Tailandia", "thailand")
_country("Vietnam", "viet nam")
_country("Indonesia", "bali")
_country("Filipinas", "philippines")
_country("Malasia", "malaysia")
_country("Singapur", "singapore")
_country("Camboya", "cambodia")
_country("Laos")
_country("India")
_country("Nepal")
_country("Sri Lanka", "srilanka")
_country("Maldivas", "maldives")
_country("Emiratos Árabes Unidos", "uae", "dubai", "abu dhabi", "emiratos")
_country("Turquía", "turkey", "turkiye", "turquia")
_country("Jordania", "jordan")
_country("Egipto", "egypt")
_country("Marruecos", "morocco")
_country("Túnez", "tunisia")
_country("Sudáfrica", "south africa", "sudafrica")
_country("Kenia", "kenya")
_country("Tanzania", "zanzibar")
_country("Namibia")
_country("España", "spain", "espana")
_country("Portugal")
_country("Francia", "france")
_country("Italia", "italy")
_country("Grecia", "greece")
_country("Alemania", "germany")
_country("Austria", "austria")
_country("Suiza", "switzerland")
_country("Países Bajos", "netherlands", "holland", "holanda", "paisesbajos")
_country("Bélgica", "belgium", "belgica")
_country("Reino Unido", "united kingdom", "uk", "england", "scotland", "inglaterra", "escocia")
_country("Irlanda", "ireland")
_country("Islandia", "iceland")
_country("Noruega", "norway")
_country("Suecia", "sweden")
_country("Finlandia", "finland")
_country("Dinamarca", "denmark")
_country("Polonia", "poland")
_country("Chequia", "czechia", "czech republic", "republica checa")
_country("Hungría", "hungary", "hungria")
_country("Croacia", "croatia")
_country("Eslovenia", "slovenia")
_country("Albania")
_country("Estados Unidos", "usa", "united states", "us", "eeuu", "estadosunidos")
_country("Canadá", "canada")
_country("México", "mexico")
_country("Cuba")
_country("Costa Rica", "costarica")
_country("Panamá", "panama")
_country("Colombia")
_country("Perú", "peru")
_country("Bolivia")
_country("Chile")
_country("Argentina", "patagonia")
_country("Brasil", "brazil")
_country("Uruguay")
_country("Australia")
_country("Nueva Zelanda", "new zealand", "nuevazelanda", "nz")

#: Tokens que resuelven ciudad y país de una vez. Corto a propósito: esto no es
#: un geocoder, solo desambigua los destinos que ya sé que salen en mis vídeos.
CITY_HINTS: dict[str, tuple[str, str]] = {
    "tokyo": ("Tokio", "Japón"),
    "tokio": ("Tokio", "Japón"),
    "kyoto": ("Kioto", "Japón"),
    "kioto": ("Kioto", "Japón"),
    "osaka": ("Osaka", "Japón"),
    "asakusa": ("Asakusa, Tokio", "Japón"),
    "shibuya": ("Shibuya, Tokio", "Japón"),
    "toyosu": ("Toyosu, Tokio", "Japón"),
    "hakone": ("Hakone", "Japón"),
    "seoul": ("Seúl", "Corea del Sur"),
    "seul": ("Seúl", "Corea del Sur"),
    "busan": ("Busan", "Corea del Sur"),
    "bukchon": ("Bukchon, Seúl", "Corea del Sur"),
    "shanghai": ("Shanghái", "China"),
    "beijing": ("Pekín", "China"),
    "pekin": ("Pekín", "China"),
    "guilin": ("Guilin", "China"),
    "chongzuo": ("Chongzuo", "China"),
    "daxin": ("Daxin, Chongzuo", "China"),
    "nanning": ("Nanning", "China"),
    "guangxi": ("Guangxi", "China"),
    "longsheng": ("Longsheng, Guangxi", "China"),
    "zhangjiajie": ("Zhangjiajie", "China"),
    "hunan": ("Hunan", "China"),
    "chengdu": ("Chengdu", "China"),
    "ubud": ("Ubud, Bali", "Indonesia"),
    "canggu": ("Canggu, Bali", "Indonesia"),
    "bangkok": ("Bangkok", "Tailandia"),
    "phuket": ("Phuket", "Tailandia"),
    "hanoi": ("Hanói", "Vietnam"),
    "saigon": ("Ciudad Ho Chi Minh", "Vietnam"),
    "singapore": ("Singapur", "Singapur"),
    "lisboa": ("Lisboa", "Portugal"),
    "lisbon": ("Lisboa", "Portugal"),
    "porto": ("Oporto", "Portugal"),
    "madrid": ("Madrid", "España"),
    "barcelona": ("Barcelona", "España"),
    "sevilla": ("Sevilla", "España"),
    "granada": ("Granada", "España"),
    "paris": ("París", "Francia"),
    "roma": ("Roma", "Italia"),
    "rome": ("Roma", "Italia"),
    "milan": ("Milán", "Italia"),
    "venecia": ("Venecia", "Italia"),
    "venice": ("Venecia", "Italia"),
    "atenas": ("Atenas", "Grecia"),
    "athens": ("Atenas", "Grecia"),
    "santorini": ("Santorini", "Grecia"),
    "estambul": ("Estambul", "Turquía"),
    "istanbul": ("Estambul", "Turquía"),
    "marrakech": ("Marrakech", "Marruecos"),
    "dubai": ("Dubái", "Emiratos Árabes Unidos"),
}

#: Palabras que nombran un tipo de sitio. Dentro de un hashtag pegado son la
#: pista de que lo de al lado es un nombre propio: #luxchongzuoresort.
VENUE_WORDS: frozenset[str] = frozenset(
    {
        "hotel", "resort", "hostel", "hostal", "ryokan", "villa", "lodge", "inn",
        "guesthouse", "riad", "spa", "onsen", "restaurant", "restaurante", "cafe",
        "coffee", "bakery", "bistro", "izakaya", "bar", "market", "mercado",
        "temple", "templo", "shrine", "museum", "museo", "park", "parque",
        "garden", "jardin", "beach", "playa", "island", "isla", "falls",
        "waterfall", "cascada", "castle", "castillo", "palace", "palacio",
        "tower", "torre", "bridge", "puente", "mall", "boutique", "store",
    }
)

#: Hashtags de alcance, no de sitio. Si me como uno de estos como nombre, la
#: ficha sale con "Fyp" y encima con confianza alta.
HASHTAG_STOPWORDS: frozenset[str] = frozenset(
    {
        "fyp", "fypage", "foryou", "foryoupage", "parati", "paratii", "viral",
        "viralvideo", "tiktok", "tiktoktravel", "trending", "xyzbca", "capcut",
        "travel", "traveltok", "traveltiktok", "traveling", "travelling",
        "viajar", "viajes", "viaje", "wanderlust", "vacation", "vacaciones",
        "holiday", "trip", "tourism", "turismo", "explore", "explorepage",
        "adventure", "aventura", "bucketlist", "backpacking", "mochilero",
        "aesthetic", "vlog", "dayinmylife", "grwm", "asmr", "fy", "tt",
        "recomendaciones", "recomendacion", "tips", "guide", "guia", "places",
        "sitios", "lugares", "hiddengem", "hiddengems", "musthave", "mustvisit",
        "photography", "reels", "instagram", "youtube", "subscribe", "follow",
        "amazing", "beautiful", "bonito", "increible", "luxury", "lujo",
    }
)


def find_country(text: str) -> str | None:
    """Primer país nombrado en el texto, en su forma española."""
    folded = fold(text)
    best: tuple[int, str] | None = None
    for alias, spanish in COUNTRY_ALIASES.items():
        match = re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", folded)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), spanish)
    return best[1] if best else None


def find_city(tokens: list[str]) -> tuple[str, str] | None:
    """Ciudad y país a partir de tokens ya separados."""
    for token in tokens:
        if hint := CITY_HINTS.get(fold(token)):
            return hint
    return None
