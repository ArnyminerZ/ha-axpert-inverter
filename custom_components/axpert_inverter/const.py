"""Constants for the Axpert Inverter integration."""

DOMAIN = "axpert_inverter"

# Configuration
CONF_DEVICE_PATH = "device_path"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_BACKEND = "backend"
CONF_DEVICE_PHYS = "device_phys"

# Transports. "usb" (pyusb) is the legacy backend, kept as a fallback during the beta.
BACKEND_HIDRAW = "hidraw"
BACKEND_USB = "usb"
DEFAULT_DEVICE_PATH = "/dev/hidraw0"

# Default poll interval (seconds)
DEFAULT_SCAN_INTERVAL = 5

# Commands
CMD_QPIGS = "QPIGS"
CMD_QPIGS2 = "QPIGS2"  # Second MPPT tracker (dual-MPPT models only)
CMD_QMOD = "QMOD"
CMD_QID = "QID"
CMD_PGR00 = "PGR00"  # Appliance range (Generator)
CMD_PGR01 = "PGR01"  # UPS range (Grid)

# Device Info
MANUFACTURER = "Voltronic/Axpert"
MODEL = "Axpert Inverter"
