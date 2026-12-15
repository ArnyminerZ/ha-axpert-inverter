import logging

from homeassistant.components.number import NumberEntity, NumberDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfElectricCurrent, UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AxpertDataUpdateCoordinator
from .entity import AxpertEntity

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Axpert number entities."""
    coordinator: AxpertDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    
    entities = [
        AxpertMaxChargingCurrent(coordinator),
        AxpertMaxUtilityChargingCurrent(coordinator),
        AxpertBatteryCutoffVoltage(coordinator),
        AxpertBatteryBulkVoltage(coordinator),
        AxpertBatteryFloatVoltage(coordinator),
    ]
    async_add_entities(entities)

class AxpertNumberEntity(AxpertEntity, NumberEntity):
    """Base class for Axpert number entities."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator):
        super().__init__(coordinator)

    def _validate(self, value: float) -> None:
        """Raise ServiceValidationError if the value is unsafe. Overridden by voltage entities."""

    async def _async_set_value_generic(self, func, value):
        """Generic set value helper."""
        self._validate(value)
        success = await self.hass.async_add_executor_job(func, value)
        if not success:
            _LOGGER.warning(f"Failed to set value {value} for {self.entity_id} (NAK). Marking unavailable.")
            self._attr_available = False
            self.async_write_ha_state()
        else:
            # Invalidate cache and refresh data
            self.coordinator.rated_information = None
            await self.coordinator.async_request_refresh()

class AxpertVoltageNumber(AxpertNumberEntity):
    """Battery voltage setpoint, bounded by the battery's rated voltage and the other setpoints.

    The inverter would accept any value in its own range, so an out-of-range setpoint
    (e.g. 65 V on a 24 V bank) could overcharge the battery. Bounds are 0.8x-1.3x of the
    nominal battery voltage reported by QPIRI.
    """

    _attr_native_min_value = 10.0
    _attr_native_max_value = 65.0
    _attr_native_step = 0.1
    _LOW_FACTOR = 0.8
    _HIGH_FACTOR = 1.3

    def _nominal(self) -> float | None:
        return (self.coordinator.data or {}).get("battery_nominal_voltage")

    @property
    def native_min_value(self) -> float:
        nominal = self._nominal()
        return round(nominal * self._LOW_FACTOR, 1) if nominal else self._attr_native_min_value

    @property
    def native_max_value(self) -> float:
        nominal = self._nominal()
        return round(nominal * self._HIGH_FACTOR, 1) if nominal else self._attr_native_max_value

    def _validate(self, value: float) -> None:
        if not self.native_min_value <= value <= self.native_max_value:
            raise ServiceValidationError(
                f"{value} V is outside the allowed range {self.native_min_value}-{self.native_max_value} V "
                "for this battery"
            )
        data = self.coordinator.data or {}
        cutoff = value if self._key == "battery_cutoff_voltage" else data.get("battery_cutoff_voltage")
        bulk = value if self._key == "battery_bulk_voltage" else data.get("battery_bulk_voltage")
        flt = value if self._key == "battery_float_voltage" else data.get("battery_float_voltage")
        if None not in (cutoff, flt) and not cutoff < flt:
            raise ServiceValidationError("The cut-off voltage must be lower than the float voltage")
        if None not in (flt, bulk) and not flt <= bulk:
            raise ServiceValidationError("The float voltage must not be higher than the bulk voltage")


class AxpertMaxChargingCurrent(AxpertNumberEntity):
    """Entity for Max Charging Current."""
    
    _attr_translation_key = "max_charging_current"
    _attr_unique_id = "axpert_max_charging_current"
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_device_class = NumberDeviceClass.CURRENT
    _attr_native_min_value = 2
    _attr_native_max_value = 120
    _attr_native_step = 1 # Often 10A steps, but 1 is safe

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("max_charging_current")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_set_value_generic(
            self.coordinator.inverter.set_max_charging_current, int(value)
        )

class AxpertMaxUtilityChargingCurrent(AxpertNumberEntity):
    """Entity for Max Utility Charging Current."""
    
    _attr_translation_key = "max_utility_charging_current"
    _attr_unique_id = "axpert_max_utility_charging_current"
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_device_class = NumberDeviceClass.CURRENT
    _attr_native_min_value = 2
    _attr_native_max_value = 120
    _attr_native_step = 1

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("max_ac_charging_current")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_set_value_generic(
            self.coordinator.inverter.set_max_utility_charging_current, int(value)
        )

class AxpertBatteryCutoffVoltage(AxpertVoltageNumber):
    """Entity for Battery Cut-off Voltage."""
    
    _attr_translation_key = "battery_cutoff_voltage"
    _attr_unique_id = "axpert_battery_cutoff_voltage"
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_device_class = NumberDeviceClass.VOLTAGE
    _key = "battery_cutoff_voltage"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("battery_cutoff_voltage")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_set_value_generic(
            self.coordinator.inverter.set_battery_cutoff_voltage, float(value)
        )

class AxpertBatteryBulkVoltage(AxpertVoltageNumber):
    """Entity for Battery Bulk (C.V.) Voltage."""
    
    _attr_translation_key = "battery_bulk_voltage"
    _attr_unique_id = "axpert_battery_bulk_voltage"
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_device_class = NumberDeviceClass.VOLTAGE
    _key = "battery_bulk_voltage"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("battery_bulk_voltage")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_set_value_generic(
            self.coordinator.inverter.set_battery_bulk_voltage, float(value)
        )

class AxpertBatteryFloatVoltage(AxpertVoltageNumber):
    """Entity for Battery Float Voltage."""
    
    _attr_translation_key = "battery_float_voltage"
    _attr_unique_id = "axpert_battery_float_voltage"
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_device_class = NumberDeviceClass.VOLTAGE
    _key = "battery_float_voltage"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("battery_float_voltage")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_set_value_generic(
            self.coordinator.inverter.set_battery_float_voltage, float(value)
        )
