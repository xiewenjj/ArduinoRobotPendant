# ArmTwin Studio — ESP32-S3-N16R8 机械臂数字孪生上位机

本仓库为 ArmTwin Studio v0.1.2 的 GitHub Actions 云构建入口，目标硬件为 ESP32-S3-N16R8，包含 Windows 上位机、ESP32 固件、W5500/Wi-Fi 双网络接入、PCA9685 五舵机控制和 PLC Modbus TCP 等待功能。

## 硬件引脚

| 模块 | 引脚 / 通道 |
|---|---|
| W5500 | MISO=GPIO2，MOSI=GPIO1，CS=GPIO7，SCLK=GPIO6 |
| PCA9685 | SDA=GPIO8，SCL=GPIO9 |
| 底座 / 肩部 / 肘部 / 腕部 / 夹爪 | CH0 / CH1 / CH2 / CH3 / CH4 |

开发板目标：ESP32-S3-N16R8，16MB Flash、8MB OPI PSRAM。

## 网络参数可在上位机自由修改

打开左侧 **网络设置（Wi-Fi / W5500）**，可分别修改：

- ESP32 Wi-Fi 热点：SSID、密码、热点 IP、网关、子网掩码。
- W5500 有线网络：静态 IP、网关、子网掩码、DNS，或启用 DHCP。

**仅保存到电脑**会更新 EXE 同目录的 `config.json`；**写入控制器并重启**会把参数存入 ESP32 NVS，断电后仍保留。变更完成后，使用新 SSID/密码或 IP 重新连接。W5500 使用 DHCP 时，可先经 Wi-Fi 连上设备，从状态信息查看动态地址，再切换到 W5500。

## 首次启用云构建（只需一次）

将最新版 `ArmTwin_Studio_source.zip` 上传到仓库根目录：

1. 下载本次对话提供的 `ArmTwin_Studio_source.zip`。
2. 打开本仓库 Code 页面：<https://github.com/xiewenjj/ArduinoRobotPendant>。
3. 点击 **Add file → Upload files**，上传 ZIP 并提交到 `main`。

上传或更新根目录 ZIP 后会自动启动 Windows 云构建；也可以从 Actions 页面手动触发。无需在本机安装 Python、PyInstaller、Arduino IDE 或 ESP32 工具链。

## 云构建产物

打开 <https://github.com/xiewenjj/ArduinoRobotPendant/actions>，进入最新一次成功的 `Build ArmTwin Studio` 运行记录，在 Artifacts 下载 `ArmTwin-Studio-Windows-ESP32S3-N16R8`。压缩包包含：

- `pc/ArmTwinStudio.exe)：Windows 上位机。
- `pc/config.json)：机械臂尺寸、关节范围、初始姿态与网络默认参数。
- `firmware/*.bin)：ESP32-S3-N16R8 固件。
- `docs/`：接线、网络设置、通信协议及 PLC 等待说明。
- `ArmTwin_Studio_source.zip`：完整源工程。

构建先运行 Python 核心测试，再打包 Windows EXE，最后使用 Arduino-ESP32 3.3.13 编译 ESP32-S3 固件。

## 默认网络参数

- Wi-Fi AP：SSID `ArmTwin-ESP32`，密码 `ArmTwin123`，默认地址 `192.168.4.1:5000`。
- W5500：默认静态地址 `192.168.1.177:5000`。
- 两个接口共用 TCP 端口 5000。

## 安全与实机验证

舵机脉宽、方向、零位、机械限位和连杆尺寸必须按实际机械臂校准。网络设置应用时设备会自动重启，旧连接会断开；请先停止机械臂并确认能够重新接入。CI 编译成功不等于实体机械臂验收。必须使用合适的独立舵机电源、共地连接，并保留硬件急停和舵机电源切断回路。