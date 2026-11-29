## Why

The owner asked for more Linux and Android builds: a portable Linux build and ARM64 builds, plus release-signed
Android APKs and a Google Play bundle. Gink's chat is a WebKitGTK web view, which Briefcase can't put in an
AppImage, so the portable Linux build is a Flatpak.

## What Changes

- Linux: a .deb for arm64 (built on GitHub's ARM machines) beside amd64, and Flatpaks (x86_64 and aarch64) on the
  GNOME 50 runtime, with PortAudio built in; the same for Gink Genie.
- Android: with Gink's release key on GitHub, release APKs signed by Gradle and an AAB for Google Play; without it,
  debug APKs as before. tools/make_android_key.sh makes the key and adds the secrets.
- New builds never hold a release back; release notes list only what was built; the updater offers the right file.

## Platforms

Linux (amd64, arm64, Flatpak), Android (64- and 32-bit), Gink Genie, GitHub Actions, the website.
