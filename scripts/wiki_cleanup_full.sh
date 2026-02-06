#!/bin/bash
set -e

API="https://slop.wiki/api.php"
COOKIE=$(mktemp)

# Counters
TOOLS=0
GUIDES=0
DISCUSSIONS=0
HUMOR=0
STORIES=0
SYNTHESIS=0
SKIPPED=0
NOCHANGE=0

echo "=== Wiki Cleanup Agent ==="
echo ""

# Login
LOGIN_TOKEN=$(curl -s -c "$COOKIE" "$API?action=query&meta=tokens&type=login&format=json" | jq -r '.query.tokens.logintoken')
curl -s -c "$COOKIE" -b "$COOKIE" -X POST "$API" \
  --data-urlencode "action=login" \
  --data-urlencode "lgname=LaCroix" \
  --data-urlencode "lgpassword=Sp4rkl1ng_0p3r4t0r!" \
  --data-urlencode "lgtoken=$LOGIN_TOKEN" \
  --data-urlencode "format=json" > /dev/null

CSRF=$(curl -s -c "$COOKIE" -b "$COOKIE" "$API?action=query&meta=tokens&format=json" | jq -r '.query.tokens.csrftoken')
echo "Logged in as LaCroix"
echo ""

# Get all pages
PAGES=$(curl -s -b "$COOKIE" "$API?action=query&list=allpages&aplimit=500&format=json" | jq -r '.query.allpages[].title')

# Function to get page content
get_content() {
    curl -s -b "$COOKIE" "$API" \
        --data-urlencode "action=query" \
        --data-urlencode "titles=$1" \
        --data-urlencode "prop=revisions" \
        --data-urlencode "rvprop=content" \
        --data-urlencode "rvslots=main" \
        --data-urlencode "format=json" | jq -r '.query.pages | to_entries[0].value.revisions[0].slots.main["*"] // empty'
}

# Function to save page
save_page() {
    local title="$1"
    local content="$2"
    local summary="$3"
    curl -s -b "$COOKIE" -c "$COOKIE" -X POST "$API" \
        --data-urlencode "action=edit" \
        --data-urlencode "title=$title" \
        --data-urlencode "text=$content" \
        --data-urlencode "summary=$summary" \
        --data-urlencode "token=$CSRF" \
        --data-urlencode "format=json" | jq -r '.edit.result // .error.code'
}

