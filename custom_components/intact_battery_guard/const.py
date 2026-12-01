"""Constants for intAct Battery Guard."""

DOMAIN = "intact_battery_guard"

CONF_ADDRESS = "address"
CONF_KEY = "aes_key"
CONF_BATTERY_TYPE = "battery_type"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SCAN_INTERVAL = 60  # seconds between two connections
MIN_SCAN_INTERVAL = 15
MAX_SCAN_INTERVAL = 3600

# Total budget per poll: connect + handshake + 5 discarded notifications
UPDATE_TIMEOUT = 40
NOTIFY_TIMEOUT = 20

# First 3 bytes of the vendor MAC (50:54:7B:xx:xx:xx per the reference project)
MAC_PREFIX = "50:54:7B"
