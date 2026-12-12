# ArmTwin Studio — 机械臂数字孪生上位机

这是一个面向 **ESP32-S3-N16R8 + W5500 + PCA9685** 五舵机机械臂的 v0.1.2 基础工程，包含 Windows 上位机、ESP32 固件、TCP 指令协议和 PLC Modbus TCP 等待功能。实机尚未验证，详见 `TEST_REPORT.md`。

## 工程目录

- `pc/robot_arm_studio.py`：Windows 桌面上位机，Tkinter 图形界面。
- `pc/kinematics.py`：机械臂正运动学和数字孪生绘制数据。
- `pc/robot_link.py`：上位机到 ESP32 的 TCP 通信。
- `pc/network_config.py`：Wi-Fi / W5500 网络参数默认值、保存格式和校验。
- `pc/program_runner.py`：MoveJ、夹爪、延时和 PLC 等待程序执行。
- `pc/modbus_tcp.py`：标准库实现的 Modbus TCP 读取客户端。
- `esp32/ArmTwinController/ArmTwinController.ino`：ESP32-S3 控制固件。
- `docs/`：接线、编译、网络、PLC 和安全说明。
- `examples/pick_and_place_demo.json`：示例程序。

## 硬件引脚（ESP32-S3-N16R8）

| 模块 | 信号 | GPIO / 通道 |
|---|---|---:|
| W5500 | MISO / MOSI / CS / SCLK | 2 / 1 / 7 / 6 |
| PCA9685 | SDA / SCL | 8 / 9 |
| PCA9685 | 底座 / 肩部 / 肘部 / 腕部 / 夹爪 | CH0 / CH1 / CH2 / CH3 / CH4 |

N16R8 编译配置：16MB Flash、OPI PSRAM。

## Windows 上位机运行

Windows 10/11 安装 Python 3.10 或更高版本，并确保安装时勾选 Tcl/Tk（官方 Python 安装包通常自带）。不需要安装 PySide、Qt、NumPy 或其他第三方 Python 包。

双击 `pc/run_windows.bat`，或在命令行运行：

```bat
cd pc
python robot_arm_studio.py
```

如需打包成单文件 EXE，可运行 `pc/build_exe.bat`。该脚本会安装 PyInstaller，并输出 `pc/dist/ArmTwinStudio.exe`。首次打包需要联网下载 PyInstaller。

## GitHub 云端编译

仓库：`https://github.com/xiewenjj/ArduinoRobotPendant`。GitHub 仓库已配置 Actions 工作流。首次使用请将 `ArmTwin_Studio_source.zip` 上传到仓库根目录并提交到 `main`；之后每次更新这个源码包都会自动构建 Windows EXE 与 ESP32-S3-N16R8 固件。下载位置：GitHub → Actions → 最新 `Build ArmTwin Studio` 运行记录 → Artifacts。

## 网络连接

ESP32 固件同时开放 Wi-Fi 热点和 W5500 有线网络两个 TCP 接入方式，端口均为 `5000`。首次启动默认使用 Wi-Fi 热点 `ArmTwin-ESP32` / `ArmTwin123`、热点 IP `192.168.4.1`；W5500 默认静态地址为 `192.168.1.177`。这些地址和 Wi-Fi 名称/密码都不再写死在上位机界面中。

点击上位机左侧 **网络设置（Wi-Fi / W5500）** 可以修改 Wi-Fi SSID、密码、热点 IP、网关、子网掩码，以及 W5500 的静态 IP、网关、子网掩码、DNS，并可为 W5500 开启 DHCP。**仅保存到电脑**会更新 EXE 同目录的 `config.json`；**写入控制器并重启**会将设置写入 ESP32 NVS，断电后仍然保留。修改后需按新 SSID/密码或新 IP 重新连接。Wi-Fi 热点和 W5500 仍使用同一个 TCP 命令服务，不会产生两套机械臂状态。

详细步骤见 `docs/网络设置说明.md`。如果 W5500 选择 DHCP，可先通过 Wi-Fi 热点连接设备，再查看状态中的 W5500 地址，之后切换至 W5500 连接。

## 重要限制

1. 本工程的数字孪生根据 ESP32 当前下发/插补的角度绘制。普通舵机和 PCA9685 本身不提供关节角度反馈，因此它**不是编码器实测姿态**。需要真实闭环数字孪生时，每个关节需增加编码器/电位器/总线舵机反馈，并扩展反馈协议。
2. 连杆长度和伺服脉宽只是初始参数。必须根据真实机械臂尺寸、舵机型号、安装零位和安全行程校准，不能直接把示例角度视为真实工作空间。
3. `STOP` 是软件停止，不是安全急停。必须保留硬件急停和伺服电源切断回路；调试时先拆除夹爪负载、降低舵机速度并让机械臂处于安全位置。
4. 首次上电后需确认工作空间安全，再从上位机执行“回零位”让控制器输出预置姿态 PWM；未同步姿态时程序运行按钮会被拦截。
5. 首版 PLC 等待在 Windows 上位机读取 Modbus TCP。PLC 必须启用 Modbus TCP 服务，且 PC 能访问 PLC 的 IP/端口。地址采用 Modbus PDU 的 0 起始地址。

详见 `docs/快速开始与接线.md`、`docs/通信协议与PLC等待.md`。
