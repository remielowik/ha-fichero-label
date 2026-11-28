# Fichero Label Printer

Opens a **Labels** panel in the Home Assistant sidebar: type text, check the
preview, press **Print** (or Enter). The text is made as large as the label
allows, wrapped over up to 4 lines when that makes it bigger, and centred.
Shift+Enter forces a line break.

**Layouts**

- *Centered*: one text, as large as fits.
- *1 corner*: a small text in the top-left corner (e.g. "Freezer") plus the
  main text centred. Use − / + to change the corner text size; the main text
  shrinks or moves down to stay clear of it.
- *2 corners*: the same, with a second small text in the top-right corner
  (e.g. a date). Both corner texts share one size and shrink together if they
  would not fit side by side.
- *Bulk*: many labels at once. Type one label per line as
  `main text | top left | top right`; the corner parts are optional
  (`Soup`, `Soup|Freezer` and `Soup||28-11` all work). Use `\|` for a `|` inside
  a text. Every line gets its own preview with a **Print** button, and
  **Print all** prints them one after another (max 50 lines). If the printer
  drops out halfway, the failed label is marked and the button turns into
  **Print remaining**, which continues where it stopped. Font and corner text
  size apply to all labels.

**Font**: pick one of the bundled heavy typefaces (DejaVu Sans Bold, DejaVu
Sans Condensed Bold, Roboto Black, Lato Black, Open Sans ExtraBold, Montserrat
ExtraBold, Liberation Sans Bold). The printer only prints black or white dots,
so text is rendered at the printer's own resolution with the font's hinting
and turned into solid black and white; heavy weights hold up best.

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

The JSON body may also contain `"corner": "Freezer"` (top left) and
`"corner_right": "2026-11-28"` (top right), max 40 characters each,
`"corner_size": 20` (8–60 dots) and `"font"`: one of `dejavu`,
`dejavu-condensed`, `roboto`, `lato`, `opensans`, `montserrat`, `liberation`.

Protocol from [0xMH/fichero-printer](https://github.com/0xMH/fichero-printer) (MIT).
