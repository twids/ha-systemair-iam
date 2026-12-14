# Systemair SAVE IAM Local

[![Tests](https://github.com/twids/ha-systemair-iam/actions/workflows/test.yml/badge.svg)](https://github.com/twids/ha-systemair-iam/actions/workflows/test.yml) · [På svenska](README.sv.md)

Control a Systemair SAVE ventilation unit from Home Assistant over the local HTTP interface of its Internet Access Module (IAM). Choose Low, Normal or High in manual mode, start a timed Refresh cycle or return to manual operation early.

This is an independent custom integration. It requires no cloud account, separate server, shell commands or YAML configuration. The user interface is available in English and Swedish.

## Compatibility

- Home Assistant **2026.10.4 or newer**. The Linux tests use 2026.10.4.
- A SAVE IAM with the local `mread` and `mwrite` interface and the [register mapping below](#protocol). Firmware and register maps vary. A successful setup verifies the read path only.
- Home Assistant must be able to reach the IAM directly over HTTP on port 80. Use a private IPv4 address or a unique local IPv6 address. A DHCP reservation is recommended.

**Keep the IAM on a trusted network.** Its local interface uses unencrypted HTTP. Do not expose it to the internet. Anyone permitted to use these controls in Home Assistant can change ventilation. Review automations and other controllers before use.

## Install

### HACS custom repository

1. Open HACS, then the menu in the top right and **Custom repositories**.
2. Enter `https://github.com/twids/ha-systemair-iam` and choose **Integration** as the type.
3. Add the repository, open **Systemair SAVE IAM Local** in HACS and download it.
4. Restart Home Assistant, then follow [Set up](#set-up).

See the [HACS custom repository guide](https://www.hacs.xyz/docs/faq/custom_repositories/). This project is distributed as a custom repository.

### Manual installation

1. Download the [source archive](https://github.com/twids/ha-systemair-iam/archive/refs/heads/main.zip) and extract it.
2. Copy the entire `custom_components/systemair_iam_local` folder into `custom_components` in your Home Assistant configuration directory. The manifest should be at `custom_components/systemair_iam_local/manifest.json`.
3. Restart Home Assistant.

## Set up

Open **Settings → Devices & services → Add integration**. Search for **Systemair SAVE IAM Local** and enter the IAM's IP address without a URL scheme, port or path. Setup and polling only read the device. Configure each unit once. Use **Reconfigure** on the integration entry to change its IP address while keeping the same entities.

### Entities

| Entity | What it does |
| --- | --- |
| Operating mode | Reports the active user mode, including external overrides. |
| Manual fan speed | Select `low`, `normal` or `high` when the unit is already running at a supported manual speed. |
| Start refresh | Starts the unit's own timed cycle from manual mode when the return mode is manual. |
| End refresh | Ends an active Refresh cycle early when the unit can return to a supported manual speed. |
| Refresh duration | Shows the configured duration in minutes. This setting stays on the unit. |
| Refresh time remaining | Shows the last reported seconds remaining during Refresh and zero in other modes. |
| Return to manual mode | A read-only binary sensor. On means the unit is configured to return to manual mode. |

The integration reads all seven entities together every 30 seconds. The remaining time changes at this interval. In automations, use the actual entity IDs assigned by Home Assistant and the untranslated option keys above. Standard actions are `select.select_option` and `button.press`.

### Control limits

- All controls are unavailable when the unit is offline or the manual speed is stopped or unsupported. The integration never requests Auto or Off, changes a timer, or takes over an external mode.
- Before a command, the integration checks the current state again. It skips an already selected speed and sends at most one write. It confirms the result by reading the device after delays of 1, 2 and 3 seconds, stopping on success.
- A lost acknowledgement can mean that the unit accepted the command. If confirmation fails, check the device or wait for the next poll before deciding whether to try again. Avoid automatic retries.
- Commands are serialized per configured unit. Other controllers can still change its state. End refresh applies to any eligible Refresh cycle, including one started at the wall panel.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Integration missing after restart | Check the folder depth and the Home Assistant logs for `systemair_iam_local`. |
| Cannot read status | Confirm the private IP address, port 80 connectivity from Home Assistant and firmware support for local IAM access. Cloud access alone is insufficient. |
| Sensors work but controls are unavailable | Check operating mode, manual speed and the return setting. For example, during Refresh only End refresh may be available. |
| Address already configured | Open the existing entry and use Reconfigure if the unit has moved. |

To remove it, delete the integration entry in Home Assistant and then remove the downloaded integration via HACS or its component folder. Restart Home Assistant. Removing the integration sends no command to the unit.

## Protocol

IAM indexes are one lower than the register numbers in the [Systemair SAVE Modbus variable list, revision 36](https://shop.systemair.com/upload/assets/SAVE_MODBUS_VARIABLE_LIST_20210301_REV36.PDF?a94f4fe0=#page=6). See also the [community IAM client](https://github.com/tesharp/systemair/blob/main/custom_components/systemair/api.py) for the HTTP addressing convention.

| IAM index | Purpose | Access here |
| --- | --- | --- |
| 1160 | Active mode, including 1 for manual and 3 for Refresh | Read |
| 1130 | Manual speed, 2 through 4 | Read and set |
| 1103 | Refresh duration, 1 through 240 minutes | Read |
| 1163 | Return mode, 1 for manual | Read |
| 1110 | Remaining seconds, low word, sufficient for a full Refresh cycle | Read |
| 1161 | Mode request, 4 for Refresh and 2 for manual | Write only under the conditions above |

## Development

The protocol tests run without Home Assistant on Python 3.12 or newer.

```sh
python -m unittest discover -s tests -p test_client.py
```

For the full suite, use Linux and an isolated Python 3.14 environment (3.14.2 or newer in that series).

```sh
python -m pip install -r requirements-test.txt
ruff check .
ruff format --check .
python -m pytest -q
```

Tests use synthetic data and mocked communication. They do not prove that a particular firmware accepts a write. When reporting an issue, remove addresses, device identifiers, credentials and other installation details from logs.
