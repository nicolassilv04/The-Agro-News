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
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from dotenv import dotenv_values, load_dotenv

# Diretórios base
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

SQLITE_DB_PATH = DATA_DIR / "tan_news.db"

# Em testes, não carregamos .env no processo. Os valores de produção ainda são
# lidos sem exposição para impedir que TEST_DATABASE_URL aponte para o mesmo banco.
if os.environ.get("TAN_ENV", "").strip().lower() != "test":
    load_dotenv(BASE_DIR / ".env", override=False)

TAN_ENV = os.environ.get("TAN_ENV", "").strip().lower()
if TAN_ENV not in {"development", "test", "production"}:
    raise RuntimeError(
        "Defina TAN_ENV explicitamente como development, test ou production."
    )

if os.environ.get("TAN_TEST_MODE") == "1" and TAN_ENV != "test":
    raise RuntimeError("TAN_TEST_MODE exige TAN_ENV=test.")

# Mantida para compatibilidade de leitura; a escolha do backend é feita pelo resolver.
DATABASE_URL = os.environ.get("DATABASE_URL")


@dataclass(frozen=True)
class PostgresIdentity:
    host: str
    port: int
    database: str
    username: str


@dataclass(frozen=True)
class DatabaseTarget:
    environment: str
    backend: str
    url: str
    sqlite_path: Optional[Path] = None


def _postgres_identity(url: str) -> PostgresIdentity:
    parsed = urlsplit(url.replace("postgresql+psycopg://", "postgresql://", 1))
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("A URL informada não é PostgreSQL.")
    if not parsed.hostname or not parsed.path.strip("/") or not parsed.username:
        raise ValueError("A URL PostgreSQL precisa informar host, banco e usuário.")
    return PostgresIdentity(
        host=parsed.hostname.lower().rstrip("."),
        port=parsed.port or 5432,
        database=unquote(parsed.path.strip("/")),
        username=unquote(parsed.username),
    )


def _libpq_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _validate_production_target(url: str, environ: Mapping[str, str]) -> str:
    identity = _postgres_identity(url)
    expected_host = environ.get("TAN_EXPECTED_PRODUCTION_HOST", "").strip().lower().rstrip(".")
    expected_database = environ.get("TAN_EXPECTED_PRODUCTION_DATABASE", "").strip()
    if not expected_host or not expected_database:
        raise RuntimeError(
            "Production exige TAN_EXPECTED_PRODUCTION_HOST e "
            "TAN_EXPECTED_PRODUCTION_DATABASE."
        )
    if identity.host != expected_host or identity.database != expected_database:
        raise ValueError("DATABASE_URL não corresponde ao destino de produção autorizado.")

    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    ssl_modes = [value.lower() for key, value in query if key.lower() == "sslmode"]
    if not ssl_modes:
        query.append(("sslmode", "require"))
    elif any(mode not in {"require", "verify-ca", "verify-full"} for mode in ssl_modes):
        raise ValueError("Production exige sslmode=require ou validação TLS mais forte.")
    return urlunsplit(parts._replace(query=urlencode(query)))


def _sqlite_path(url: str) -> Path:
    if not url.startswith("sqlite:///") or url == "sqlite:///:memory:":
        raise ValueError("A configuração de desenvolvimento aceita somente SQLite em arquivo.")
    raw_path = url[len("sqlite:///"):]
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


def _production_urls(environ: Mapping[str, str]) -> list[str]:
    candidates = [
        environ.get("DATABASE_URL", ""),
        environ.get("NEON_DATABASE_URL", ""),
    ]
    dotenv = dotenv_values(BASE_DIR / ".env")
    candidates.extend([
        str(dotenv.get("DATABASE_URL") or ""),
        str(dotenv.get("NEON_DATABASE_URL") or ""),
    ])
    return [candidate for candidate in candidates if candidate.startswith(("postgres://", "postgresql://", "postgresql+psycopg://"))]


def _validate_test_database(url: str, environ: Mapping[str, str]) -> None:
    if not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        raise ValueError("TEST_DATABASE_URL precisa apontar para PostgreSQL.")
    identity = _postgres_identity(url)
    if identity.host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("TEST_DATABASE_URL deve usar um servidor PostgreSQL local.")
    expected_host = environ.get("TAN_TEST_DATABASE_HOST", "").strip().lower()
    if not expected_host or expected_host != identity.host:
        raise ValueError(
            "Confirme o host local do banco de teste em TAN_TEST_DATABASE_HOST."
        )
    for production_url in _production_urls(environ):
        production = _postgres_identity(production_url)
        if identity == production or (
            identity.database == production.database
            and identity.username == production.username
        ):
            raise ValueError(
                "TEST_DATABASE_URL corresponde à identidade do banco de produção."
            )
    confirmation = environ.get("TAN_ALLOW_TEST_DATABASE", "")
    if confirmation != "CONFIRM_DISPOSABLE_TEST_DATABASE":
        raise ValueError(
            "Autorize o banco PostgreSQL descartável com TAN_ALLOW_TEST_DATABASE."
        )


