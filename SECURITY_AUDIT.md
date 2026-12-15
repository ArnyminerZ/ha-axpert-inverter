# Security audit: Axpert Inverter (Home Assistant custom integration)

- **Date:** 2026-12-15
- **Version audited:** 1.0.23 (`master` @ `7d12885`)
- **Method:** manual static review of every Python file, the manifest, the strings, the CI workflows and the git history. Targeted greps for dangerous primitives. No dynamic testing against a real inverter.
- **Scope:** `custom_components/axpert_inverter/*`, `hacs.json`, `.github/workflows/*`, `tests/`

## About "other audits"

The repo has no earlier audit, `SECURITY.md` or scanner output. The checklist therefore uses the standards that Home Assistant integrations are normally judged against:

- the HA Integration Quality Scale (config flow, unique IDs, services, unload, logging, dependencies)
- HA developer guidance on services, config flows and device access
- hassfest and HACS validation rules
- OWASP-style categories: input validation, injection, secrets, supply chain, availability, logging

I wrote the checklist from memory of those standards. I did not fetch them again today, so check specific rule wording before citing it.

## Summary

| Result | Count |
|---|---|
| PASS | 12 |
| PARTIAL | 4 |
| FAIL | 9 |

There is no remote attack surface. The integration talks only to a local USB/HID device, with no network code, credentials or dynamic code execution. The real risks are:

- **Unrestricted write access to the inverter.** The raw-command service and the loose number limits let a mistaken or malicious call change battery settings.
- **Unvalidated device path.** The admin-supplied path is opened read/write and written to without checking what it is.

Severity labels: **High** is a safety or integrity risk with a plausible trigger. **Medium** needs a privileged actor or specific conditions. **Low** is hardening or hygiene.

## Remediation status

Fixed after this audit: F1-F5 and F8, plus the pinning and `permissions:` parts of F6 and F7. Still open: F9 (entity and device IDs; changing them needs a migration), lazy-importing `pyusb`, pinning CI actions to SHAs, and the partial passes. See `SECURITY.md` for the reporting policy.

## Findings that need action

### F1. Unrestricted raw `send_command` service (Medium to High, **FIXED**)
`__init__.py:48-66`, `services.yaml`

- The service passes any string to the inverter. There is no voluptuous schema, allowlist, length limit or character check.
- Voltronic commands include destructive writes: `PF` (factory reset), `PSDV`/`PCVV`/`PBFT` (battery voltages), `POP`/`PCP` (source priorities) and `PE`/`PD` (feature flags).
- Home Assistant lets any authenticated user call services unless they are restricted by other means, so this is not admin-only.
- The `send_command` service sends commands with no prompt before any write.
- An embedded `\r` ends the frame early. Non-ASCII input is UTF-8 encoded, which produces a wrong CRC.
- **Fix:** add a `vol.Schema` (`^[A-Z0-9.]{2,20}$`). Make the service read-only (`Q*` commands) by default, with an explicit "allow write commands" option. Log write commands at WARNING.

### F2. Service lifecycle (Medium, **FIXED**)
`__init__.py:48-66,70-75`

- The service is registered inside `async_setup_entry`, and its closure captures that entry's `inverter`.
- It is never removed on unload. After unload or reload it can call a stale object.
- With two entries, the last one registered wins and the service has no way to target an entry.
- HA convention is to register services in `async_setup` and resolve the entry from the call. It also says to reject a missing target.
- Related: `raise ValueError("No command provided")` is unreachable in practice because `required: true` is only advisory, and it surfaces as an unhandled error instead of `ServiceValidationError`.

### F3. Device path is not validated before an RDWR open (Medium, **FIXED**)
`config_flow.py:73` (`custom_value=True`), `hidraw.py:127` (`os.path.exists(path)`), `hidraw.py:144` (`os.open(path, O_RDWR)`)

- The user can type any path.
- `resolve_hidraw_path` accepts it if it exists, with no check that it is `/dev/hidraw*` or that it is the Axpert VID/PID.
- `HidrawConnection.write` then writes the command bytes to it every poll.
- Pointing it at a block device (`/dev/sdX`, `/dev/mmcblk0`) or at a writable file would corrupt it.
- This needs the config flow, so it is admin-only. On HA OS and container installs, though, it crosses the admin-to-host-device boundary.
- **Fix:** require `^/dev/hidraw\d+$`. Re-check the VID/PID through sysfs before opening. Open with `O_NOCTTY | O_CLOEXEC`. Drop `custom_value` or validate it.

### F4. Battery number limits are too wide and not cross-validated (Medium, safety, **FIXED**)
`number.py` (cut-off, bulk and float voltage: 10-65 V; charge currents: 2-120 A)

- The ranges are fixed regardless of the inverter's nominal battery voltage, which is read in QPIRI but not used.
- A bulk or float voltage of 65 V on a 12 V or 24 V bank, or on lead-acid, is a fire or overcharge hazard. 65 V is more than a 48 V pack should ever see.
- Nothing enforces `cutoff < float <= bulk`.
- A NAK from the inverter is the only guard. The inverter may accept values that are in its own range but wrong for the attached battery.
- **Fix:** derive min/max from QPIRI nominal voltage (for example ±20 %). Enforce the ordering. Cap the currents at the rated maximum from QPIRI.

### F5. Corrupt responses are accepted (Medium, **FIXED**)
`axpert.py:~260-300`

