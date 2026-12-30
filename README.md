# IDSJMK — Home Assistant custom integration (HACS)

A lightweight [Home Assistant](https://www.home-assistant.io/) custom integration that
shows the real-time delay of buses/trams of the **IDSJMK** (Brno public transport)
heading to a stop you choose. It polls the public API at
<https://www.idsjmk.cz/api/> directly from Home Assistant — **no Docker container,
no extra services** required.

It replaces manual `rest` sensors like:

```yaml
- platform: rest
  name: Bus 402 Delay
  resource: https://www.idsjmk.cz/api/traffic-state/line/402
  method: GET
  value_template: >
    {% set delay = namespace(value=0) %}
    {% for car in value_json.cars %}
      {% if car.finalStop.id == 293 %}
        {% set delay.value = car.delayInMins %}
      {% endif %}
    {% endfor %}
    {{ delay.value }}
  scan_interval: 60
```

## Installation (HACS)

1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/msuchy/ha-idsjmk` as an **Integration**.
3. Install **IDSJMK** and restart Home Assistant.

Manual installation: copy `custom_components/idsjmk/` into your
`config/custom_components/` directory and restart.

## Configuration

Fully UI-based (config flow) — no YAML needed:

1. **Settings → Devices & Services → Add Integration → IDSJMK**
2. Enter the **line number** (e.g. `402`) and the **bus stop ID** (e.g. `293`
   for *Brno, Nemocnice Bohunice*).
3. Repeat to watch more lines/stops — each combination creates its own sensor,
   e.g. `sensor.bus_402_delay`.

The line number is validated against the IDSJMK API when you add it.

## What you get

- Sensor `sensor.bus_<line>_delay` — delay in **minutes** of the first vehicle
  of the line heading to your stop (device class `duration`, unit `min`).
- Attributes: stop name, car number, last stop, number of vehicles heading to
  the stop, line average/median delay and line status color.
- Polling interval: **60 s** (same as the original REST sensors).
- If no vehicle is currently heading to the stop, the sensor state is `unknown`.

## API

Uses `GET https://www.idsjmk.cz/api/traffic-state/line/{line}` — see
<https://www.idsjmk.cz/api/>.
