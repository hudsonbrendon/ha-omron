DOMAIN = "omron"
CONF_KEY = "key"
CONF_MODEL = "model"
CONF_SET_CLOCK = "set_clock"
EVENT_MEASUREMENT = "omron_nova_medicao"
MAX_RECORDS = 500  # kept in .storage (the device itself holds 60)
RETRY_SECONDS = 20
SYNC_COOLDOWN = 90  # seconds after a good sync before reconnecting on the same advertisement burst
