#!/usr/bin/env bash
# Adres IP komputera w sieci Wi-Fi (macOS: en0/en1, Linux: hostname -I).
ip=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
echo "${ip:-127.0.0.1}"