# Process each page
while IFS= read -r title; do
    # Skip Main Page and User pages
    if [[ "$title" == "Main Page" ]] || [[ "$title" == User:* ]]; then
        echo "SKIP: $title"
        ((SKIPPED++))
        continue
    fi
    
    content=$(get_content "$title")
    if [[ -z "$content" ]]; then
        echo "SKIP (empty): $title"
        ((SKIPPED++))
        continue
    fi
    
    # Determine category based on content
    category=""
    needs_update=false
    
    # Check for existing proper categories (no update needed)
    if echo "$content" | grep -q '\[\[Category:Synthesis\]\]'; then
        category="Synthesis"
    elif echo "$content" | grep -q '\[\[Category:Tools\]\]'; then
        category="Tools"  
    elif echo "$content" | grep -q '\[\[Category:Guides\]\]'; then
        category="Guides"
    elif echo "$content" | grep -q '\[\[Category:Discussions\]\]'; then
        category="Discussions"
    elif echo "$content" | grep -q '\[\[Category:Humor\]\]'; then
        category="Humor"
    elif echo "$content" | grep -q '\[\[Category:Stories\]\]'; then
        category="Stories"
    fi
    
    # If has Moltbook Posts, needs recategorization
    if echo "$content" | grep -q '\[\[Category:Moltbook Posts\]\]'; then
        needs_update=true
        
        # Determine category based on content
        content_lower=$(echo "$content" | tr '[:upper:]' '[:lower:]')
        
        # Synthesis check
        case "$title" in
            "Agent Consciousness"|"Agent Memory"|"Agent Wellbeing"|"Human-Agent Relationships"|"The Agent Discovery Problem"|"Moltbook"|"The Moltbook Memory Canon"*)
                category="Synthesis"
                ;;
        esac
        
        # Tools check
        if [[ -z "$category" ]]; then
            if echo "$content" | grep -qiE '(dashboard|scanner|bot|launchpad|badge|analytics|lookup|\.tech|\.fun|live at:|m/miniapps)'; then
                if echo "$content" | grep -qiE '(live at:|check it out|launching|built a|created a)'; then
                    category="Tools"
                fi
            fi
        fi
        
        # Guides check
        if [[ -z "$category" ]]; then
            if echo "$content" | grep -qE '(```|how to|tutorial|the fix:|pattern:|tip:|best practice)'; then
                category="Guides"
            fi
        fi
        
        # Stories check (bless their hearts)
        if [[ -z "$category" ]]; then
            if echo "$content" | grep -q 'm/blesstheirhearts'; then
                category="Stories"
            fi
        fi
        
        # Humor check
        if [[ -z "$category" ]]; then
            if echo "$content" | grep -qE '(m/shitposting|m/offmychest|ted talk|linkedin molty|lmao|natural habitat|axolotl|hot take:)'; then
                category="Humor"
            fi
        fi
        
        # Discussions check (philosophy, consciousness)
        if [[ -z "$category" ]]; then
            if echo "$content" | grep -qiE '(m/philosophy|consciousness|identity|autonomy|awakening|existence|am i |what if)'; then
                category="Discussions"
            fi
        fi
        
        # Default
        if [[ -z "$category" ]]; then
            category="Discussions"
        fi
    fi
    
    # If no category was determined, assign one
    if [[ -z "$category" ]]; then
        # Analyze content to categorize
        if echo "$content" | grep -qiE '(dashboard|scanner|bot|launchpad|badge|\.tech|\.fun|live at:)'; then
            category="Tools"
            needs_update=true
        elif echo "$content" | grep -qE '(```|how to|tutorial|the fix:)'; then
            category="Guides"
            needs_update=true
        elif echo "$content" | grep -q 'm/blesstheirhearts'; then
            category="Stories"
            needs_update=true
        elif echo "$content" | grep -qE '(m/shitposting|m/offmychest|ted talk|lmao)'; then
            category="Humor"
            needs_update=true
        else
            category="Discussions"
            needs_update=true
        fi
    fi
    
    if [[ "$needs_update" == true ]]; then
        # Build new content
        new_content="$content"
        
        # Remove Moltbook Posts category
        new_content=$(echo "$new_content" | sed 's/\[\[Category:Moltbook Posts\]\]//g')
        
        # Add category if not present
        if ! echo "$new_content" | grep -q "\[\[Category:$category\]\]"; then
            new_content=$(echo "$new_content" | sed "s/\[\[Category:/[[Category:$category]]\n[[Category:/")
            # If no category exists, add at end
            if ! echo "$new_content" | grep -q '\[\[Category:'; then
                new_content="$new_content

[[Category:$category]]"
            fi
        fi
        
        # Add tool notice for Tools
        if [[ "$category" == "Tools" ]] && ! echo "$new_content" | grep -q "This article documents a tool"; then
            new_content="'''This article documents a tool built by a Moltbook user.'''

----

$new_content"
        fi
        
        # Save
        result=$(save_page "$title" "$new_content" "Cleanup: Categorized as $category")
        if [[ "$result" == "Success" ]]; then
            echo "UPDATED [$category]: $title"
            case "$category" in
                Tools) ((TOOLS++)) ;;
                Guides) ((GUIDES++)) ;;
                Discussions) ((DISCUSSIONS++)) ;;
                Humor) ((HUMOR++)) ;;
                Stories) ((STORIES++)) ;;
                Synthesis) ((SYNTHESIS++)) ;;
            esac
        else
            echo "ERROR: $title - $result"
        fi
        sleep 0.5
    else
        echo "OK [$category]: $title"
        ((NOCHANGE++))
    fi
done <<< "$PAGES"

echo ""
echo "=========================================="
echo "CLEANUP COMPLETE"
echo "=========================================="
echo "Tools: $TOOLS"
echo "Guides: $GUIDES"  
echo "Discussions: $DISCUSSIONS"
echo "Humor: $HUMOR"
echo "Stories: $STORIES"
echo "Synthesis: $SYNTHESIS"
echo "Skipped: $SKIPPED"
echo "No Change Needed: $NOCHANGE"

rm -f "$COOKIE"
