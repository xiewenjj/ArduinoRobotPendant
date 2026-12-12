# ArmTwin Studio — ESP32-S3-N16R8 机械臂数字孪生上位机

本仓库提供 Windows 机械臂上位机、ESP32-S3-N16R8 控制固件、PCA9685 舵机输出、W5500 与 Wi-Fi 双网络接入，以及 PLC Modbus TCP 等待/继续程序功能。

## 硬件映射

| 模块 | 引脚 / 通道 |
|---|---|
| W5500 | MISO=GPIO2, MOSI=GPIO1, CS=GPIO7, SCLK=GPIO6 |
| PCA9685 | SDA=GPIO8, SCL=GPIO9 |
| 底座 / 肩部 / 肘部 / 腕部 / 夹爪 | CH0 / CH1 / CH2 / CH3 / CH4 |

开发板目标：ESP32-S3-N16R8，16MB Flash、8MB OPI PSRAM。

## GitHub 云端编译

推送到 `main` 或在 Actions 页面手动触发 `Build ArmTwin Studio`，会在 Windows 云端构建：

- `ArmTwinStudio.exe`：Windows 桌面上位机。
- ESP32-S3-N16R8 Arduino 固件二进制文件。
- 接线、通信及 PLC 等待说明。
- 完整源码压缩包。

下载地址：<https://github.com/xiewenjj/ArduinoRobotPendant/actions>

进入最新成功的工作流运行记录，在 Artifacts 区下载 `ArmTwin-Studio-Windows-ESP32S3-N16R8`。

## 源码包

完整工程位于仓库文件 `ArmTwin_Studio_source.zip`。解压后运行 `ArmTwin_Studio/pc/run_windows.bat` 即可启动 Python 源码版上位机；在 Windows 云端构建后也可直接使用 EXE。

## 网络默认参数

- Wi-Fi AP：SSID `ArmTwin-ESP32`，密码 `ArmTwin123`，控制器地址 `192.168.4.1:5000`。
- W5500：静态地址 `192.168.1.177:5000`。
- PLC Modbus TCP 等待由 Windows 上位机读取，默认端口 502。

## 注意

此工程尚需在实际机械臂上校准每个舵机的脉宽、角度方向、零位、机械限位和连杆尺寸。CI 编译成功只代表软件构建通过，不等于实体机械臂验收。调试时必须使用独立舵机电源、共地，并保留硬件急停/电源切断回路。
