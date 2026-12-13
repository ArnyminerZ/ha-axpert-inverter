from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .axpert import AxpertInverter, CommandNotSupported
from .const import DOMAIN, DEFAULT_SCAN_INTERVAL, CONF_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

class AxpertDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching Axpert Inverter data."""

    def __init__(self, hass: HomeAssistant, inverter: AxpertInverter, entry: ConfigEntry):
        """Initialize."""
        self.inverter = inverter
        self.entry = entry
        
        scan_interval = entry.options.get(
            CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.firmware_version = None
        self.model_id = None
        self.model_name = None
        self.rated_information = None
        # Second MPPT tracker (QPIGS2): None = not probed yet, True/False = known
        self.has_pv2: bool | None = None
        self._pv2_failures = 0

    async def _async_update_data(self):
        """Update data via library."""
        try:
            # We run the synchronous inverter methods in the executor
            data = await self.hass.async_add_executor_job(self._io_update)
            return data
        except Exception as err:
            raise UpdateFailed(f"Error communicating with inverter: {err}")

    def _io_update(self):
        """Synchronous update logic."""
        # Fetch static data if not present
        if not self.firmware_version:
            self.firmware_version = self.inverter.get_firmware_version()
        
        if not self.model_id:
            self.model_id = self.inverter.get_model_id()
        
        if not self.model_name:
            self.model_name = self.inverter.get_model_name()

        if not self.rated_information:
            self.rated_information = self.inverter.get_rated_information()

        data = self.inverter.get_general_status()
        if not data:
            raise UpdateFailed("Received empty data from QPIGS")
            
        # Second MPPT tracker (dual-MPPT models only)
        if self.has_pv2 is not False:
            data.update(self._read_pv2())

        # Get warnings
        warnings = self.inverter.get_warnings()
        if warnings:
            data["warnings"] = warnings

        # Get mode
        mode = self.inverter.get_mode()
        if mode:
            data["mode"] = mode

        # Add rated information (QPIRI) for selectors
        if self.rated_information:
            data.update(self.rated_information)
        
        return data

    def _read_pv2(self) -> dict:
        """Read QPIGS2, probing support the first time.

        A NAK means a single-MPPT inverter: stop asking for good. Transient
        errors or unparseable answers are retried, giving up after 3 in a row.
        """
        try:
            pv2 = self.inverter.get_pv2_status()
        except CommandNotSupported:
            _LOGGER.info("Inverter doesn't support QPIGS2: assuming a single MPPT tracker")
            self.has_pv2 = False
            return {}
        except Exception as err:
            _LOGGER.debug(f"QPIGS2 failed: {err}")
            pv2 = {}

        if pv2:
            self.has_pv2 = True
            self._pv2_failures = 0
            return pv2

        if self.has_pv2 is None:
            self._pv2_failures += 1
            if self._pv2_failures >= 3:
                _LOGGER.info("QPIGS2 gave no usable answer 3 times: assuming a single MPPT tracker")
                self.has_pv2 = False
        return {}
