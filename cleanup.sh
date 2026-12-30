#!/bin/sh
set -eu

echo "OpenChat repository cleanup"
echo "Current directory: $(pwd)"
echo

# Explicitly selected items for deletion
ITEMS="
ProjectObsidian
ProjectObsidian-waiting
Provito
ROCK16
agent-sandbox
agentic-cli
agentrelay.py
aicoder
badllm
ball-game
basic-html-index.html
basic-html-old-index.html
coding-dataset
commision-service
cortex
crack-texturepack.zip
devvps
discord-agent
discord-client
double-chevron
factorial.py
featureplans.md
fistore
fistore-worker
fv.mjs
grammar-ai
hello.py
ip-auth-worker
lellm
local-server.mjs
openroutertests
orpheus-tts-bot
perlin.py
php-worker
physics_server.py
playwright.config.ts
primes.py
rock16-archive
rockos-server
runtime
runtime-workers-backend
runtime-workers-storage
rust-android-hello
rustudio-python
sandbox-test
servercee
servercee.md
smart-terminal
smoke-nova.mjs
termcode
tests
tiny-llm
tunnel.py
ui
waiting-room.sh
websim-cli-test
website
webworker
youtube-downloader
"

echo "The following items will be deleted:"
printf '%s\n' "$ITEMS"
echo
printf 'Type WIPE to continue: '
read ANSWER

[ "$ANSWER" = "WIPE" ] || {
    echo "Cancelled."
    exit 0
}

printf '%s\n' "$ITEMS" | while IFS= read -r item; do
    [ -n "$item" ] || continue

    if [ -e "$item" ] || [ -L "$item" ]; then
        rm -rf -- "$item"
        echo "Deleted: $item"
    fi
done

echo
echo "Cleanup complete."
