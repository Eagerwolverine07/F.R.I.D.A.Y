#!/bin/bash
# Signs Atticus.app with the same home-made certificate every time, so macOS keeps its permissions
# (Screen Recording, Microphone, Accessibility...) across reinstalls.
#
# Why this exists: macOS ties each permission to the app's signature. With basic ("ad hoc") signing that
# signature changes on every rebuild, so after each reinstall System Settings still shows Atticus switched on
# while macOS quietly refuses it. The old build.sh meant to use a certificate but its setup failed without a
# word, so every build since 14 Nov was ad hoc.
#
# Why its own keychain: the login keychain can be locked, or pop up a password prompt that a build started
# by a double-click file or by the app's own updater has nobody to answer. A keychain of our own, with a
# password written here, opens without asking. It holds nothing but this one certificate, which can do
# nothing except sign Atticus on this Mac.
#
# Why it is kept off the keychain search list between builds: other copies of build.sh (older branches)
# would find it there, try to use it while it is locked, and make macOS ask for its password.
#
# Usage: sign-app.sh <path to Atticus.app>
# Exit 0: signed with the certificate. Exit 3: fell back to basic signing (permissions will not survive the
# next reinstall). Exit 1: could not sign at all. Every failed step is printed, never hidden.
APP="$1"
[ -d "$APP" ] || { echo "sign-app: no app at $APP"; exit 1; }
NAME="Atticus Local Signing"
KC="$HOME/Library/Keychains/atticus-signing.keychain-db"
PW="atticus-local-signing"
OPENSSL="${ATTICUS_OPENSSL:-/usr/bin/openssl}"   # tests swap in a stand-in

step() {   # run a step; on failure say which and show what it printed
  local what="$1"; shift
  local out; out=$("$@" 2>&1) && return 0
  echo "sign-app: $what failed: $(echo "$out" | tail -3 | tr '\n' ' ')"
  return 1
}

identity() {   # the certificate's SHA-1 in our keychain, or nothing
  security find-identity -p codesigning "$KC" 2>/dev/null | awk -v n="\"$NAME\"" 'index($0, n) {print $2; exit}'
}

make_identity() {
  local tmp; tmp=$(mktemp -d)
  # A config file, not -addext: macOS's own openssl (LibreSSL) has not always understood -addext.
  cat > "$tmp/cert.cnf" <<CNF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = $NAME
[ext]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
CNF
  step "making the certificate" "$OPENSSL" req -x509 -newkey rsa:2048 -nodes -days 7300 -config "$tmp/cert.cnf" \
      -keyout "$tmp/k.pem" -out "$tmp/c.pem" &&
  # -legacy is only understood by OpenSSL 3, whose newer format macOS's keychain cannot read; LibreSSL refuses
  # the flag and already writes the old format.
  { "$OPENSSL" pkcs12 -export -legacy -inkey "$tmp/k.pem" -in "$tmp/c.pem" -out "$tmp/a.p12" -passout pass:atticus >/dev/null 2>&1 ||
    step "packing the certificate" "$OPENSSL" pkcs12 -export -inkey "$tmp/k.pem" -in "$tmp/c.pem" -out "$tmp/a.p12" -passout pass:atticus; } &&
  step "storing the certificate" security import "$tmp/a.p12" -k "$KC" -f pkcs12 -P atticus -T /usr/bin/codesign &&
  # Lets codesign use the key with no "allow access" prompt.
  step "letting codesign use it" security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$PW" "$KC"
  local ok=$?
  rm -rf "$tmp"
  return $ok
}

signed=""
if [ ! -f "$KC" ]; then
  step "making the signing keychain" security create-keychain -p "$PW" "$KC"
fi
if [ -f "$KC" ] && step "opening the signing keychain" security unlock-keychain -p "$PW" "$KC"; then
  security set-keychain-settings "$KC" 2>/dev/null   # no auto-lock part way through a build
  ID=$(identity)
  [ -n "$ID" ] || { make_identity && ID=$(identity); }
  [ -n "$ID" ] || echo "sign-app: the certificate is not in the signing keychain after making it"
  if [ -n "$ID" ]; then
    # codesign only finds an identity in a keychain on the search list, so add ours for this one signature
    # and put the list back exactly as it was afterwards.
    LIST=()
    while IFS= read -r k; do
      k="${k#"${k%%[![:space:]]*}"}"; k="${k#\"}"; k="${k%\"}"
      [ -n "$k" ] && [ "$k" != "$KC" ] && LIST+=("$k")
    done < <(security list-keychains -d user)
    if [ ${#LIST[@]} -gt 0 ]; then   # never rewrite the list from an empty read: that would hide the login keychain
      trap 'security list-keychains -d user -s "${LIST[@]}"' EXIT
      security list-keychains -d user -s "${LIST[@]}" "$KC"
    fi
    step "signing with the certificate" codesign -s "$ID" --keychain "$KC" --force "$APP" && signed=yes
    if [ ${#LIST[@]} -gt 0 ]; then security list-keychains -d user -s "${LIST[@]}"; trap - EXIT; fi
  fi
fi

if [ -n "$signed" ]; then
  echo "Signed with \"$NAME\": macOS keeps Atticus's permissions across reinstalls."
  exit 0
fi
echo "WARNING: could not use the \"$NAME\" certificate, so Atticus gets basic signing."
echo "WARNING: macOS will forget Atticus's permissions (Screen Recording, Microphone...) at the next reinstall."
codesign -s - --force "$APP" && exit 3
echo "sign-app: even basic signing failed"
exit 1
