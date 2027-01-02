# Temporary: HTTPS input of the FFmpeg builds with the default options of each version.
set -u
url=https://raw.githubusercontent.com/ipeidro-source/youtube-smart-downloader/main/assets/app-icon-source.png
cd "$RUNNER_TEMP"
builds() {
  case "$RUNNER_OS" in
    macOS) for v in 8.1.4 9.0.3 9.1; do echo "https://github.com/jauderho/ffmpeg4apple/releases/download/$v/ffmpeg-$v-macos-arm64.tar.gz"; done ;;
    Linux) for v in 8.1 9.1; do echo "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n$v-latest-linux64-gpl-$v.tar.xz"; done ;;
    Windows) for v in 8.1 9.1; do echo "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n$v-latest-win64-gpl-shared-$v.zip"; done ;;
  esac
}
n=0
for b in $(builds); do
  n=$((n+1)); mkdir b$n; file=$(basename "$b"); curl -fsSL -o "$file" "$b" || { echo "no download $b"; continue; }
  if [[ $file == *.zip ]]; then unzip -q "$file" -d b$n; else tar -xf "$file" -C b$n; fi
  echo "=== $file $(wc -c < "$file")"; tar -tf "$file" 2>/dev/null | grep -v '/doc/\|/man/\|/presets/' | head -12
  ff=$(find b$n \( -name 'ffmpeg-*arm64' -o -name ffmpeg -o -name ffmpeg.exe \) -type f | head -1)
  "$ff" -version | head -1
  "$ff" -version | grep -oE -- '--enable-(openssl|schannel|gnutls|mbedtls|libx264|libxml2)' | tr '\n' ' '; echo
  "$ff" -hide_banner -h protocol=tls 2>&1 | grep -i "verify\|ca_file\|cafile" 
  check() { printf '%-34s' "$1"; shift; if "$@" -hide_banner -loglevel error $extra -i "$url" -f null - 2>err.txt; then echo OK; else echo "FAIL $(head -1 err.txt | cut -c1-120)"; fi; }
  extra=""; check "default" "$ff"
  check "SSL_CERT_FILE=/etc/ssl/cert.pem" env SSL_CERT_FILE=/etc/ssl/cert.pem "$ff"
  extra="-tls_verify 1"; check "tls_verify 1" "$ff"
  check "tls_verify 1 + SSL_CERT_FILE" env SSL_CERT_FILE=/etc/ssl/cert.pem "$ff"
  extra="-tls_verify 0"; check "tls_verify 0" "$ff"
  extra="-ca_file /etc/ssl/cert.pem"; check "ca_file" "$ff"
  url_ok=$url; url=https://self-signed.badssl.com/; extra=""; check "self-signed, default" "$ff"; url=$url_ok
  strings -a "$ff" 2>/dev/null | grep -E '^(/|[A-Z]:).*(ssl|certs)$' | sort -u | head -5
done
if [[ $RUNNER_OS == Linux ]]; then
  gh api 'repos/BtbN/FFmpeg-Builds/releases?per_page=4' --jq '.[]|"\(.tag_name) \(.published_at) immutable=\(.immutable) prerelease=\(.prerelease) repo=\(.html_url)", (.assets[]|select(.name|test("-n[0-9].*linux64-gpl|checksums"))|"   \(.name) \(.size) \(.digest)")'
  tag=$(gh api 'repos/BtbN/FFmpeg-Builds/releases?per_page=4' --jq '[.[].tag_name|select(startswith("autobuild"))][0]')
  curl -fsSL "https://github.com/BtbN/FFmpeg-Builds/releases/download/$tag/checksums.sha256" | grep -E -- '-n.*linux64-gpl'
  gh api 'repos/denoland/deno/releases?per_page=3' --jq '.[]|"\(.tag_name) \(.published_at) immutable=\(.immutable)", (.assets[]|select(.name|test("^deno-(x86_64-unknown-linux|aarch64-apple)"))|"   \(.name) \(.size)")'
fi
exit 0
