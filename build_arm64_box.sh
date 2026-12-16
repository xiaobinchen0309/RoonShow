#!/bin/bash
set -e

APP_NAME="RoonShow"
PKG_NAME="roonshow"
VERSION="0.1.0"
ARCH="arm64"
SERVICE_NAME="roonshow.service"
INSTALL_DIR="/opt/${PKG_NAME}"
PAYLOAD_DIR="install_payload"
OUT_TAR="${PKG_NAME}_${VERSION}_${ARCH}.tar.gz"

echo "========================================================================="
echo "⚙️  ARM64 机顶盒 - RoonShow [自带一键安装/卸载与开机自启] 交付包构建"
echo "========================================================================="

PROJECT_DIR=$(cd "$(dirname "$0")"; pwd)
cd "$PROJECT_DIR"

# 1. 清理历史构建产物
echo "[1/4] 清理历史打包产物..."
rm -rf build/ dist/ *.spec "${PAYLOAD_DIR}/" "${OUT_TAR}"

# 2. 使用 PyInstaller (--onedir) 封装 RoonShow（保留 PIL 与 roonapi，打包 assets）
echo "[2/4] 使用 PyInstaller (--onedir) 封装 ${APP_NAME}..."
pyinstaller --onedir \
  --name "${APP_NAME}" \
  --noconfirm \
  --clean \
  --collect-all "roonapi" \
  --exclude-module "tkinter" \
  --exclude-module "matplotlib" \
  --exclude-module "unittest" \
  --add-data "assets:assets" \
  main.py

# 3. 组装交付目录与安装/卸载/自启脚本
echo "[3/4] 组装带有开机自启与双向安装/卸载逻辑的交付目录..."
mkdir -p "${PAYLOAD_DIR}/app_files"
cp -r "dist/${APP_NAME}/"* "${PAYLOAD_DIR}/app_files/"

# 3.1 生成一键安装脚本 setup.sh
cat > "${PAYLOAD_DIR}/setup.sh" << INNER_EOF
#!/bin/bash
set -e

APP_NAME="${APP_NAME}"
PKG_NAME="${PKG_NAME}"
SERVICE_NAME="${SERVICE_NAME}"
INSTALL_DIR="${INSTALL_DIR}"

echo "========================================================================="
echo "⚙️  正在安装 \${APP_NAME} 至 ARM64 机顶盒..."
echo "========================================================================="

echo "[1/4] 部署程序文件至 \${INSTALL_DIR}..."
sudo mkdir -p "\${INSTALL_DIR}"
# 升级安装时先停止旧服务，避免二进制文件被占用
sudo systemctl stop "\${SERVICE_NAME}" 2>/dev/null || true
sudo cp -rf app_files/* "\${INSTALL_DIR}/"

# 部署卸载脚本到安装目录，方便随时在安装目录执行卸载
sudo cp -f uninstall.sh "\${INSTALL_DIR}/"
sudo chmod +x "\${INSTALL_DIR}/\${APP_NAME}" "\${INSTALL_DIR}/uninstall.sh"

# 创建命令行快捷启动入口（默认使用 linuxfb 帧缓冲输出）
sudo bash -c "cat > /usr/local/bin/\${PKG_NAME} << 'BIN_EOF'
#!/bin/bash
set -e
cd \"/opt/roonshow\"
exec \"/opt/roonshow/RoonShow\" -platform linuxfb \"\\\$@\"
BIN_EOF"
sudo chmod 755 "/usr/local/bin/\${PKG_NAME}"

echo "[2/4] 检查中文字体依赖（防止大屏中文方块乱码）..."
if command -v fc-list >/dev/null 2>&1; then
  if [ -z "\$(fc-list :lang=zh)" ]; then
    echo "⚠️  未检测到系统中文字体，建议运行: sudo apt update && sudo apt install -y fonts-wqy-microhei fontconfig && sudo fc-cache -fv"
  fi
fi

echo "[3/4] 配置 Systemd 开机自启服务（锁定 -platform linuxfb 物理屏幕输出）..."
sudo bash -c "cat > /etc/systemd/system/\${SERVICE_NAME} << 'SYS_EOF'
[Unit]
Description=RoonShow Big Screen Controller Service
After=network-online.target sound.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/roonshow
Environment=LANG=C.UTF-8
ExecStart=/opt/roonshow/RoonShow -platform linuxfb
Restart=always
RestartSec=2s

[Install]
WantedBy=multi-user.target
SYS_EOF"

echo "[4/4] 重载 Systemd 并启动 \${APP_NAME}..."
sudo systemctl daemon-reload
sudo systemctl enable "\${SERVICE_NAME}"
sudo systemctl restart "\${SERVICE_NAME}"

echo "========================================================================="
echo "✅ 安装完成！\${APP_NAME} 已启用开机自启并在当前屏幕拉起。"
echo "📌 查看运行状态: sudo systemctl status \${SERVICE_NAME}"
echo "📌 停止后台服务: sudo systemctl stop \${SERVICE_NAME}"
echo "📌 彻底卸载清理: sudo \${INSTALL_DIR}/uninstall.sh"
echo "========================================================================="
exit 0
INNER_EOF

# 3.2 生成一键完全卸载脚本 uninstall.sh
cat > "${PAYLOAD_DIR}/uninstall.sh" << UN_EOF
#!/bin/bash
set -e

APP_NAME="${APP_NAME}"
PKG_NAME="${PKG_NAME}"
SERVICE_NAME="${SERVICE_NAME}"
INSTALL_DIR="${INSTALL_DIR}"

echo "========================================================================="
echo "🧹 正在执行 \${APP_NAME} 全自动一键卸载与系统痕迹清理..."
echo "========================================================================="

echo "[1/3] 停止并注销 Systemd 开机自启服务..."
sudo systemctl stop "\${SERVICE_NAME}" 2>/dev/null || true
sudo systemctl disable "\${SERVICE_NAME}" 2>/dev/null || true
sudo rm -f "/etc/systemd/system/\${SERVICE_NAME}"
sudo systemctl daemon-reload

echo "[2/3] 清理程序安装目录与命令快捷入口..."
sudo rm -f "/usr/local/bin/\${PKG_NAME}"
if [ -d "\${INSTALL_DIR}" ]; then
  sudo find "\${INSTALL_DIR}" -delete 2>/dev/null || true
fi

echo "[3/3] 核验卸载结果..."
if [ ! -f "/etc/systemd/system/\${SERVICE_NAME}" ] && [ ! -d "\${INSTALL_DIR}" ]; then
  echo "========================================================================="
  echo "🎉 卸载成功！开机自启服务与所有程序文件已彻底清理干净。"
  echo "========================================================================="
else
  echo "❌ 卸载异常：仍有残留文件，请手动检查 \${INSTALL_DIR}"
  exit 1
fi
exit 0
UN_EOF

chmod +x "${PAYLOAD_DIR}/setup.sh" "${PAYLOAD_DIR}/uninstall.sh"

# 4. 封装最终 tar.gz 交付包
echo "[4/4] 封装最终 ARM64 交付压缩包..."
cd "${PAYLOAD_DIR}"
tar -czf "../${OUT_TAR}" app_files setup.sh uninstall.sh
cd ..

# 清理临时组装目录
rm -rf "${PAYLOAD_DIR}"

echo "========================================================================="
echo "🎉 ARM64 机顶盒交付包构建完成！"
echo "📦 产物路径: ${PROJECT_DIR}/${OUT_TAR}"
echo "👉 部署命令: tar -xzf ${OUT_TAR} && ./setup.sh"
echo "========================================================================="