def resolve_database_target(
    db_path: Optional[Path] = None,
    database_url: Optional[str] = None,
    *,
    environment: Optional[str] = None,
    environ: Optional[Mapping[str, str]] = None,
) -> DatabaseTarget:
    """Resolve um único destino de banco sem fallback entre ambientes."""
    env = os.environ if environ is None else environ
    selected_environment = (environment or env.get("TAN_ENV", "")).strip().lower()
    if selected_environment not in {"development", "test", "production"}:
        raise RuntimeError("TAN_ENV deve ser development, test ou production.")
    if env.get("TAN_TEST_MODE") == "1" and selected_environment != "test":
        raise RuntimeError("TAN_TEST_MODE exige TAN_ENV=test.")
    if db_path is not None and database_url is not None:
        raise ValueError("Informe db_path ou database_url, nunca ambos.")

    if selected_environment == "test":
        if database_url is not None:
            configured_test_url = env.get("TEST_DATABASE_URL")
            if not configured_test_url or database_url != configured_test_url:
                raise ValueError(
                    "Testes PostgreSQL só podem usar TEST_DATABASE_URL explicitamente."
                )
            _validate_test_database(database_url, env)
            return DatabaseTarget(
                selected_environment, "postgresql", _libpq_url(database_url)
            )
        if db_path is None:
            raise ValueError(
                "Testes devem fornecer db_path temporário ou TEST_DATABASE_URL."
            )
        path = Path(db_path).expanduser().resolve()
        try:
            path.relative_to(Path(tempfile.gettempdir()).resolve())
        except ValueError as exc:
            raise ValueError(
                "db_path de teste deve ficar dentro do diretório temporário."
            ) from exc
        return DatabaseTarget(
            selected_environment, "sqlite", f"sqlite:///{path}", path
        )

    if selected_environment == "development":
        if env.get("NEON_DATABASE_URL"):
            raise ValueError(
                "NEON_DATABASE_URL não pode ser usado em development; use SQLite local."
            )
        if env.get("TEST_DATABASE_URL"):
            raise ValueError(
                "TEST_DATABASE_URL não pode ser usado fora de TAN_ENV=test."
            )
        configured_url = env.get("DATABASE_URL")
        configured_path = env.get("DB_PATH")
        if configured_url and configured_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
            raise ValueError(
                "DATABASE_URL PostgreSQL bloqueada em development; use TAN_ENV=production."
            )
        if db_path is not None:
            path = Path(db_path).expanduser().resolve()
            if configured_path and Path(configured_path).expanduser().resolve() != path:
                raise ValueError("db_path conflita com DB_PATH.")
            if configured_url and _sqlite_path(configured_url) != path:
                raise ValueError("db_path conflita com DATABASE_URL.")
        elif database_url is not None:
            if configured_url and configured_url != database_url:
                raise ValueError("database_url conflita com DATABASE_URL.")
            path = _sqlite_path(database_url)
            if configured_path and Path(configured_path).expanduser().resolve() != path:
                raise ValueError("database_url conflita com DB_PATH.")
        elif configured_path:
            if configured_url:
                raise ValueError("Defina somente uma entre DB_PATH e DATABASE_URL.")
            path = Path(configured_path).expanduser().resolve()
        elif configured_url:
            path = _sqlite_path(configured_url)
        else:
            path = SQLITE_DB_PATH.resolve()
        return DatabaseTarget(selected_environment, "sqlite", f"sqlite:///{path}", path)

    if db_path is not None:
        raise ValueError("db_path não pode selecionar o banco em production.")
    if env.get("DB_PATH") or env.get("TEST_DATABASE_URL") or env.get("NEON_DATABASE_URL"):
        raise ValueError(
            "Em production, use somente DATABASE_URL; DB_PATH e URLs auxiliares são proibidas."
        )
    configured_url = env.get("DATABASE_URL")
    if not configured_url or not configured_url.startswith(
        ("postgres://", "postgresql://", "postgresql+psycopg://")
    ):
        raise ValueError("Production exige DATABASE_URL PostgreSQL explícita.")
    if database_url is not None and database_url != configured_url:
        raise ValueError("database_url conflita com DATABASE_URL.")
    secured_url = _validate_production_target(configured_url, env)
    return DatabaseTarget(
        selected_environment, "postgresql", _libpq_url(secured_url)
    )


def require_production_read_url() -> str:
    """Return production PostgreSQL URL only after an explicit read-only authorization."""
    if os.environ.get("TAN_ENV", "").strip().lower() != "production":
        raise RuntimeError("Esta operação exige TAN_ENV=production explícito.")
    if os.environ.get("TAN_ALLOW_PRODUCTION_READS") != "CONFIRM_PRODUCTION_READ_ONLY":
        raise RuntimeError(
            "Autorize a leitura de produção com TAN_ALLOW_PRODUCTION_READS."
        )
    return resolve_database_target().url


def require_production_pipeline_authorization() -> None:
    """Block production pipeline work unless write and pipeline grants are present."""
    if os.environ.get("TAN_ENV", "").strip().lower() != "production":
        return
    if os.environ.get("TAN_ALLOW_PRODUCTION_WRITES") != "CONFIRM_PRODUCTION_WRITES":
        raise RuntimeError(
            "Execução de pipeline em production exige TAN_ALLOW_PRODUCTION_WRITES."
        )
    if os.environ.get("TAN_ALLOW_PRODUCTION_PIPELINE") != "CONFIRM_PRODUCTION_PIPELINE":
        raise RuntimeError(
            "Execução de pipeline em production exige TAN_ALLOW_PRODUCTION_PIPELINE."
        )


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
