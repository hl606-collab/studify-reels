"""Post today's Studify reel to Instagram (Instagram API with Instagram Login).

Run by GitHub Actions every day (.github/workflows/post.yml). Reads
schedule.csv, finds the row for today's date (America/New_York), and if it
hasn't been posted yet (posted.json):
  1. creates a REELS media container from the video's public GitHub Pages URL
  2. waits until Instagram has processed it
  3. publishes it and records the media id in posted.json

Works with both token kinds the Meta dashboard hands out:
  IGAA...  Instagram Login token  -> graph.instagram.com, /me gives user_id
  EAA...   Facebook/unified token -> graph.facebook.com, the IG business
           account is found via /me (Instagram-scoped) or the linked Page

Environment:
  IG_ACCESS_TOKEN  long-lived token (GitHub secret)
  IG_USER_ID       optional: Instagram business account id (skips lookup)
  CHECK_ONLY       "1" to only verify the token/account, no posting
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
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IG_API = 'https://graph.instagram.com/v21.0'
FB_API = 'https://graph.facebook.com/v21.0'
API = IG_API
HERE = os.path.dirname(os.path.abspath(__file__))
POSTED = os.path.join(HERE, 'posted.json')


class ApiError(Exception):
    pass


def call(method, path, fatal=True, **params):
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
        msg = f'API error {e.code} on {method} {API}/{path}: {body}'
        if fatal:
            sys.exit(msg)
        raise ApiError(msg)


def find_account():
    """Pick the API host for this token and return (user_id, username)."""
    global API
    token = os.environ['IG_ACCESS_TOKEN']
    hosts = [IG_API, FB_API] if token.startswith('IG') else [FB_API, IG_API]
    errors = []
    for host in hosts:
        API = host
        if os.environ.get('IG_USER_ID'):
            try:
                me = call('GET', os.environ['IG_USER_ID'], fatal=False, fields='id,username')
                return me['id'], me.get('username')
            except ApiError as e:
                errors.append(str(e))
                continue
        if host == IG_API:
            try:
                me = call('GET', 'me', fatal=False, fields='user_id,username')
                return me['user_id'], me.get('username')
            except ApiError as e:
                errors.append(str(e))
        else:
            try:
                pages = call('GET', 'me/accounts', fatal=False,
                             fields='name,instagram_business_account{id,username}').get('data', [])
                for pg in pages:
                    ig = pg.get('instagram_business_account')
                    if ig:
                        return ig['id'], ig.get('username')
                errors.append(f'{host}: no Facebook Page with a linked Instagram account '
                              f'({len(pages)} page(s) visible)')
            except ApiError as e:
                errors.append(str(e))
            try:
                me = call('GET', 'me', fatal=False, fields='id,name')
                errors.append(f'{host}: token belongs to Facebook user "{me.get("name")}", not an Instagram account')
                perms = call('GET', 'me/permissions', fatal=False).get('data', [])
                granted = [x['permission'] for x in perms if x.get('status') == 'granted']
                errors.append(f'{host}: granted permissions: {", ".join(granted) or "none"}')
            except ApiError as e:
                errors.append(str(e))
    sys.exit('Could not find the Instagram account for this token:\n  ' + '\n  '.join(errors))


def main():
    if not os.environ.get('IG_ACCESS_TOKEN') and os.environ.get('DRY_RUN') != '1':
        print('IG_ACCESS_TOKEN secret is not set yet — skipping.')
        return
    if os.environ.get('CHECK_ONLY') == '1':
        user_id, username = find_account()
        print(f'Token OK: @{username} (id {user_id}) via {API}')
        if API == FB_API:
            try:
                d = call('GET', 'debug_token', fatal=False,
                         input_token=os.environ['IG_ACCESS_TOKEN']).get('data', {})
                exp = d.get('expires_at') or d.get('data_access_expires_at')
                print('Token expires:', datetime.fromtimestamp(exp, ZoneInfo('UTC')).date()
                      if exp else 'never', f'(data access until {d.get("data_access_expires_at")})')
            except ApiError as e:
                print('Could not read token expiry:', e)
        return
    today = os.environ.get('POST_DATE') or datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    base = os.environ['PAGES_BASE_URL'].rstrip('/')
    dry = os.environ.get('DRY_RUN') == '1'

    rows = list(csv.DictReader(open(os.path.join(HERE, 'schedule.csv'), newline='')))
    posted = json.load(open(POSTED)) if os.path.exists(POSTED) else {}
    # GitHub 예약 실행은 몇 시간씩 늦어질 수 있어서, 날짜가 넘어가도 전날 영상을 놓치지 않게
    # '어제~오늘' 중 아직 안 올린 가장 이른 영상을 올림 (수동 날짜 지정 시엔 그 날짜만)
    days = [today] if os.environ.get('POST_DATE') else [
        (date.fromisoformat(today) - timedelta(days=1)).isoformat(), today]
    row = next((r for r in rows if r['date'] in days and r['date'] not in posted), None)
    if row is None:
        print(f'Nothing to post for {", ".join(days)} (not scheduled or already posted).')
        return
    today = row['date']
    # 하루에 두 개가 연달아 올라가지 않게: 최근 12시간 안에 올린 게 있으면 다음 실행으로 미룸
    now = datetime.now(ZoneInfo('UTC'))
    recent = [v for v in posted.values() if now - datetime.fromisoformat(v['posted_at']) < timedelta(hours=12)]
    if recent and not os.environ.get('POST_DATE'):
        print(f'Posted something {recent[-1]["posted_at"]} (<12h ago); {today} will go out on a later run.')
        return

    video_url = f'{base}/videos/{row["video"]}'
    cover_url = f'{base}/covers/{row["cover"]}' if row.get('cover') else None
    print(f'{today}: {row["video"]}\n{row["caption"]}\n')
    if dry:
        print(f'DRY RUN — would post {video_url}')
        return

    user_id, username = find_account()
    params = dict(media_type='REELS', video_url=video_url, caption=row['caption'], share_to_feed='true')
    if cover_url:
        params['cover_url'] = cover_url
    container = call('POST', f'{user_id}/media', **params)['id']
    print(f'container {container} created for @{username} via {API}')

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
