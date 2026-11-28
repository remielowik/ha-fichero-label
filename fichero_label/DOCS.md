# Fichero Label Printer

Opens a **Labels** panel in the Home Assistant sidebar: type text, check the
preview, press **Print** (or Enter). The text is made as large as the label
allows, wrapped over up to 4 lines when that makes it bigger, and centred.
Shift+Enter forces a line break.

**Layouts**

- *Centered*: one text, as large as fits.
- *Corner + centered*: a small text in the top-left corner (e.g. a date or
  "Freezer") plus the main text centred. Use − / + to change the corner text
  size; the main text shrinks or moves down to stay clear of it.

**Smooth edges**: the printer only prints black or white dots, no grey. With
this on, letters are drawn antialiased and the soft edges are dithered, which
looks smoother from a normal distance; off gives crisp solid edges.

## Options

| Option | Default | Meaning |
|---|---|---|
| `address` | empty | Bluetooth MAC of the printer. Empty = use the first device named `FICHERO…` / `D11s…` |
| `label_length_mm` | 30 | Length of one label (the long side) |
| `density` | 2 | 0 light, 1 medium, 2 dark |
| `margin_mm` | 1 | White border kept around the text |
| `flip` | false | Turn the print 180° if text comes out upside down |

The printer needs Bluetooth on the Home Assistant host itself (built-in or USB
dongle). ESPHome Bluetooth proxies are not used.

## Printing from automations

Add to `configuration.yaml`:

```yaml
rest_command:
  print_label:
    url: http://001a1c9c-fichero-label:8099/api/print  # hostname from the add-on Info page
    method: POST
    content_type: application/json
    payload: '{"text": {{ text | tojson }}}'
```

Then call the `rest_command.print_label` action with `text: "Soup 2026-11-28"`.

The JSON body may also contain `"corner": "Freezer"`, `"corner_size": 20`
(8–60 dots) and `"smooth": false`.

Protocol from [0xMH/fichero-printer](https://github.com/0xMH/fichero-printer) (MIT).
