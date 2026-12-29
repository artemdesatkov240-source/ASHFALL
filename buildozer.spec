
[app]
title = ASHFALL
package.name = ashfall
package.domain = org.ashfallgame
source.dir = .
source.include_exts = py,json,kv,png,jpg,jpeg,atlas,ttf,wav,mp3,ogg
version = 0.1
requirements = python3,kivy==2.3.1
orientation = landscape
fullscreen = 1

android.permissions = INTERNET,ACCESS_NETWORK_STATE,CHANGE_WIFI_MULTICAST_STATE
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.sdk_path = /usr/local/lib/android/sdk
android.skip_update = True
android.accept_sdk_license = True

p4a.bootstrap = sdl2
p4a.branch = master
p4a.commit = 5865575d81d53617784428ee29f57be2716311ea

[buildozer]
log_level = 2
warn_on_root = 1