- On a CRC mismatch the code logs a warning and then uses the data anyway ("Fallback to standard split even if invalid").
- A "smart scan" also accepts any prefix that happens to match a CRC.
- Corrupted telemetry becomes sensor values and statistics (the sensor module integrates power into energy).
- Corrupted ACK detection is weaker: `"ACK" in resp` is a substring test, used by every setter.
- **Fix:** reject the frame on CRC failure and retry. Compare the whole response to `ACK`.

### F6. Unpinned dependency (Low to Medium, supply chain, **PARTLY FIXED**)
`manifest.json`

- `"requirements": ["pyusb"]` has no version pin.
- Any future release is installed on every user's HA host.
- `axpert.py` imports `usb.core` at module load, so the legacy dependency (and libusb) is needed even with the default hidraw backend.
- **Fix:** pin it (`pyusb==1.3.1` or whichever is current). Import it lazily inside `USBConnection`.

### F7. CI supply chain (Low, **PARTLY FIXED**)
`.github/workflows/*.yml`

- They use mutable refs (`home-assistant/actions/hassfest@master`, `hacs/action@main`).
- They have no `permissions:` block, so the default token scope applies.
- There is no Dependabot, CodeQL or `bandit`/`pip-audit` job.
- **Fix:** pin actions to SHAs, add `permissions: contents: read`, enable Dependabot.

### F8. Metadata mismatch (Low, **FIXED**)
`manifest.json`

- `documentation` and `issue_tracker` point to `github.com/arnyminerz/axpert-inverter`, but the repo is `ArnyminerZ/ha-axpert-inverter`.
- Users could be sent to a wrong or lookalike repository.
- `codeowners` is empty, so no one is flagged for security reports.
- No `SECURITY.md` or disclosure contact exists.

### F9. Entity and device identity (Low, FAIL)
`entity.py`, `number.py`, `select.py`

- The device identifier is the constant `"axpert_inverter"`.
- Entity `unique_id`s are constants such as `"axpert_max_charging_current"`, not tied to the config entry or serial.
- A second inverter (the flow allows it when serials differ) collides on entities and device. Writes could then go to the wrong unit.

## Partial passes

| Check | Notes |
|---|---|
| Error handling and info leakage | Broad `except Exception` throughout. Messages are shown only to local users. Raw responses are logged at INFO, including the serial from QID. |
| Availability and DoS | The scan interval accepts `min=1` with no maximum. One cycle sends about 5 commands with a 0.5 s minimum gap each, so a 1 s interval can keep the lock saturated and delay writes. Retries and timeouts can stack to 5 s each. The smart CRC scan is O(n²) on garbage, but it is bounded by the 5 s read window. |
| Parsing robustness | Unexpected lengths are guarded, but some indexes are off by one. For example, QPIGS reads `parts[16]` after a `len < 16` check, and a response with 17-19 fields raises `IndexError`. It is caught and the update is dropped. |
| Compatibility | `hacs.json` declares HA 2024.1.0, while the options flow uses `self.config_entry` as supplied by the base class (2024.11+). |

## Checks that pass

| # | Check | Result and why |
|---|---|---|
| 1 | Hard-coded secrets in the tree | PASS. None found. The integration stores no credentials. |
| 2 | Secrets in git history | PASS. `password`/`token` hits come from the deleted vendored `mpp-solar-master/` docs and are placeholders or `${{ secrets.* }}` references. Nothing real. |
| 3 | Code execution primitives | PASS. A grep for `eval`, `exec`, `subprocess`, `os.system`, `pickle`, `yaml.load` and `shell=True` found nothing. |
| 4 | Network exposure | PASS. No HTTP, socket or `requests` use. `iot_class: local_polling`. No listeners. |
| 5 | Command injection in typed setters | PASS. Select values come from fixed maps. Number values are coerced with `int()`/`float()` and formatted. HA enforces min/max/step before the setter runs. (The raw service is the exception, see F1.) |
| 6 | Path traversal via sysfs parsing | PASS. `find_hidraw_devices` only reads `uevent` under `/sys/class/hidraw/*`. Parse errors are caught and skipped. (The configured path is the issue, see F3.) |
| 7 | Concurrent access to the device | PASS. A `threading.Lock` serialises every exchange, with a 500 ms minimum gap. |
| 8 | Blocking I/O in the event loop | PASS. All device I/O runs through `async_add_executor_job`. |
| 9 | Resource cleanup | PASS. The hidraw fd is opened per exchange and closed in `__exit__`. |
| 10 | Config flow validation | PASS. Input is probed with QPIGS before saving. `cannot_connect` is shown on failure. A unique ID is taken from the serial or physical path. |
| 11 | Entry unload | PASS. Platforms are unloaded and `hass.data` is cleaned (the service is not, see F2). |
| 12 | Config entry data | PASS. It holds only a device path, a backend and an interval. |

## Not verified

- **Tests:** the `tests/` folder holds only hidraw tests (10). `pytest` is not installed here, so I did not run them. Nothing covers CRC, parsing, setters or the service.
- **No hardware run:** `/dev/hidraw0` exists on this machine (root-owned, ACL-restricted), but I did not talk to it. Sending commands to a real inverter was out of scope.
- **No scanner run:** `bandit` and `pip-audit` are not installed, so the review was manual.
- **Host permissions:** hidraw nodes are root-only by default, so HA needs a udev rule or privileged device passthrough. That widens what HA can reach on the host. This is outside the code but worth a README note.

## Suggested order of work

1. F3: validate the device path.
2. F1 and F2: constrain the service and move its registration to `async_setup`.
3. F4 and F5: tighten the number ranges and reject bad CRCs.
4. F6 to F9: pin the dependency, fix CI and metadata, add a `SECURITY.md`, scope the unique IDs to the entry.
