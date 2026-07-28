"""Constants for the Familyboard Pantry integration."""

DOMAIN = "familyboard_pantry"

CONF_BASE_URL = "base_url"
CONF_API_KEY = "api_key"
CONF_VERIFY_SSL = "verify_ssl"
CONF_DEFAULT_LOCATION_ID = "default_location_id"
CONF_DEFAULT_QU_ID = "default_qu_id"
CONF_EXPIRING_SOON_DAYS = "expiring_soon_days"

DEFAULT_VERIFY_SSL = True
DEFAULT_EXPIRING_SOON_DAYS = 5

# Same palette as every other Familyboard product, for a consistent look
# across all cards.
DEFAULT_PALETTE = [
    "#F2A6A0",  # coral
    "#8FC1D4",  # sky blue
    "#F6D186",  # sand yellow
    "#A8D5BA",  # sage green
    "#C9A6E0",  # lavender
    "#F2A65A",  # warm orange
    "#7FB3B0",  # teal
    "#E397C4",  # pink
]

DEFAULT_SCAN_INTERVAL_MINUTES = 5

PLATFORMS = ["sensor"]

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}_storage"

# Grocy's sentinel best-before-date meaning "this product never expires".
GROCY_NEVER_EXPIRES_DATE = "2999-12-31"

# Recommended prefix for printed location barcode labels. Letting
# lookup_barcode() recognize this prefix before even touching storage or
# Grocy also makes an accidental collision with a real product EAN/UPC
# effectively impossible.
LOCATION_BARCODE_PREFIX = "FBP-LOC-"
