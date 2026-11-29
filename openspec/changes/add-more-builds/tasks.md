## 1. Build

- [x] 1.1 linux.yml: amd64 and arm64 .deb; Flatpak x86_64 and aarch64 (continue-on-error)
- [x] 1.2 pyproject: Flatpak PortAudio module (commit-pinned) and access; Gink Genie's Flatpak settings
- [x] 1.3 android.yml and genie.yml: optional key secrets, Gradle signing (tools/android_signing.py), -p apk and -p aab
- [x] 1.4 tools/make_android_key.sh; release.yml passes the secrets and lists only built files
- [x] 1.5 Updater: ARM .deb and Flatpak files; download page and docs
- [x] 1.6 Tests: tests/test_linux_android_builds.py

## 2. On GitHub and devices

- [ ] 2.1 Run make_android_key.sh, then a release: signed APKs install on the TECNO and a 64-bit phone
- [ ] 2.2 First Flatpak and arm64 runs succeed (fix from the logs if not); install the Flatpak on a non-Debian Linux
- [ ] 2.3 Upload Gink-android.aab to the Play Console (internal testing)
