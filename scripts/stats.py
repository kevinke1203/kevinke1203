"""Update only the two numeric labels in the project card."""

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

REPO = 'kevinke1203/a-share-mcp'
ASSETS = Path(__file__).resolve().parents[1] / 'assets'


def update(svg, data):
    if data.get('full_name') != REPO:
        raise ValueError('Unexpected GitHub repository')
    for label, key in [('stars', 'stargazers_count'), ('forks', 'forks_count')]:
        value = data[key]
        if type(value) is not int or value < 0:
            raise ValueError(f'Invalid {key}')
        pattern = rf'(<text\s+id="{label}"[^>]*>)[0-9,]+(</text>)'
        svg, count = re.subn(pattern, rf'\g<1>{value:,}\g<2>', svg)
        if count != 1:
            raise ValueError(f'Expected one {label} label')
    ElementTree.fromstring(svg)
    return svg


def main():
    request = Request(f'https://api.github.com/repos/{REPO}',
                      headers={'Accept': 'application/vnd.github+json'})
    if os.getenv('GITHUB_TOKEN'):
        request.add_unredirected_header('Authorization', 'Bearer ' + os.environ['GITHUB_TOKEN'])
    try:
        with urlopen(request, timeout=30) as response:
            data = json.load(response)
    except HTTPError as err:
        if err.code in (403, 429) and not os.getenv('GITHUB_ACTIONS'):
            print('GitHub API unavailable or rate limited. Keeping existing counts.')
            return
        raise
    for name in ('project.svg', 'project-mobile.svg'):
        card = ASSETS / name
        original = card.read_text(encoding='utf-8')
        refreshed = update(original, data)
        if refreshed != original:
            card.write_bytes(refreshed.encode('utf-8'))


if __name__ == '__main__':
    main()
