## ADDED Requirements

### Requirement: Linux builds for ARM and any distribution
Each release SHALL offer Gink and Gink Genie as a .deb for 64-bit PCs and for ARM computers, and as a Flatpak for other Linux distributions, and a build that fails SHALL NOT stop the release of the others.

#### Scenario: A Fedora computer
- **WHEN** someone on Fedora downloads Gink-linux-x86_64.flatpak and installs it with flatpak install --user
- **THEN** Gink runs with its chat, voice and files, without the offline AI

#### Scenario: The ARM build fails
- **WHEN** the arm64 .deb fails to build in a release run
- **THEN** the release is published with the other files, and its notes don't list the missing file

### Requirement: Signed Android releases
When Gink's release key is on GitHub, the Android builds SHALL be release builds signed with it, with a bundle for Google Play; without it, they SHALL stay debug builds.

#### Scenario: The key is set up
- **WHEN** the owner has run tools/make_android_key.sh and runs a release
- **THEN** Gink-android.apk and Gink-android-32bit.apk are signed with that key and Gink-android.aab is attached
