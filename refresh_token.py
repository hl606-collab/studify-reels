"""Refresh the long-lived Instagram token (valid 60 days) before it expires.

Run weekly by .github/workflows/refresh-token.yml. Prints the new token to
stdout ONLY as a masked GitHub Actions output; the workflow stores it back
into the IG_ACCESS_TOKEN secret with the GH_PAT secret (if provided).
"""
import json
import os
import sys
import urllib.parse
import urllib.request

token = os.environ['IG_ACCESS_TOKEN']
if not token.startswith('IG'):
    # Facebook/통합 로그인(EAA) 토큰은 이 방식으로 갱신할 수 없음 — 대시보드에서 다시 발급
    print('Facebook-style (EAA) token: refresh_access_token does not apply, skipping.')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        f.write('changed=false\n')
    sys.exit(0)
q = urllib.parse.urlencode({'grant_type': 'ig_refresh_token', 'access_token': token})
try:
    with urllib.request.urlopen(f'https://graph.instagram.com/refresh_access_token?{q}', timeout=60) as r:
        data = json.load(r)
except urllib.error.HTTPError as e:
    sys.exit(f'Token refresh failed {e.code}: {e.read().decode(errors="replace")}')

new = data['access_token']
days = int(data.get('expires_in', 0)) // 86400
print(f'::add-mask::{new}')
print(f'Token refreshed, valid for about {days} days. Changed: {new != token}')
with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
    f.write(f'token={new}\nchanged={"true" if new != token else "false"}\n')
