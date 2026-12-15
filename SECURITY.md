# Security Policy

## Supported versions

Only the latest release of this integration receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private reporting instead:
<https://github.com/ArnyminerZ/ha-axpert-inverter/security/advisories/new>

Include the integration version, your Home Assistant version, and steps to reproduce. You can expect an
acknowledgement within a few days. Fixes are released as a new version and credited in the release notes
unless you prefer otherwise.

## Scope and threat model

This integration talks to an Axpert/Voltronic inverter over a local USB/HID link. It has no network
listener, no cloud component and stores no credentials. In scope:

- Anything that lets a Home Assistant user, or a crafted service call or config value, send commands the
  integration is not meant to send, or open files and devices other than the inverter.
- Setpoints that could drive the inverter or its battery outside safe limits.
- Accepting corrupted data from the inverter as valid.

Out of scope: vulnerabilities in Home Assistant itself, the inverter's firmware, or a host where an
attacker already has root.

## Built-in safeguards

- The device path must be `/dev/hidrawN`; nothing else is opened or written to.
- The `axpert_inverter.send_command` service only accepts read-only `Q...` queries. Settings are changed
  through the number and select entities.
- Battery voltage setpoints are limited to 0.8x-1.3x of the battery's rated voltage, and cut-off < float <= bulk is enforced.
- Responses that fail their CRC are discarded and retried, and setters require an exact `ACK`.

## Hardening advice for users

- Give Home Assistant access only to the inverter's hidraw node (a udev rule or a single device passthrough),
  not to all of `/dev` or a privileged container.
- Restrict who can call services and change entities in Home Assistant: changing battery settings is a
  real-world safety matter.
- Set battery parameters from your battery manufacturer's datasheet, not from defaults.
