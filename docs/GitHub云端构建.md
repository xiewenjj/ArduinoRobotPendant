# GitHub 云端构建与下载

本项目使用 GitHub Actions 在 Windows 云端编译，不要求本机安装 Python、PyInstaller、Arduino IDE 或 ESP32 工具链。

## 首次启用（只需一次）

当前 GitHub 连接已创建仓库 `xiewenjj/ArduinoRobotPendant` 并加入工作流，但连接端不支持把本机 ZIP 二进制直接写入 GitHub。请手动把 `ArmTwin_Studio_source.zip` 上传到仓库根目录一次：

1. 打开 <https://github.com/xiewenjj/ArduinoRobotPendant>。
2. 选择 **Add file → Upload files**。
3. 将 `ArmTwin_Studio_source.zip` 放在仓库根目录并提交到 `main`。
4. 上传提交后会自动启动 `Build ArmTwin Studio`。

## 下载云构建产物

打开 <https://github.com/xiewenjj/ArduinoRobotPendant/actions>，进入最新一次成功的 `Build ArmTwin Studio` 运行记录，在页面底部下载 `ArmTwin-Studio-Windows-ESP32S3-N16R8`。

压缩包包含：

- `pc/ArmTwinStudio.exe`：Windows 10/11 上位机。
- `pc/config.json`：机械臂尺寸、关节范围和初始姿态配置。
- `firmware/*.bin`：ESP32-S3-N16R8 固件。
- `docs/`：接线、通信和 PLC 等待说明。
- `ArmTwin_Studio_source.zip`：完整工程源码。

## 编译目标

- 开发板：ESP32-S3-N16R8（ESP32S3 Dev Module）。
- Flash：16MB。
- PSRAM：8MB OPI。
- Arduino-ESP32：3.3.13。
- W5500：MISO=GPIO2、MOSI=GPIO1、CS=GPIO7、SCLK=GPIO6。
- PCA9685：SDA=GPIO8、SCL=GPIO9。

注意：Actions 构建成功代表源码通过 CI 编译与测试，不代表实体 W5500 网络、舵机方向、机械限位、机械臂工作空间或 PLC 参数已经实机验收。
