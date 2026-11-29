#!/usr/bin/env bash
# Gink's Android release key, made once (0.1.168). Run it on your own computer:
#
#     bash tools/make_android_key.sh                    # Amgib00/GinkAssistant
#     bash tools/make_android_key.sh -R owner/repo      # another repository
#
# It makes the key (~/.android/gink-release.jks, outside the project, so it's never published) with a strong
# password (~/.android/gink-release.txt), then puts both on GitHub as the repository's secrets
# (ANDROID_KEYSTORE_BASE64, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD), where the Android
# builds use them: release APKs signed with this key, and Gink-android.aab for the Google Play Store.
# Run it again later and it keeps the same key and just puts the secrets back (a new key would stop phones
# from updating Gink).
#
# KEEP THE TWO FILES SAFE (a password manager or an encrypted backup): every future update of Gink on a phone
# has to be signed with this same key.
set -euo pipefail

REPO="${GINK_GITHUB_REPO:-Amgib00/GinkAssistant}"
if [ "${1:-}" = "-R" ] && [ -n "${2:-}" ]; then REPO="$2"; fi
DIR="$HOME/.android"
KS="$DIR/gink-release.jks"
PWFILE="$DIR/gink-release.txt"
ALIAS="gink"

if ! command -v gh >/dev/null 2>&1; then
  echo "This needs the GitHub command (gh): https://cli.github.com -- then 'gh auth login', and run this again." >&2
  exit 1
fi

find_keytool() {                       # Java's keytool: on the PATH, or the one Briefcase downloaded
  if command -v keytool >/dev/null 2>&1; then command -v keytool; return; fi
  for k in "$HOME/Library/Caches/org.beeware.briefcase/tools/java17/Contents/Home/bin/keytool" \
           "$HOME/.cache/briefcase/tools/java17/bin/keytool" \
           "$HOME/Library/Caches/org.beeware.briefcase/tools/java/Contents/Home/bin/keytool" \
           "$HOME/.cache/briefcase/tools/java/bin/keytool"; do
    if [ -x "$k" ]; then echo "$k"; return; fi
  done
  if [ -x /usr/libexec/java_home ] && JH=$(/usr/libexec/java_home 2>/dev/null); then echo "$JH/bin/keytool"; return; fi
  return 1
}

mkdir -p "$DIR"
chmod 700 "$DIR"
if [ -f "$KS" ]; then
  if [ ! -f "$PWFILE" ]; then
    echo "There's already a key at $KS, but not its password file ($PWFILE)." >&2
    echo "Put the password back in that file (one line), then run this again. Don't make a new key." >&2
    exit 1
  fi
  echo "Using the key you already have: $KS"
  PW=$(head -1 "$PWFILE")
else
  KEYTOOL=$(find_keytool) || {
    echo "Java's keytool wasn't found. Build Gink for Android once with Briefcase (it downloads Java), or install" >&2
    echo "a JDK, then run this again." >&2
    exit 1
  }
  PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
  umask 077
  printf '%s\n' "$PW" > "$PWFILE"
  "$KEYTOOL" -genkeypair -noprompt -storetype PKCS12 -keystore "$KS" -alias "$ALIAS" \
    -keyalg RSA -keysize 4096 -validity 10000 -storepass "$PW" -keypass "$PW" -dname "CN=Gink, O=Gink"
  chmod 600 "$KS" "$PWFILE"
  echo "Made Gink's release key: $KS (password in $PWFILE)."
fi

echo "Adding the secrets to $REPO on GitHub..."
base64 < "$KS" | tr -d '\n' | gh secret set ANDROID_KEYSTORE_BASE64 -R "$REPO"
gh secret set ANDROID_KEYSTORE_PASSWORD -R "$REPO" --body "$PW"
gh secret set ANDROID_KEY_ALIAS -R "$REPO" --body "$ALIAS"
gh secret set ANDROID_KEY_PASSWORD -R "$REPO" --body "$PW"
echo
echo "Done. The next Android builds are release builds signed with this key, with Gink-android.aab for Google Play."
echo "Back up these two files somewhere safe (not in the project, not on GitHub):"
echo "  $KS"
echo "  $PWFILE"
echo "Phones with a Gink from before this key: Android may say the update can't be installed. Uninstall Gink"
echo "once, then install the new one -- chats, tasks and memory come back when they sign in."
