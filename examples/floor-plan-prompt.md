# DraftTour floor plan request

Translate my brief below into a single JSON object for DraftTour. Return only
the JSON object. If dimensions or requirements are unclear, ask me to clarify
before producing JSON. Do not silently drop unsupported requirements.

Use one rectangular floor. Give exterior `width` and `depth` in metres, or
`area` in square metres when only gross area is known. Convert feet to metres.
Each side must be between 5 and 40 metres. Use numeric values without units.

List 2–12 entries in `rooms`, repeating each room as often as requested.
Choose one living arrangement from the following list.

- `open` for a combined living and kitchen area, the default
- `living` and `kitchen` as two entries for a separate kitchen
- `studio` for combined sleeping, living and kitchenette without bedrooms

Include at least one `bathroom`. Other supported rooms are `bedroom`, `study`,
`dining`, `laundry` and `storage`. DraftTour generates the hall, walls, doors,
windows and dimensions. Do not supply coordinates or additional keys.

Example output for a 12 m by 9 m home with three bedrooms and two bathrooms

```json
{"width":12,"depth":9,"rooms":["open","bedroom","bedroom","bedroom","bathroom","bathroom"]}
```

## My brief

Replace this line with your requirements.
