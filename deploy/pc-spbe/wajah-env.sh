# shellcheck shell=bash

# Face ID's threshold in config.yaml, sourced by install.sh; needs ETC, SEMENTARA.

ambang_wajah() {  # the old default 0.363 raised to config.example.yaml's 0.45 (OQ #22); a value set by hand stays
  local config="$ETC/config.yaml" baru
  grep -Eqs '^  match_threshold: 0\.363([[:space:]]|$)' "$config" || return 0
  baru="$SEMENTARA/config.yaml.wajah"
  sed -E 's/^(  match_threshold: )0\.363([[:space:]]|$)/\10.45\2/' "$config" > "$baru"
  cat "$baru" > "$config"  # its owner and mode stay
}
