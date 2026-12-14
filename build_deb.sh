#!/bin/bash
set -e

APP_NAME="RoonShow"
PKG_NAME="roonshow"
VERSION="0.1.0"
ARCH="amd64"
BUILD_DIR="debian_build"
OUT_DEB="${PKG_NAME}_${VERSION}_${ARCH}.deb"

echo "[1/4] 清理历史打包产物..."
rm -rf build/ dist/ "${BUILD_DIR}/"

echo "[2/4] 使用 PyInstaller (--onedir) 封装 RoonShow..."
pyinstaller --onedir \
  --name "${APP_NAME}" \
  --noconfirm \
  --collect-all "roonapi" \
  --exclude-module "tkinter" \
  --exclude-module "matplotlib" \
  --exclude-module "unittest" \
  --add-data "assets:assets" \
  main.py

echo "[3/4] 组装 Debian 打包目录结构..."
mkdir -p "${BUILD_DIR}/DEBIAN"
mkdir -p "${BUILD_DIR}/opt/${PKG_NAME}"
mkdir -p "${BUILD_DIR}/usr/bin"
mkdir -p "${BUILD_DIR}/usr/share/applications"
mkdir -p "${BUILD_DIR}/usr/share/icons/hicolor/256x256/apps"
mkdir -p "${BUILD_DIR}/usr/share/metainfo"

cp -r "dist/${APP_NAME}/"* "${BUILD_DIR}/opt/${PKG_NAME}/"

if [ -f "assets/logo.png" ]; then
  cp "assets/logo.png" "${BUILD_DIR}/usr/share/icons/hicolor/256x256/apps/${PKG_NAME}.png"
  chmod 644 "${BUILD_DIR}/usr/share/icons/hicolor/256x256/apps/${PKG_NAME}.png"
fi

cat <<EOF > "${BUILD_DIR}/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: ${ARCH}
Maintainer: xiaobinchen0309 <noreply@example.com>
Description: Roon desktop controller application (RoonShow).

EOF
chmod 644 "${BUILD_DIR}/DEBIAN/control"

cat <<EOF > "${BUILD_DIR}/usr/bin/${PKG_NAME}"
#!/bin/bash
set -e
cd "/opt/${PKG_NAME}"
exec env QT_QPA_PLATFORM=xcb "/opt/${PKG_NAME}/${APP_NAME}" "\$@"
EOF
chmod 755 "${BUILD_DIR}/usr/bin/${PKG_NAME}"

cat <<EOF > "${BUILD_DIR}/usr/share/applications/${PKG_NAME}.desktop"
[Desktop Entry]
Type=Application
Name=RoonShow
Comment=Roon Desktop Controller
Exec=/usr/bin/${PKG_NAME}
Icon=${PKG_NAME}
Terminal=false
StartupWMClass=${APP_NAME}
Categories=AudioVideo;Qt;
EOF
chmod 755 "${BUILD_DIR}/usr/share/applications/${PKG_NAME}.desktop"

cat <<EOF > "${BUILD_DIR}/usr/share/metainfo/${PKG_NAME}.metainfo.xml"
<?xml version='1.0' encoding='UTF-8'?>
<component type='desktop-application'>
  <id>${PKG_NAME}.desktop</id>
  <metadata_license>CC0-1.0</metadata_license>
  <project_license>MIT</project_license>
  <name>RoonShow</name>
  <summary>Roon Desktop Controller</summary>
  <description>
    <p>Roon desktop controller application.</p>
  </description>
  <launchable type='desktop-id'>${PKG_NAME}.desktop</launchable>
</component>
EOF
chmod 644 "${BUILD_DIR}/usr/share/metainfo/${PKG_NAME}.metainfo.xml"

cat <<'EOF' > "${BUILD_DIR}/DEBIAN/postinst"
#!/bin/bash
set -e
if command -v update-icon-caches >/dev/null 2>&1; then
  update-icon-caches /usr/share/icons/hicolor || true
fi
exit 0
EOF

cat <<'EOF' > "${BUILD_DIR}/DEBIAN/postrm"
#!/bin/bash
set -e
if command -v update-icon-caches >/dev/null 2>&1; then
  update-icon-caches /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 755 "${BUILD_DIR}/DEBIAN/postinst" "${BUILD_DIR}/DEBIAN/postrm"

echo "[4/4] 生成 .deb 安装包..."
dpkg-deb -Z gzip --root-owner-group --build "${BUILD_DIR}/" "${OUT_DEB}"
echo "打包完成: ${OUT_DEB}"