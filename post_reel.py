"""Post today's Studify reel to Instagram (Instagram API with Instagram Login).

Run by GitHub Actions every day (.github/workflows/post.yml). Reads
schedule.csv, finds the row for today's date (America/New_York), and if it
hasn't been posted yet (posted.json):
  1. creates a REELS media container from the video's public GitHub Pages URL
  2. waits until Instagram has processed it
  3. publishes it and records the media id in posted.json

Environment:
  IG_ACCESS_TOKEN  long-lived Instagram user token (GitHub secret)
  PAGES_BASE_URL   e.g. https://hl606-collab.github.io/studify-reels
  POST_DATE        optional YYYY-MM-DD to post a specific day (manual runs)
  DRY_RUN          "1" to only print what would be posted
"""
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API = 'https://graph.instagram.com/v21.0'
HERE = os.path.dirname(os.path.abspath(__file__))
POSTED = os.path.join(HERE, 'posted.json')


def call(method, path, **params):
    params['access_token'] = os.environ['IG_ACCESS_TOKEN']
    data = urllib.parse.urlencode(params).encode()
    url = f'{API}/{path}'
    if method == 'GET':
        req = urllib.request.Request(f'{url}?{data.decode()}')
    else:
        req = urllib.request.Request(url, data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors='replace')
        # 토큰이 로그에 남지 않게 에러 본문만 출력
        sys.exit(f'Instagram API error {e.code} on {method} {path}: {body}')


def main():
    if not os.environ.get('IG_ACCESS_TOKEN') and os.environ.get('DRY_RUN') != '1':
        print('IG_ACCESS_TOKEN secret is not set yet — skipping.')
        return
    today = os.environ.get('POST_DATE') or datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    base = os.environ['PAGES_BASE_URL'].rstrip('/')
    dry = os.environ.get('DRY_RUN') == '1'

    rows = list(csv.DictReader(open(os.path.join(HERE, 'schedule.csv'), newline='')))
    row = next((r for r in rows if r['date'] == today), None)
    if row is None:
        print(f'No reel scheduled for {today}.')
        return
    posted = json.load(open(POSTED)) if os.path.exists(POSTED) else {}
    if today in posted:
        print(f'{today} already posted (media {posted[today]["media_id"]}).')
        return

    video_url = f'{base}/videos/{row["video"]}'
    cover_url = f'{base}/covers/{row["cover"]}' if row.get('cover') else None
    print(f'{today}: {row["video"]}\n{row["caption"]}\n')
    if dry:
        print(f'DRY RUN — would post {video_url}')
        return

    me = call('GET', 'me', fields='user_id,username')
    user_id = me['user_id']
    params = dict(media_type='REELS', video_url=video_url, caption=row['caption'], share_to_feed='true')
    if cover_url:
        params['cover_url'] = cover_url
    container = call('POST', f'{user_id}/media', **params)['id']
    print(f'container {container} created for @{me.get("username")}')

    for _ in range(60):  # 최대 10분
        status = call('GET', container, fields='status_code,status').get('status_code')
        if status == 'FINISHED':
            break
        if status in ('ERROR', 'EXPIRED'):
            sys.exit(f'Instagram could not process the video: {status}')
        time.sleep(10)
    else:
        sys.exit('Timed out waiting for Instagram to process the video.')

    media = call('POST', f'{user_id}/media_publish', creation_id=container)['id']
    posted[today] = {'media_id': media, 'video': row['video'], 'posted_at': datetime.now(ZoneInfo('UTC')).isoformat()}
    json.dump(posted, open(POSTED, 'w'), indent=2, sort_keys=True)
    print(f'Published reel {media}.')


if __name__ == '__main__':
    main()
