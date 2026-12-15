import logging
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .axpert import AxpertInverter
from .const import DOMAIN, CONF_BACKEND, CONF_DEVICE_PATH, CONF_DEVICE_PHYS, BACKEND_USB
from .coordinator import AxpertDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.SELECT, Platform.BINARY_SENSOR, Platform.NUMBER]

# Only read-only queries (Q...) may be sent through the raw service. Writes (PF factory reset,
# PSDV/PCVV/PBFT battery voltages, POP/PCP priorities, ...) go through the validated entities.
SEND_COMMAND_SCHEMA = vol.Schema(
    {
        vol.Required("command"): vol.All(cv.string, vol.Upper, vol.Match(r"^Q[A-Z0-9]{1,9}\Z")),
        vol.Optional("entry_id"): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Axpert Inverter component and its services."""

    async def handle_send_command(call: ServiceCall):
        """Send a read-only query to the inverter and return its response."""
        coordinators: dict = hass.data.get(DOMAIN, {})
        entry_id = call.data.get("entry_id")
        if entry_id is not None:
            coordinator = coordinators.get(entry_id)
        elif len(coordinators) == 1:
            coordinator = next(iter(coordinators.values()))
        else:
            coordinator = None
        if coordinator is None:
            raise ServiceValidationError(
                "No matching loaded Axpert inverter; pass entry_id when several are configured"
            )

        command = call.data["command"]
        try:
            _LOGGER.debug("Sending command: %s", command)
            response = await hass.async_add_executor_job(coordinator.inverter.send_command, command)
        except Exception as e:
            if "not supported" in str(e):
                raise ServiceValidationError(f"Command '{command}' is not supported by this inverter.")
            _LOGGER.error("Command %s failed: %s", command, e)
            raise HomeAssistantError(f"Command failed: {e}")
        return {"response": response}

    hass.services.async_register(
        DOMAIN,
        "send_command",
        handle_send_command,
        schema=SEND_COMMAND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Axpert Inverter from a config entry."""
    # Prioritize options over data
    device_path = entry.options.get(CONF_DEVICE_PATH, entry.data.get(CONF_DEVICE_PATH))
    
    # Entries created before the hidraw backend existed have no backend and keep using pyusb
    backend = entry.options.get(CONF_BACKEND, entry.data.get(CONF_BACKEND, BACKEND_USB))
    device_phys = entry.options.get(CONF_DEVICE_PHYS, entry.data.get(CONF_DEVICE_PHYS))

    inverter = AxpertInverter(device_path, backend=backend, device_phys=device_phys)
    coordinator = AxpertDataUpdateCoordinator(hass, inverter, entry)

    # Listen for options changes
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    # Fetch firmware version once at startup
    try:
        coordinator.firmware_version = await hass.async_add_executor_job(inverter.get_firmware_version)
    except Exception as e:
        _LOGGER.warning(f"Failed to fetch firmware version: {e}")
        coordinator.firmware_version = "Unknown"

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)
