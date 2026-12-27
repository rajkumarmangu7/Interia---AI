"""MongoDB connection manager using PyMongo."""

from typing import Optional

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.config.settings import get_settings
from app.utils.exceptions import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)

USERS_COLLECTION = "users"
DESIGNS_COLLECTION = "designs"
UPLOADED_IMAGES_COLLECTION = "uploaded_images"
REVOKED_TOKENS_COLLECTION = "revoked_tokens"
PRICING_RESEARCH_COLLECTION = "pricing_research"
PRODUCTS_COLLECTION = "products"
GENERATED_IMAGE_CACHE_COLLECTION = "generated_image_cache"


class MongoDBManager:
    """Manages PyMongo client lifecycle, health checks, and collection indexes."""

    def __init__(self) -> None:
        self._client: Optional[MongoClient] = None
        self._database: Optional[Database] = None

    @property
    def client(self) -> Optional[MongoClient]:
        return self._client

    @property
    def database(self) -> Database:
        if self._database is None:
            raise ServiceUnavailableError(
                "Database connection is not initialized.",
                error_code="DATABASE_NOT_INITIALIZED",
            )
        return self._database

    def connect(self, uri: Optional[str] = None, db_name: Optional[str] = None) -> Database:
        """Connect to MongoDB, verify reachability with ping, and ensure indexes."""
        settings = get_settings()
        target_uri = uri or settings.mongodb_uri
        target_db = db_name or settings.mongodb_db_name

        if self._client is not None and self._database is not None:
            return self._database

        try:
            client: MongoClient = MongoClient(
                target_uri,
                serverSelectionTimeoutMS=15000,
                connectTimeoutMS=15000,
                socketTimeoutMS=20000,
                tz_aware=True,
            )
            client.admin.command("ping")
            db = client[target_db]
            self._client = client
            self._database = db
            self.ensure_indexes()
            logger.info("Connected to MongoDB database '%s'.", target_db)
            return db
        except PyMongoError as exc:
            logger.error("Failed to connect to MongoDB: %s", exc)
            raise ServiceUnavailableError(
                "Unable to connect to MongoDB database.",
                error_code="DATABASE_CONNECTION_FAILED",
            ) from exc

    def set_database(self, database: Database, client: Optional[MongoClient] = None) -> None:
        """Inject a database instance (primarily used by tests)."""
        self._client = client
        self._database = database

    def disconnect(self) -> None:
        """Close the MongoDB client connection."""
        if self._client is not None:
            self._client.close()
            logger.info("Disconnected from MongoDB.")
        self._client = None
        self._database = None

    def ping(self) -> bool:
        """Check whether the connected MongoDB server is responsive."""
        if self._database is None:
            return False
        try:
            self._database.command("ping")
            return True
        except PyMongoError:
            return False

    def ensure_indexes(self) -> None:
        """Create required indexes idempotently."""
        db = self.database
        db[USERS_COLLECTION].create_index([("email", ASCENDING)], unique=True, name="uniq_users_email")
        db[UPLOADED_IMAGES_COLLECTION].create_index(
            [("user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_uploads_user_created",
        )
        db[DESIGNS_COLLECTION].create_index(
            [("user_id", ASCENDING), ("updated_at", DESCENDING)],
            name="idx_designs_user_updated",
        )
        db[REVOKED_TOKENS_COLLECTION].create_index(
            [("jti", ASCENDING)], unique=True, name="uniq_revoked_jti"
        )
        db[REVOKED_TOKENS_COLLECTION].create_index(
            [("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_revoked_expires"
        )
        db[PRICING_RESEARCH_COLLECTION].create_index(
            [("city_normalized", ASCENDING), ("category", ASCENDING), ("created_at", DESCENDING)],
            name="idx_pricing_city_cat_created",
        )
        db[PRODUCTS_COLLECTION].create_index(
            [("product_id", ASCENDING)], unique=True, name="uniq_products_product_id"
        )
        db[PRODUCTS_COLLECTION].create_index(
            [("category", ASCENDING), ("item_subtype", ASCENDING), ("price_inr", ASCENDING)],
            name="idx_products_cat_subtype_price",
        )
        db[PRODUCTS_COLLECTION].create_index(
            [("budget_tier", ASCENDING), ("verification_status", ASCENDING)],
            name="idx_products_tier_verified",
        )
        db[PRODUCTS_COLLECTION].create_index(
            [("source_url", ASCENDING)], sparse=True, name="idx_products_source_url"
        )
        db[GENERATED_IMAGE_CACHE_COLLECTION].create_index(
            [("cache_key", ASCENDING)], unique=True, name="uniq_gen_cache_key"
        )
        db[GENERATED_IMAGE_CACHE_COLLECTION].create_index(
            [("user_id", ASCENDING), ("image_id", ASCENDING)],
            name="idx_gen_cache_user_image",
        )


mongo_manager = MongoDBManager()


def get_database() -> Database:
    """FastAPI dependency returning the active MongoDB database."""
    return mongo_manager.database


def get_users_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[USERS_COLLECTION]


def get_designs_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[DESIGNS_COLLECTION]


def get_uploads_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[UPLOADED_IMAGES_COLLECTION]


def get_revoked_tokens_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[REVOKED_TOKENS_COLLECTION]


def get_pricing_research_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[PRICING_RESEARCH_COLLECTION]


def get_products_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[PRODUCTS_COLLECTION]


def get_generated_image_cache_collection(db: Optional[Database] = None) -> Collection:
    return (db if db is not None else get_database())[GENERATED_IMAGE_CACHE_COLLECTION]
