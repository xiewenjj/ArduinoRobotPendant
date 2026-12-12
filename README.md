# ArmTwin Studio — 机械臂数字孪生上位机

ArmTwin Studio v0.1.2 是面向 **ESP32-S3-N16R8、W5500 和 PCA9685 五舵机机械臂**的上位机与控制器基础工程，包含 Windows 桌面上位机、ESP32 固件、TCP 指令协议、Wi-Fi / W5500 双网络接入，以及 PLC Modbus TCP 等待功能。当前版本尚未完成真实机械臂实机验证，测试范围和限制见 `TEST_REPORT.md`。

本仓库同时作为 GitHub Actions 云端构建入口。目标硬件为 ESP32-S3-N16R8（16MB Flash、8MB OPI PSRAM）。

## 工程目录

- `pc/robot_arm_studio.py`：Windows 桌面上位机，提供机械臂数字孪生、控制及程序操作界面。
- `pc/kinematics.py`：机械臂正运动学和数字孪生绘制数据。
- `pc/robot_link.py`：上位机与 ESP32 之间的 TCP 通信。
- `pc/network_config.py`：Wi-Fi / W5500 网络参数默认值、保存格式和校验。
- `pc/program_runner.py`：MoveJ、夹爪、延时和 PLC 等待程序执行。
- `pc/modbus_tcp.py`：基于 Python 标准库的 Modbus TCP 读取客户端。
- `esp32/ArmTwinController/ArmTwinController.ino`：ESP32-S3 控制固件。
- `docs/`：接线、编译、网络、PLC 通信和安全说明。
- `examples/pick_and_place_demo.json`：示例程序。

## 硬件引脚（ESP32-S3-N16R8）

| 模块 | 信号 | GPIO / 通道 |
|---|---|---:|
| W5500 | MISO / MOSI / CS / SCLK | 2 / 1 / 7 / 6 |
| PCA9685 | SDA / SCL | 8 / 9 |
| PCA9685 | 底座 / 肩部 / 肘部 / 腕部 / 夹爪 | CH0 / CH1 / CH2 / CH3 / CH4 |

编译目标配置为 ESP32-S3-N16R8：16MB Flash、OPI PSRAM。接线前请再次核对开发板实际引脚标识及模块供电要求。

## Windows 上位机运行

Windows 10 / 11 安装 Python 3.10 或更高版本，并确保安装时包含 Tcl/Tk。运行方式：

```bat
cd pc
python robot_arm_studio.py
```

也可以双击 `pc/run_windows.bat` 启动。需要打包 Windows 单文件 EXE 时，可运行 `pc/build_exe.bat`；生成文件位于 `pc/dist/ArmTwinStudio.exe`。首次打包需要联网安装 PyInstaller。

## GitHub Actions 云端编译

GitHub 仓库：<https://github.com/xiewenjj/ArduinoRobotPendant>

仓库 Actions 工作流使用源码压缩包 `ArmTwin_Studio_source.zip` 作为构建输入。首次使用时，将该 ZIP 上传到仓库根目录并提交到 `main` 分支；后续更新源码包后再次提交，即可触发自动构建。也可以在 GitHub 仓库的 **Actions** 页面手动运行构建工作流。

构建完成后，进入 **Actions → 最新一次 Build ArmTwin Studio 运行记录 → Artifacts** 下载构建产物。Windows 上位机和 ESP32 固件的构建结果以该次工作流实际产物为准。

## Wi-Fi / W5500 网络设置

ESP32 固件提供 Wi-Fi 热点和 W5500 有线网络两种 TCP 接入方式，命令端口均为 `5000`。默认网络参数如下：

| 网络 | 默认参数 |
|---|---|
| ESP32 Wi-Fi 热点 | SSID：`ArmTwin-ESP32`；密码：`ArmTwin123`；IP：`192.168.4.1` |
| W5500 有线网络 | 静态 IP：`192.168.1.177`；网关：`192.168.1.1`；子网掩码：`255.255.255.0` |

在上位机左侧打开 **网络设置（Wi-Fi / W5500）**，可以修改 Wi-Fi 热点 SSID、密码、IP、网关和子网掩码，也可以修改 W5500 的静态 IP、网关、子网掩码、DNS，或启用 DHCP。

- **仅保存到电脑**：保存到上位机程序目录中的 `config.json`，供上位机后续连接时使用。
- **写入控制器并重启**：将网络配置保存到 ESP32 NVS，控制器重启后生效，断电后仍会保留。

修改控制器网络参数后，上位机需要使用新的 Wi-Fi 名称 / 密码或新的网络地址重新连接。W5500 使用 DHCP 时，可以先通过 Wi-Fi 连接控制器，再查看状态中的 W5500 动态地址，然后切换到有线网络连接。Wi-Fi 和 W5500 共用同一套 TCP 命令服务及机械臂状态。

详细操作见 `docs/网络设置说明.md`。

## 使用限制与安全说明

1. 数字孪生根据控制器下发或插补的角度绘制。普通舵机和 PCA9685 本身不提供关节角度反馈，因此显示姿态不等同于编码器实测姿态。若需要真实闭环反馈，需为关节增加编码器、电位器或支持反馈的总线舵机，并扩展反馈协议。
2. 连杆长度、伺服脉宽和关节零位属于初始参数。投入运行前，必须按真实机械臂尺寸、舵机型号、安装零位及安全行程校准。
3. `STOP` 属于软件停止指令，不是安全急停。机械臂必须保留独立的硬件急停和伺服电源切断回路。初次调试应降低速度、移除不必要负载，并确保运动范围内无人及无障碍物。
4. 首次上电后，先确认机械臂处于安全位置，再执行上位机的回零操作，使控制器输出预置姿态 PWM。姿态尚未同步时，程序运行操作会受到保护限制。
5. PLC 等待功能由 Windows 上位机读取 Modbus TCP 数据。PLC 需启用 Modbus TCP 服务，且 PC 能访问 PLC 的 IP 地址和端口。寄存器地址按 Modbus PDU 的 0 起始地址处理。

更多内容请参阅 `docs/快速开始与接线.md`、`docs/通信协议与PLC等待.md` 和 `TEST_REPORT.md`。
