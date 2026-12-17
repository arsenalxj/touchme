#!/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "${ROOT_DIR}/.." && pwd)"
APP_NAME="TouchMe"
BUNDLE_ID="top.arsenalxj.touchme"
BUILD_DIR="${ROOT_DIR}/build"
APP_BUNDLE="${BUILD_DIR}/${APP_NAME}.app"

echo "==> Building ${APP_NAME} (release)..."
cd "${ROOT_DIR}"
swift build -c release

BIN_PATH="${ROOT_DIR}/.build/release/${APP_NAME}"
if [[ ! -f "${BIN_PATH}" ]]; then
  echo "ERROR: Built binary not found at ${BIN_PATH}" >&2
  exit 1
fi

mkdir -p "${BUILD_DIR}"
STAGE_DIR="$(mktemp -d "${BUILD_DIR}/.touchme.XXXXXX")"
trap 'rm -rf "${STAGE_DIR}"' EXIT
STAGED_APP="${STAGE_DIR}/${APP_NAME}.app"
CONTENTS_DIR="${STAGED_APP}/Contents"
MACOS_DIR="${CONTENTS_DIR}/MacOS"
RESOURCES_DIR="${CONTENTS_DIR}/Resources"
PARTS_DST="${RESOURCES_DIR}/parts"
echo "==> Assembling ${STAGED_APP}..."
mkdir -p "${MACOS_DIR}" "${PARTS_DST}"

cp "${BIN_PATH}" "${MACOS_DIR}/${APP_NAME}"
chmod +x "${MACOS_DIR}/${APP_NAME}"

cp "${ROOT_DIR}/Resources/stage.html" "${RESOURCES_DIR}/stage.html"

REQUIRED_PARTS=(
  "body_arms_crossed.png"
  "body_sitting.png"
  "leg_sitting_fg.png"
  "head_base.png"
  "eye_L_sclera.png"
  "eye_R_sclera.png"
  "eye_L_iris.png"
  "eye_R_iris.png"
  "eye_L_gloss.png"
  "eye_R_gloss.png"
  "eye_L_lash.png"
  "eye_R_lash.png"
  "glasses.png"
  "eyes_closed_patch.png"
  "mouth_open_patch.png"
  "purple_sofa_body.png"
  "purple_sofa_head.png"
  "purple_sofa_mouth.png"
  "purple_sofa_feet_fg.png"
  "purple_kneel.png"
  "purple_kneel_head.png"
  "purple_kneel_mouth.png"
  "purple_floor.png"
  "purple_floor_head.png"
  "purple_floor_mouth.png"
  "purple_floor_hand_fg.png"
  "purple_floor_leg_fg.png"
  "purple_eyes/purple_sofa_eye_L_sclera.png"
  "purple_eyes/purple_sofa_eye_L_iris.png"
  "purple_eyes/purple_sofa_eye_L_gloss.png"
  "purple_eyes/purple_sofa_eye_L_lash.png"
  "purple_eyes/purple_sofa_eye_R_sclera.png"
  "purple_eyes/purple_sofa_eye_R_iris.png"
  "purple_eyes/purple_sofa_eye_R_gloss.png"
  "purple_eyes/purple_sofa_eye_R_lash.png"
  "purple_eyes/purple_sofa_blink.png"
  "purple_eyes/purple_kneel_eye_L_sclera.png"
  "purple_eyes/purple_kneel_eye_L_iris.png"
  "purple_eyes/purple_kneel_eye_L_gloss.png"
  "purple_eyes/purple_kneel_eye_L_lash.png"
  "purple_eyes/purple_kneel_eye_R_sclera.png"
  "purple_eyes/purple_kneel_eye_R_iris.png"
  "purple_eyes/purple_kneel_eye_R_gloss.png"
  "purple_eyes/purple_kneel_eye_R_lash.png"
  "purple_eyes/purple_kneel_blink.png"
  "purple_eyes/purple_floor_eye_L_sclera.png"
  "purple_eyes/purple_floor_eye_L_iris.png"
  "purple_eyes/purple_floor_eye_L_gloss.png"
  "purple_eyes/purple_floor_eye_L_lash.png"
  "purple_eyes/purple_floor_eye_R_sclera.png"
  "purple_eyes/purple_floor_eye_R_iris.png"
  "purple_eyes/purple_floor_eye_R_gloss.png"
  "purple_eyes/purple_floor_eye_R_lash.png"
  "purple_eyes/purple_floor_blink.png"
)

for part in "${REQUIRED_PARTS[@]}"; do
  src="${PROJECT_ROOT}/parts/${part}"
  if [[ ! -f "${src}" ]]; then
    echo "ERROR: Missing required part asset: ${src}" >&2
    exit 1
  fi
  dst="${PARTS_DST}/${part}"
  mkdir -p "$(dirname "${dst}")"
  cp "${src}" "${dst}"
done

VOICE_SRC="${PROJECT_ROOT}/parts/voice"
if [[ -d "${VOICE_SRC}" ]]; then
  VOICE_DST="${PARTS_DST}/voice"
  mkdir -p "${VOICE_DST}"
  cp "${VOICE_SRC}"/*.mp3 "${VOICE_DST}/"
  if [[ -f "${VOICE_SRC}/voice_manifest.json" ]]; then
    cp "${VOICE_SRC}/voice_manifest.json" "${VOICE_DST}/"
  fi
  VOICE_COUNT="$(find "${VOICE_DST}" -maxdepth 1 -name '*.mp3' | wc -l | tr -d ' ')"
  echo "==> Staged ${VOICE_COUNT} voice clips."
fi

cat > "${CONTENTS_DIR}/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleExecutable</key>
  <string>${APP_NAME}</string>
  <key>CFBundleIdentifier</key>
  <string>${BUNDLE_ID}</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>${APP_NAME}</string>
  <key>CFBundleDisplayName</key>
  <string>${APP_NAME}</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>LSUIElement</key>
  <true/>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

echo "==> Ad-hoc signing ${STAGED_APP}..."
codesign --force --deep --sign - "${STAGED_APP}"
codesign --verify --strict "${STAGED_APP}"

# Exchange complete directories atomically, even when two builds publish together.
swift - "${STAGED_APP}" "${APP_BUNDLE}" <<'SWIFT'
import Darwin
let staged = CommandLine.arguments[1], destination = CommandLine.arguments[2]
if renamex_np(staged, destination, UInt32(RENAME_EXCL)) != 0 {
    guard errno == EEXIST, renamex_np(staged, destination, UInt32(RENAME_SWAP)) == 0 else {
        perror("Publishing app bundle")
        exit(1)
    }
}
SWIFT

echo "==> Done: ${APP_BUNDLE}"
du -sh "${APP_BUNDLE}"
