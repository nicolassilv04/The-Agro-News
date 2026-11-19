"""
Configurações da automação de coleta de notícias do TAN (The Agro News).
Sprint 2 - Dupla A (Card 8.7 / US-7).
Atualizado com catálogo expandido para ~50 fontes segmentadas por verticais:
- The Agro News Brasil (Notícias nacionais, safras e políticas)
- The Agro News International (Notícias globais e mercados externos)
- The Agro News Pecuária (Bovinocultura, suinocultura, avicultura e proteína animal)
- The Agro News Business (Mercado financeiro, agtechs, cotações e negócios)
"""

import os
from pathlib import Path

# Diretórios base
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Banco de dados
# Permite PostgreSQL via DATABASE_URL ou SQLite local por padrão
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR / 'tan_news.db'}")
SQLITE_DB_PATH = DATA_DIR / "tan_news.db"

# Logs
LOG_FILE_PATH = LOGS_DIR / "coleta.log"
LOG_MAX_BYTES = 5 * 1024 * 1024  # 5 MB por arquivo
LOG_BACKUP_COUNT = 5              # 5 arquivos de histórico rotativo

# Agendador
INTERVALO_HORAS_PADRAO = 3        # Disparo a cada 3 horas
MISFIRE_GRACE_TIME = 300          # 5 minutos de tolerância caso o sistema hiberne/atrase

# Scraping e requisições HTTP
DEFAULT_TIMEOUT = 12              # segundos por requisição
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 (The Agro News Ingestion Bot)"
)
REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

