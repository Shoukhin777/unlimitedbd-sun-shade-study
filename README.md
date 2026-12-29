# Sun and Shade Study

Sun position, building shadows, direct sun on windows and overhang depth for a small building, from one simple file.

**Created and owned by Shoukhin.** Python 3.10 or later, standard library only.

![Shadows of two houses in Dhaka on the shortest day](docs/shadows.svg)

Four questions about sun, answered from one small file:

| Command | Answer |
| --- | --- |
| `python tool.py day example.json 2026-06-21` | When does the sun rise and set, and where is it each hour? |
| `python tool.py windows example.json --year 2026` | How many hours of direct sun does each window get, month by month? |
| `python tool.py shadows example.json 2026-12-21 -o shadows.svg` | Where do the shadows fall? |
| `python tool.py overhang example.json 2026-04-15 14:00` | How deep must an overhang be to shade each window at that moment? |

## The file

See [example.json](example.json). Lengths are in metres.

- `north`: the compass bearing that points up the plan. 0 means that up is north.
- `buildings`: the corners on the ground, and the height. Include the neighbors, since they cast the shadows.
- `windows`: the middle of the window on the wall (`x`, `y`), the bearing it faces (180 is south), sill, width and height. `overhang` is optional.

## Accuracy

The sun position uses the NOAA solar calculator equations. Compared with pvlib (NREL SPA) at 3000 random times and places from 2000 to 2050, the largest difference was 0.015 degrees in height and 0.05 degrees in bearing. Times are standard time; add an hour yourself where daylight saving applies.

## Limits

Buildings are upright blocks on flat ground. Trees, hills, clouds and sky light are left out, so "direct sun" means a clear day. An overhang is treated as wider than its window.

## Tests

    python -m unittest -v

The tests run on Linux and Windows with Python 3.10 and 3.13.

## License

MIT
