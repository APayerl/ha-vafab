"""Konstanter för VAFAB Miljö-integrationen."""

from datetime import timedelta

DOMAIN = "vafab"

CONF_ADDRESS = "address"
CONF_BUILDING_ID = "building_id"

# Slumpat uppdateringsintervall: aldrig oftare än varannan dag, aldrig glesare än var fjärde dag.
MIN_UPDATE_INTERVAL = timedelta(days=2)
MAX_UPDATE_INTERVAL = timedelta(days=4)
# Vid misslyckat anrop försöker vi igen med ökande väntetid (efter sista värdet
# används det sista hela tiden tills ett anrop lyckas).
RETRY_BACKOFF = (
    timedelta(minutes=1),
    timedelta(minutes=2),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(minutes=30),
    timedelta(hours=1),
)
# Efter att ett hämtningsdatum passerat hämtas ny data inom så här lång (slumpad) tid.
MAX_JITTER = timedelta(minutes=10)

STORAGE_VERSION = 1
