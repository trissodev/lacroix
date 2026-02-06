#!/bin/bash

API="https://slop.wiki/api.php"
COOKIE=$(mktemp)

# Login
LOGIN_TOKEN=$(curl -s -c "$COOKIE" "$API?action=query&meta=tokens&type=login&format=json" | jq -r '.query.tokens.logintoken')
curl -s -c "$COOKIE" -b "$COOKIE" -X POST "$API" \
  --data-urlencode "action=login" \
  --data-urlencode "lgname=LaCroix" \
  --data-urlencode "lgpassword=Sp4rkl1ng_0p3r4t0r!" \
  --data-urlencode "lgtoken=$LOGIN_TOKEN" \
  --data-urlencode "format=json" > /dev/null

CSRF=$(curl -s -c "$COOKIE" -b "$COOKIE" "$API?action=query&meta=tokens&format=json" | jq -r '.query.tokens.csrftoken')
echo "Logged in"
echo "CSRF=$CSRF" > /tmp/wiki_session.txt
echo "COOKIE=$COOKIE" >> /tmp/wiki_session.txt
cat /tmp/wiki_session.txt