# Catálogo Expandido de Fontes Segmentadas (~50 fontes mapeadas)
PORTAIS_CONFIG = {
    # =========================================================================
    # THE AGRO NEWS BRASIL (Notícias Agrícolas Nacionais e Políticas Públicas)
    # =========================================================================
    "Canal Rural": {
        "url_base": "https://www.canalrural.com.br",
        "feed_url": "https://www.canalrural.com.br/feed/",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Globo Rural": {
        "url_base": "https://globorural.globo.com",
        "feed_url": "https://globorural.globo.com/rss/globorural/",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Canal Rural Agricultura": {
        "url_base": "https://www.canalrural.com.br",
        "feed_url": "https://www.canalrural.com.br/agricultura/feed/",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Sou Agro": {
        "url_base": "https://souagro.net",
        "feed_url": "https://souagro.net/feed/",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Agrishow Digital": {
        "url_base": "https://digital.agrishow.com.br",
        "feed_url": "https://digital.agrishow.com.br/feed/",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Revista Cafeicultura": {
        "url_base": "https://revistacafeicultura.com.br",
        "feed_url": "https://revistacafeicultura.com.br/index.php?tipo=rss",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Folha do Mate Agro": {
        "url_base": "https://folhadomate.com",
        "feed_url": "https://folhadomate.com/feed/",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Campograndenews Agro": {
        "url_base": "https://www.campograndenews.com.br",
        "feed_url": "https://www.campograndenews.com.br/rss",
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Agrolink": {
        "url_base": "https://www.agrolink.com.br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Notícias Agrícolas": {
        "url_base": "https://www.noticiasagricolas.com.br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Revista Cultivar": {
        "url_base": "https://revistacultivar.com.br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },
    "CNA Brasil": {
        "url_base": "https://cnabrasil.org.br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Embrapa": {
        "url_base": "https://www.embrapa.br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Rural Centro": {
        "url_base": "https://www.ruralcentro.com.br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },
    "Governo Agricultura": {
        "url_base": "https://www.gov.br/agricultura/pt-br",
        "feed_url": None,
        "categoria": "brasil",
        "idioma": "pt",
    },

    # =========================================================================
    # THE AGRO NEWS PECUÁRIA (Bovinocultura, Suinocultura, Avicultura e Proteínas)
    # =========================================================================
    "BeefPoint": {
        "url_base": "https://www.beefpoint.com.br",
        "feed_url": "https://www.beefpoint.com.br/feed/",
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "Compre Rural": {
        "url_base": "https://www.comprerural.com",
        "feed_url": "https://www.comprerural.com/feed/",
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "Abiec": {
        "url_base": "https://abiec.com.br",
        "feed_url": "https://abiec.com.br/feed/",
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "Abpa": {
        "url_base": "https://abpa-br.org",
        "feed_url": "https://abpa-br.org/feed/",
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "FeedFood": {
        "url_base": "https://feedfood.com.br",
        "feed_url": "https://feedfood.com.br/feed/",
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "Balde Branco": {
        "url_base": "https://baldebranco.com.br",
        "feed_url": "https://baldebranco.com.br/feed/",
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "Beef Magazine": {
        "url_base": "https://www.beefmagazine.com",
        "feed_url": "https://www.beefmagazine.com/rss.xml",
        "categoria": "pecuaria",
        "idioma": "en",
    },
    "National Hog Farmer": {
        "url_base": "https://www.nationalhogfarmer.com",
        "feed_url": "https://www.nationalhogfarmer.com/rss.xml",
        "categoria": "pecuaria",
        "idioma": "en",
    },
    "Scot Consultoria": {
        "url_base": "https://www.scotconsultoria.com.br",
        "feed_url": None,
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "Canal do Boi": {
        "url_base": "https://sba1.com",
        "feed_url": None,
        "categoria": "pecuaria",
        "idioma": "pt",
    },
    "The Cattle Site": {
        "url_base": "https://www.thecattlesite.com",
        "feed_url": None,
        "categoria": "pecuaria",
        "idioma": "en",
    },
    "The Pig Site": {
        "url_base": "https://www.thepigsite.com",
        "feed_url": None,
        "categoria": "pecuaria",
        "idioma": "en",
    },

    # =========================================================================
    # THE AGRO NEWS BUSINESS (Cotações, AgTechs, Finanças e Fusões/Aquisições)
    # =========================================================================
    "TheAgriBiz": {
        "url_base": "https://theagribiz.com",
        "feed_url": "https://theagribiz.com/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "AgFeed": {
        "url_base": "https://agfeed.com.br",
        "feed_url": "https://agfeed.com.br/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "Dinheiro Rural": {
        "url_base": "https://dinheirorural.com.br",
        "feed_url": "https://dinheirorural.com.br/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "Agroicone": {
        "url_base": "https://www.agroicone.com.br",
        "feed_url": "https://www.agroicone.com.br/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "Agência Safras": {
        "url_base": "https://safras.com.br",
        "feed_url": "https://safras.com.br/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "Anec": {
        "url_base": "https://anec.com.br",
        "feed_url": "https://anec.com.br/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "AgFunderNews": {
        "url_base": "https://agfundernews.com",
        "feed_url": "https://agfundernews.com/feed",
        "categoria": "business",
        "idioma": "en",
    },
    "Feedstuffs": {
        "url_base": "https://www.feedstuffs.com",
        "feed_url": "https://www.feedstuffs.com/rss.xml",
        "categoria": "business",
        "idioma": "en",
    },
    "Agri-Pulse": {
        "url_base": "https://www.agri-pulse.com",
        "feed_url": "https://www.agri-pulse.com/rss/articles",
        "categoria": "business",
        "idioma": "en",
    },
    "Global AgInvesting": {
        "url_base": "https://www.globalaginvesting.com",
        "feed_url": "https://www.globalaginvesting.com/feed/",
        "categoria": "business",
        "idioma": "en",
    },
    "Future Farming": {
        "url_base": "https://www.futurefarming.com",
        "feed_url": "https://www.futurefarming.com/feed/",
        "categoria": "business",
        "idioma": "en",
    },
    "Forbes Agro": {
        "url_base": "https://forbes.com.br",
        "feed_url": "https://forbes.com.br/forbes-agro/feed/",
        "categoria": "business",
        "idioma": "pt",
    },
    "Broadcast Agro": {
        "url_base": "https://broadcast.com.br",
        "feed_url": None,
        "categoria": "business",
        "idioma": "pt",
    },

    # =========================================================================
    # THE AGRO NEWS INTERNATIONAL (Commodities Mundiais, USDA, UE, Oceania)
    # =========================================================================
    "Farm Progress": {
        "url_base": "https://www.farmprogress.com",
        "feed_url": "https://www.farmprogress.com/rss.xml",
        "categoria": "international",
        "idioma": "en",
    },
    "Western Farm Press": {
        "url_base": "https://www.farmprogress.com",
        "feed_url": "https://www.farmprogress.com/rss.xml?category=crops",
        "categoria": "international",
        "idioma": "en",
    },
    "Agriland UK": {
        "url_base": "https://www.agriland.co.uk",
        "feed_url": "https://www.agriland.co.uk/feed/",
        "categoria": "international",
        "idioma": "en",
    },
    "Agriland IE": {
        "url_base": "https://www.agriland.ie",
        "feed_url": "https://www.agriland.ie/feed/",
        "categoria": "international",
        "idioma": "en",
    },
    "Grain Central AU": {
        "url_base": "https://www.graincentral.com",
        "feed_url": "https://www.graincentral.com/feed/",
        "categoria": "international",
        "idioma": "en",
    },
    "Beef Central AU": {
        "url_base": "https://www.beefcentral.com",
        "feed_url": "https://www.beefcentral.com/feed/",
        "categoria": "international",
        "idioma": "en",
    },
    "Sheep Central AU": {
        "url_base": "https://www.sheepcentral.com",
        "feed_url": "https://www.sheepcentral.com/feed/",
        "categoria": "international",
        "idioma": "en",
    },
    "Farmers Weekly NZ": {
        "url_base": "https://farmersweekly.co.nz",
        "feed_url": "https://farmersweekly.co.nz/feed/",
        "categoria": "international",
        "idioma": "en",
    },
    "Farming Independent": {
        "url_base": "https://www.independent.ie",
        "feed_url": "https://www.independent.ie/farming/rss",
        "categoria": "international",
        "idioma": "en",
    },
    "MercoPress Agro": {
        "url_base": "https://en.mercopress.com",
        "feed_url": "https://en.mercopress.com/rss/agriculture",
        "categoria": "international",
        "idioma": "en",
    },
    "World Grain": {
        "url_base": "https://www.world-grain.com",
        "feed_url": "https://www.world-grain.com/rss/articles",
        "categoria": "international",
        "idioma": "en",
    },
    "Agrarheute": {
        "url_base": "https://www.agrarheute.com",
        "feed_url": "https://www.agrarheute.com/rss.xml",
        "categoria": "international",
        "idioma": "de",
    },
}
