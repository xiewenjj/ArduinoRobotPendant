# ArmTwin Studio — ESP32-S3-N16R8 机械臂数字孪生上位机

本仓库为 ArmTwin Studio v0.1.1 的 GitHub Actions 云构建入口，目标硬件为 ESP32-S3-N16R8，包含 Windows 上位机、ESP32 固件、W5500/Wi-Fi TCP 接入、PCA9685 五舵机控制和 PLC Modbus TCP 等待功能。

## 硬件引脚

| 模块 | 引脚 / 通道 |
|---|---|
| W5500 | MISO=GPIO2，MOSI=GPIO1，CS=GPIO7，SCLK=GPIO6 |
| PCA9685 | SDA=GPIO8，SCL=GPIO9 |
| 底座 / 肩部 / 肘部 / 腕部 / 夹爪 | CH0 / CH1 / CH2 / CH3 / CH4 |

开发板目标：ESP32-S3-N16R8，16MB Flash、8MB OPI PSRAM。

## 首次启用云构建（只需一次）

由于 GitHub 连接当前不支持把本地 ZIP 二进制直接上传到仓库，源码包需要手动添加一次：

1. 下载本工程源码包：[ArmTwin_Studio_source.zip](https://github.com/xiewenjj/ArduinoRobotPendant/actions)（首次请从本次对话附件下载）。
2. 打开本仓库的 Code 页面：<https://github.com/xiewenjj/ArduinoRobotPendant>。
3. 点击 **Add file → Upload files**，把 `ArmTwin_Studio_source.zip` 上传到仓库根目录，提交到 `main`。
4. 上传后会自动启动 Windows 云构建；无需在本机安装 Python、PyInstaller、Arduino IDE 或 ESP32 工具链。

> 未将 `ArmTwin_Studio_source.zip` 上传到仓库之前，Actions 构建任务会保持跳过状态，不会生成虚假的空产物。

## 云构建产物

打开 <https://github.com/xiewenjj/ArduinoRobotPendant/actions>，进入最新一次成功的 `Build ArmTwin Studio` 运行记录，在 Artifacts 下载 `ArmTwin-Studio-Windows-ESP32S3-N16R8`。压缩包包含：

- `pc/ArmTwinStudio.exe)：Windows 上位机。
- `pc/config.json)：机械臂尺寸、关节范围与初始姿态配置。
- `firmware/*.bin)：ESP32-S3-N16R8 固件。
- `docs/`：接线、通信协议及 PLC 等待说明。
- `ArmTwin_Studio_source.zip`：完整源工程。

构建会先运行 Python 核心测试，再打包 Windows EXE，最后用 Arduino-ESP32 3.3.13 编译 ESP32-S3 固件。推送源码压缩包后自动执行，也可以在 Actions 页面手动运行。

## 网络默认值

- ESP32 Wi-Fi AP：SSID `ArmTwin-ESP32`，密码 `ArmTwin123`，TCP 地址 `192.168.4.1:5000`。
- W5500：静态地址 `192.168.1.177:5000`。
- PLC Modbus TCP：由 Windows 上位机读取，默认端口 502。

## 注意

舵机脉宽、方向、零位、机械限位和连杆尺寸仍需按实际机械臂校准。软件构建成功不等于实体机械臂验收。必须使用合适的独立舵机电源、共地连接，并保留硬件急停和舵机电源切断回路。