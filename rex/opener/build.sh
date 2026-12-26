#!/bin/sh
# Builds "Zed en Rex.app" in ~/Applications.
set -e
cd "$(dirname "$0")"
app="$HOME/Applications/Zed en Rex.app"
mkdir -p "$app/Contents/MacOS"
cp Info.plist "$app/Contents/Info.plist"
# Without a target, the compiler asks for a later macOS than the installed one.
swiftc -O -target arm64-apple-macos14.0 main.swift -o "$app/Contents/MacOS/Zed en Rex"
codesign --force --sign - "$app"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$app"
