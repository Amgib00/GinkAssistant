"""Prints the Briefcase override that makes Gradle sign an app's Android release builds with Gink's key (0.1.168).

    python tools/android_signing.py ginkassistant >> overrides.txt      # in .github/workflows/android.yml
    python tools/android_signing.py ginkgenie                          # genie.yml

One line: build_gradle_extra_content=<the app's own lines from pyproject.toml, then a signing config>, as a TOML
string (Briefcase's -C takes TOML). The key itself never appears here: Gradle reads the keystore's path and its
passwords from the environment when it builds (GINK_KEYSTORE, GINK_KEYSTORE_PASSWORD, GINK_KEY_ALIAS,
GINK_KEY_PASSWORD -- the workflow fills them from GitHub's secrets; tools/make_android_key.sh puts them there).
`briefcase package android -p apk` then gives a signed release APK, and `-p aab` a signed bundle for Google Play."""
import json
import os
import sys
import tomllib

SIGNING = """
// Gink's release key (tools/android_signing.py): the keystore and its passwords come from the environment
android {
    signingConfigs {
        release {
            storeFile file(System.getenv("GINK_KEYSTORE"))
            storePassword System.getenv("GINK_KEYSTORE_PASSWORD")
            keyAlias System.getenv("GINK_KEY_ALIAS")
            keyPassword System.getenv("GINK_KEY_PASSWORD")
        }
    }
    buildTypes {
        release {
            signingConfig signingConfigs.release
        }
    }
}
"""


def override(app_name: str, pyproject: str = None) -> str:
    path = pyproject or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pyproject.toml")
    with open(path, "rb") as f:
        apps = tomllib.load(f)["tool"]["briefcase"]["app"]
    if app_name not in apps:
        raise SystemExit(f"No app called {app_name!r} in pyproject.toml (there are: {', '.join(apps)})")
    own = apps[app_name].get("android", {}).get("build_gradle_extra_content", "")
    text = own.rstrip("\n") + "\n" + SIGNING if own else SIGNING.lstrip("\n")
    return "build_gradle_extra_content=" + json.dumps(text)      # a JSON string is a valid TOML basic string


if __name__ == "__main__":
    print(override(sys.argv[1] if len(sys.argv) > 1 else "ginkassistant"))
