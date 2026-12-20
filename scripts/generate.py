"""Build a standalone SVG from the public GitHub contribution graph."""

import argparse
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from xml.etree import ElementTree


SOURCE = 'https://github.com/users/kevinke1203/contributions'
COLORS = ['#23262a', '#765728', '#aa7b32', '#dda74c', '#ffe093']
STEP = 0.115  # seconds per cell


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag != 'td' or 'data-date' not in attrs:
            return
        day = date.fromisoformat(attrs['data-date'])
        level = int(attrs['data-level'])
        if day in self.days or level not in range(5):
            raise ValueError('Unexpected calendar cell')
        self.days[day] = level


def get_calendar():
    request = Request(SOURCE, headers={'User-Agent': 'kevinke1203-profile/1.0'})
    with urlopen(request, timeout=30) as response:
        if response.status != 200 or response.url != SOURCE:
            raise ValueError('Unexpected GitHub response')
        calendar = Calendar()
        calendar.feed(response.read(2_000_000).decode('utf-8'))
        calendar.close()
    days = sorted(calendar.days)
    if not 365 <= len(days) <= 371 or (days[-1] - days[0]).days + 1 != len(days):
        raise ValueError('Incomplete contribution graph')
    if abs((datetime.now(timezone.utc).date() - days[-1]).days) > 2:
        raise ValueError('Outdated contribution graph')
    return calendar.days


def snake_path(cells):
    """Wind across the weeks, visiting every lit cell, then return via Sunday."""
    last, weekday = max(cells)
    end = last if weekday > 0 else last - 1
    stops = sorted({0, end, *range(4, end - 1, 4),
                    *(x for (x, y), level in cells.items() if level and y)})
    # Alternate between upper and lower turns. Extend the turns as needed
    # to reach the first and last active weekday in each column.
    levels = [5, 2, 6, 1, 4, 1, 5, 2, 6, 2, 4, 1]
    rows = [0] + [levels[i % len(levels)] for i in range(len(stops) - 1)] + [0]
    if weekday > 0:
        rows[-2] = min(rows[-2], weekday)
    for i, x in enumerate(stops):
        for y in range(1, 7):
            if cells.get((x, y)):
                lo, hi = (i, i + 1) if i % 2 == 0 else (i + 1, i)
                rows[lo] = min(rows[lo], y)
                rows[hi] = max(rows[hi], y)

    path = []
    for i, x in enumerate(stops):
        a, b = rows[i:i + 2]
        path.extend((x, y) for y in range(a, b, 1 if a < b else -1))
        if x < end:
            path.extend((col, b) for col in range(x, stops[i + 1]))
    # On a partial final week the head may have to turn back up in place.
    path.extend((end, y) for y in range(rows[-1], 0, -1))
    if end < last and cells[last, 0]:
        path.extend([(end, 0), (last, 0)])
    path.extend((x, 0) for x in range(end, 0, -1))
    return path


def render(days):
    first, last = min(days), max(days)
    offset = (first.weekday() + 1) % 7
    cells = {divmod((d - first).days + offset, 7): level
             for d, level in sorted(days.items())}
    path = snake_path(cells)
    width = max(x for x, _ in cells)

    def point(x, y):
        return round(48 + 1004 * x / width, 2), round(83 + 19.3 * y, 2)

    count = len(path)
    duration = count * STEP
    frames = []
    for i, cell in enumerate(path + path[:1]):
        x, y = point(*cell)
        frames.append(f'{100*i/count:.5f}%{{transform:translate({x}px,{y}px)}}')

    svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="236" viewBox="0 0 1100 236" role="img" aria-labelledby="title">
<title id="title">kevinke1203 · GitHub contributions · {first} – {last}</title>
<defs>
  <radialGradient id="glow"><stop stop-color="#ffcc58" stop-opacity=".68"/><stop offset="1" stop-color="#ffb33d" stop-opacity="0"/></radialGradient>
  <linearGradient id="gold" x2=".2" y2="1"><stop stop-color="#fff7d3"/><stop offset="1" stop-color="#ffca56"/></linearGradient>
</defs>
<style>
@keyframes travel {{ {''.join(frames)} }}
@keyframes eat {{ 0%,100% {{opacity:1}} .55%,8% {{opacity:.05}} 13% {{opacity:1}} }}
@media (prefers-reduced-motion:no-preference) {{
  .segment {{ animation:travel {duration:.3f}s linear infinite }}
  .lit {{ animation:eat {duration:.3f}s linear infinite }}
}}
@media (prefers-reduced-motion:reduce) {{ #snake {{display:none}} }}
</style>
<rect x="1" y="1" width="1098" height="234" rx="20" fill="#0c0e11" stroke="#373128" stroke-width="2"/>
<path d="M42 29l10 9-10 9m14 0h13" fill="none" stroke="#f0c46c" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
<g font-family="SFMono-Regular,Consolas,'Liberation Mono',monospace">
  <text x="88" y="46" font-size="23" font-weight="bold" letter-spacing="2.5" fill="#f6f1e6">CONTRIBUTIONS</text>
  <text x="1060" y="45" text-anchor="end" font-size="19" letter-spacing=".8" fill="#e1be7c">{first:%Y.%m.%d} – {last:%Y.%m.%d}</text>
</g>
<g fill="{COLORS[0]}">''']

    # A negative delay starts the loop with the full snake already on screen.
    start = next(i for i, (x, y) in enumerate(path) if x == width - 5)
    for cell in cells:
        x, y = point(*cell)
        svg.append(f'<rect x="{x-7.5:.2f}" y="{y-7.5:.2f}" width="15" height="15" rx="3.6"/>')
    svg.append('</g>')
    for cell, level in cells.items():
        if level:
            x, y = point(*cell)
            delay = (start - path.index(cell)) % count * STEP
            svg.append(f'<rect class="lit" style="animation-delay:-{delay:.3f}s" x="{x-7.5:.2f}" y="{y-7.5:.2f}" width="15" height="15" rx="3.6" fill="{COLORS[level]}"/>')

    svg.append('<g id="snake">')
    for i in range(19, -1, -1):
        x, y = point(*path[start - i])
        delay = (start - i) * STEP
        svg.append(f'<g class="segment" transform="translate({x} {y})" style="animation-delay:-{delay:.3f}s">')
        if i:
            r = 8.3 - i * .23
            opacity = (1 - i / 21) ** .82
            svg.append(f'<rect x="{-r:.2f}" y="{-r:.2f}" width="{2*r:.2f}" height="{2*r:.2f}" rx="3.5" fill="#ffc454" opacity="{opacity:.2f}"/>')
        else:
            svg.append('''<circle r="40" fill="url(#glow)"/>
<rect x="-9" y="-9" width="18" height="18" rx="5.5" fill="url(#gold)" stroke="#fff3ba"/>
<path d="M-3.5 -2v3m7-3v3" stroke="#291a0b" stroke-width="2.6" stroke-linecap="round"/>''')
        svg.append('</g>')
    svg.append('</g></svg>')
    return '\n'.join(svg) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    data = render(get_calendar()).encode('utf-8')
    ElementTree.fromstring(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        stream.write(data)
    Path(stream.name).replace(output)


if __name__ == '__main__':
    main()
