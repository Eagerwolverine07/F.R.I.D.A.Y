"""tools/sign-app.sh: every build is signed with the same home-made certificate, so macOS keeps Atticus's permissions.

Evidence this guards against (Dec 2026): the installed Atticus was signed "ad hoc" (code directory flags 0x2, empty
requirements, no certificate), so each reinstall got a new signature and macOS voided Screen Recording and the
Microphone while System Settings still showed Atticus switched on. app.err: "could not create image from display".

macOS's security, codesign and openssl are replaced by small stand-ins that keep a pretend keychain in files, so this
runs anywhere. The real tools run in the Mac test file.
"""
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIGN = ROOT / 'tools' / 'sign-app.sh'

# Pretend `security`: keychains are files; a keychain holding the identity has a line "identity <hash>".
SECURITY = r'''#!/bin/bash
S="$FAKE_STATE"; echo "security $*" >> "$S/calls"
case "$1" in
  create-keychain) [ -f "$S/fail-create" ] && { echo "create refused"; exit 1; }; echo "pw $3" > "$4" ;;
  unlock-keychain) grep -qx "pw $3" "$4" 2>/dev/null || { echo "bad password"; exit 51; } ;;
  set-keychain-settings) ;;
  find-identity) KC="${@: -1}"; H=$(awk '/^identity /{print $2}' "$KC" 2>/dev/null)
     [ -n "$H" ] && echo "  1) $H \"Atticus Local Signing\" (CSSMERR_TP_NOT_TRUSTED)"; echo "     1 identities found" ;;
  import) [ -f "$S/fail-import" ] && { echo "SecKeychainItemImport: MAC verification failed"; exit 1; }
     KC=""; while [ $# -gt 0 ]; do [ "$1" = -k ] && KC="$2"; shift; done
     n=$(cat "$S/imports" 2>/dev/null || echo 0); echo $((n+1)) > "$S/imports"
     echo "identity HASH$((n+1))" >> "$KC" ;;
  set-key-partition-list) ;;
  list-keychains) if [ "$4" = -s ]; then shift 4; printf '%s\n' "$@" > "$S/list"
     elif [ -f "$S/empty-list" ]; then :
     else sed 's/^/    "/; s/$/"/' "$S/list"; fi ;;
  *) echo "unexpected security $*"; exit 2 ;;
esac
'''
# Pretend `codesign`: like the real one, finds an identity only in a keychain on the search list.
CODESIGN = r'''#!/bin/bash
S="$FAKE_STATE"; echo "codesign $*" >> "$S/calls"
ID="$2"; APP="${@: -1}"; KC=""; [ "$3" = --keychain ] && KC="$4"
if [ "$ID" = - ]; then echo adhoc > "$APP/signature"; exit 0; fi
grep -qxF "$KC" "$S/list" || { echo "$ID: no identity found"; exit 1; }
grep -q "^identity $ID$" "$KC" || { echo "$ID: no identity found"; exit 1; }
echo "cert $ID" > "$APP/signature"
'''
OPENSSL = r'''#!/bin/bash
S="$FAKE_STATE"; echo "openssl $*" >> "$S/calls"
for a in "$@"; do [ "$a" = -addext ] && { echo "unknown option -addext"; exit 1; }; done
[ "$1" = pkcs12 ] && [ "$3" = -legacy ] && { echo "unknown option -legacy"; exit 1; }
out=""; prev=""; for a in "$@"; do [ "$prev" = -out ] && out="$a"; [ "$prev" = -keyout ] && touch "$a"; prev="$a"; done
touch "$out"
'''


class SigningTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='sign-test-', dir=os.path.expanduser('~')))
        self.addCleanup(subprocess.run, ['rm', '-rf', str(self.root)])
        self.home, self.state, self.bin = self.root / 'home', self.root / 'state', self.root / 'bin'
        for d in (self.home / 'Library' / 'Keychains', self.state, self.bin):
            d.mkdir(parents=True)
        for name, body in (('security', SECURITY), ('codesign', CODESIGN), ('openssl', OPENSSL)):
            (self.bin / name).write_text(body); (self.bin / name).chmod(0o755)
        self.login = str(self.home / 'Library' / 'Keychains' / 'login.keychain-db')
        (self.state / 'list').write_text(self.login + '\n')
        self.app = self.root / 'Atticus.app'; self.app.mkdir()
        self.kc = str(self.home / 'Library' / 'Keychains' / 'atticus-signing.keychain-db')

    def sign(self):
        env = dict(os.environ, HOME=str(self.home), FAKE_STATE=str(self.state), PATH=f'{self.bin}:/usr/bin:/bin',
                   ATTICUS_OPENSSL=str(self.bin / 'openssl'))
        return subprocess.run(['bash', str(SIGN), str(self.app)], env=env, capture_output=True, text=True, timeout=30)

    def signature(self):
        return (self.app / 'signature').read_text().strip()

    def search_list(self):
        return (self.state / 'list').read_text().split()

    def test_first_install_makes_the_certificate_and_signs_with_it(self):
        r = self.sign()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.signature(), 'cert HASH1')
        self.assertIn('Signed with "Atticus Local Signing"', r.stdout)
        self.assertNotIn('WARNING', r.stdout)

    def test_every_reinstall_gets_the_same_signature(self):
        # The whole point: macOS keeps a permission only while the signature's certificate stays the same.
        for _ in range(3):
            self.assertEqual(self.sign().returncode, 0)
            self.assertEqual(self.signature(), 'cert HASH1')
        self.assertEqual((self.state / 'imports').read_text().strip(), '1', 'the certificate must be made once, not per build')

    def test_the_keychain_search_list_is_put_back(self):
        # Older build.sh copies would otherwise find the locked keychain and make macOS ask for its password.
        self.sign()
        self.assertEqual(self.search_list(), [self.login])

    def test_a_keychain_left_on_the_list_by_an_interrupted_build_is_taken_off(self):
        (self.state / 'list').write_text(f'{self.login}\n{self.kc}\n')
        self.assertEqual(self.sign().returncode, 0)
        self.assertEqual(self.search_list(), [self.login])

    def test_an_unreadable_search_list_is_never_overwritten(self):
        # Writing back an empty read would hide her login keychain.
        (self.state / 'empty-list').touch()
        r = self.sign()
        self.assertEqual(self.search_list(), [self.login])
        self.assertNotIn('list-keychains -d user -s', (self.state / 'calls').read_text())
        self.assertIn(r.returncode, (0, 3))

    def test_a_failed_step_is_said_out_loud_and_falls_back(self):
        (self.state / 'fail-import').touch()
        r = self.sign()
        self.assertEqual(r.returncode, 3, 'basic signing must not look like success')
        self.assertEqual(self.signature(), 'adhoc')
        self.assertIn('storing the certificate failed', r.stdout)
        self.assertIn('MAC verification failed', r.stdout)
        self.assertIn('WARNING', r.stdout)

    def test_no_keychain_is_said_out_loud(self):
        (self.state / 'fail-create').touch()
        r = self.sign()
        self.assertEqual(r.returncode, 3)
        self.assertIn('making the signing keychain failed', r.stdout)

    def test_the_certificate_never_uses_addext(self):
        # The stand-in openssl refuses -addext like an old LibreSSL; the certificate must still be made.
        r = self.sign()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('-addext', (self.state / 'calls').read_text())

    def test_build_sh_uses_it_and_does_not_hide_its_result(self):
        build = (ROOT / 'build.sh').read_text()
        self.assertIn('bash tools/sign-app.sh "$APP" || [ $? -eq 3 ]', build)
        self.assertNotIn('codesign -s "${ID:--}"', build)
        self.assertNotIn('|| true   # fails quietly', build)

    def test_the_app_can_report_its_own_permissions(self):
        swift = (ROOT / 'Atticus.swift').read_text()
        probe = swift.index('CommandLine.arguments[1] == "--perms"')
        self.assertLess(probe, swift.index('let lockFD = open('), 'the probe must answer before the one-Atticus lock')
        body = swift[probe:probe + 1200]
        for key in ('"screen"', '"screenWorks"', '"ax"', '"mic"', 'SCShareableContent'):
            self.assertIn(key, body)


if __name__ == '__main__':
    unittest.main()
