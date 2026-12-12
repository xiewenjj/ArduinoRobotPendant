"""ArmTwin Studio - desktop control and digital twin for an ESP32/PCA9685 arm.

Python standard library only. Tested for syntax on Python 3.11+.
"""
from __future__ import annotations

import json
import math
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from kinematics import forward_kinematics
from program_runner import ProgramRunner
from robot_link import RobotLink
from network_config import DEFAULT_NETWORK_CONFIG, normalize_network_config, validate_network_config

APP_TITLE = "ArmTwin Studio | 机械臂数字孪生控制系统"
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
DEFAULT_CONFIG = {
    "port": 5000,
    "home": [90, 90, 90, 90, 45],
    "limits": [[0, 180], [0, 180], [0, 180], [0, 180], [0, 180]],
    "geometry": {"base_height": 75, "upper_arm": 145, "forearm": 125, "wrist_link": 75, "gripper_length": 45},
    "grip_open": 130,
    "grip_close": 35,
    "network": DEFAULT_NETWORK_CONFIG,
}
JOINT_NAMES = ["底座旋转", "肩部俯仰", "肘部俯仰", "腕部俯仰", "夹爪开合"]
JOINT_SHORT = ["J1 底座", "J2 肩部", "J3 肘部", "J4 腕部", "J5 夹爪"]
COLORS = {
    "bg": "#eef1f4", "panel": "#ffffff", "line": "#d4dbe2", "text": "#23313f",
    "muted": "#667584", "accent": "#d52b1e", "accent_dark": "#a71f16",
    "green": "#16865b", "amber": "#c47c16", "blue": "#2673b8", "sidebar": "#253746",
}


def load_config() -> dict:
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            config.update(data)
            if isinstance(data.get("geometry"), dict):
                config["geometry"] = {**DEFAULT_CONFIG["geometry"], **data["geometry"]}
            config["network"] = normalize_network_config(data.get("network"))
    except (OSError, json.JSONDecodeError):
        pass
    return config


class DigitalTwinCanvas(tk.Canvas):
    """Interactive orthographic 3D view rendered with Tk Canvas primitives."""
    def __init__(self, master, config, **kwargs):
        kwargs.setdefault("background", "#f8fafb")
        kwargs.setdefault("highlightthickness", 0)
        super().__init__(master, **kwargs)
        self.config_data = config
        self.joints = list(config["home"])
        self.yaw = math.radians(34)
        self.elevation = math.radians(24)
        self.scale = 1.0
        self._drag = None
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<ButtonPress-1>", self._start_drag)
        self.bind("<B1-Motion>", self._drag_view)
        self.bind("<MouseWheel>", self._zoom)
        self.bind("<Button-4>", lambda _e: self._zoom_step(1.1))
        self.bind("<Button-5>", lambda _e: self._zoom_step(0.9))
        self.redraw()

    def set_joints(self, joints):
        if len(joints) == 5:
            self.joints = [float(v) for v in joints]
            self.redraw()

    def _start_drag(self, event):
        self._drag = (event.x, event.y, self.yaw, self.elevation)

    def _drag_view(self, event):
        if not self._drag:
            return
        x0, y0, yaw0, elev0 = self._drag
        self.yaw = yaw0 + (event.x - x0) * 0.009
        self.elevation = max(math.radians(8), min(math.radians(75), elev0 + (event.y - y0) * 0.008))
        self.redraw()

    def _zoom(self, event):
        self._zoom_step(1.08 if event.delta > 0 else 0.92)

    def _zoom_step(self, factor):
        self.scale = max(0.45, min(1.9, self.scale * factor))
        self.redraw()

    def _project(self, point):
        x, y, z = point
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        xr = x * cy - y * sy
        yr = x * sy + y * cy
        ce, se = math.cos(self.elevation), math.sin(self.elevation)
        horizontal = yr * ce - z * se
        vertical = yr * se + z * ce
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        factor = min(w / 650.0, h / 520.0) * self.scale
        return (w * 0.51 + xr * factor, h * 0.78 - vertical * factor, horizontal)

    def _line3d(self, a, b, color, width=4, smooth=False):
        pa, pb = self._project(a), self._project(b)
        self.create_line(pa[0], pa[1], pb[0], pb[1], fill=color, width=width,
                         capstyle=tk.ROUND, joinstyle=tk.ROUND, smooth=smooth)

    def _circle3d(self, p, radius, fill, outline=None, width=1):
        px, py, _ = self._project(p)
        factor = min(self.winfo_width() / 650.0, self.winfo_height() / 520.0) * self.scale
        r = max(3, radius * factor)
        self.create_oval(px-r, py-r, px+r, py+r, fill=fill, outline=outline or fill, width=width)

    def redraw(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        self.create_text(18, 16, anchor="nw", text="3D DIGITAL TWIN  /  机械臂姿态", fill="#536574",
                         font=("Segoe UI", 9, "bold"))
        self.create_text(w - 18, 16, anchor="ne", text="拖动旋转 · 滚轮缩放", fill="#82909c",
                         font=("Segoe UI", 8))
        # Floor grid (XY plane)
        grid = range(-250, 251, 50)
        for value in grid:
            self._line3d((value, -250, 0), (value, 250, 0), "#e2e7eb", 1)
            self._line3d((-250, value, 0), (250, value, 0), "#e2e7eb", 1)
        # Coordinate triad
        self._line3d((0, 0, 2), (90, 0, 2), "#d94841", 3)
        self._line3d((0, 0, 2), (0, 90, 2), "#24946b", 3)
        self._line3d((0, 0, 2), (0, 0, 100), "#347fc1", 3)
        px, py, _ = self._project((96, 0, 2)); self.create_text(px, py, text="X", fill="#bd3832", font=("Segoe UI", 9, "bold"))
        px, py, _ = self._project((0, 96, 2)); self.create_text(px, py, text="Y", fill="#1d805d", font=("Segoe UI", 9, "bold"))
        px, py, _ = self._project((0, 0, 110)); self.create_text(px, py, text="Z", fill="#286ca6", font=("Segoe UI", 9, "bold"))

        g = self.config_data.get("geometry", DEFAULT_CONFIG["geometry"])
        points = forward_kinematics(self.joints,
            base_height=float(g["base_height"]), upper_arm=float(g["upper_arm"]),
            forearm=float(g["forearm"]), wrist_link=float(g["wrist_link"]),
            gripper_length=float(g["gripper_length"]))
        base_h = float(g["base_height"])
        # Pedestal
        pb = self._project((0, 0, 0)); pt = self._project((0, 0, base_h))
        r = max(13, 34 * min(w / 650.0, h / 520.0) * self.scale)
        self.create_oval(pb[0]-r, pb[1]-r*0.38, pb[0]+r, pb[1]+r*0.38,
                         fill="#8b969e", outline="#65737c", width=2)
        self.create_polygon(pb[0]-r, pb[1], pb[0]-r, pt[1], pt[0]-r, pt[1], pt[0]+r, pt[1],
                            pb[0]+r, pb[1], fill="#9da8b0", outline="#65737c", width=2)
        self.create_oval(pt[0]-r, pt[1]-r*0.38, pt[0]+r, pt[1]+r*0.38,
                         fill="#c0c9cf", outline="#65737c", width=2)
        # Links with dark outline then main body for a machined appearance.
        segments = [
            (points["shoulder"], points["elbow"], 19, "#9aa5ad", "#d5dde2"),
            (points["elbow"], points["wrist"], 16, "#7b8993", "#c6d0d7"),
            (points["wrist"], points["tool"], 12, "#687985", "#bcc8d0"),
        ]
        for a, b, width, edge, body in segments:
            self._line3d(a, b, edge, width + 5)
            self._line3d(a, b, body, width)
            self._line3d(a, b, "#eef2f4", max(2, width // 4))
        for name in ("shoulder", "elbow", "wrist", "tool"):
            self._circle3d(points[name], 12 if name != "tool" else 9, "#dce3e7", "#596a75", 2)
        self._line3d(points["tool"], points["jaw1"], "#d0a14d", 7)
        self._line3d(points["tool"], points["jaw2"], "#d0a14d", 7)
        self._line3d(points["jaw1"], points["tip"], "#b88329", 5)
        self._line3d(points["jaw2"], points["tip"], "#b88329", 5)
        # Current joint values label
        self.create_text(18, h - 18, anchor="sw",
            text="  |  ".join(f"J{i+1} {v:.0f}°" for i, v in enumerate(self.joints)),
            fill="#4c5b66", font=("Segoe UI", 9))


class ArmTwinApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.config = load_config()
        self.events: queue.Queue = queue.Queue()
        self.link = RobotLink(self.events)
        self.program_steps: list[dict] = []
        self.runner: ProgramRunner | None = None
        self.program_stop = threading.Event()
        self.joint_vars = [tk.DoubleVar(value=float(v)) for v in self.config["home"]]
        self._slider_after = None
        self._program_running = False
        self._link_ok = False
        self._pose_valid = False
        self._robot_moving = False
        self._last_status = "尚未连接"
        self._last_status_data: dict = {}

        self.root.title(APP_TITLE)
        self.root.geometry("1280x900")
        self.root.minsize(1100, 740)
        self.root.configure(bg=COLORS["bg"])
        self._setup_style()
        self._build_ui()
        self._network_mode_changed()
        self._set_joint_values(self.config["home"], send=False)
        self._load_example_program()
        self.root.after(80, self._drain_events)
        self.root.after(1200, self._poll_status)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Panel.TFrame", background=COLORS["panel"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI", 9))
        style.configure("Muted.Panel.TLabel", background=COLORS["panel"], foreground=COLORS["muted"], font=("Segoe UI", 8))
        style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI", 15, "bold"))
        style.configure("Section.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI", 10, "bold"))
        style.configure("TButton", font=("Segoe UI", 9), padding=(10, 6))
        style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"), padding=(11, 7),
                        foreground="white", background=COLORS["accent"])
        style.map("Accent.TButton", background=[("active", COLORS["accent_dark"]), ("disabled", "#bdc4ca")])
        style.configure("Stop.TButton", foreground="white", background="#596873", padding=(10, 6))
        style.configure("Treeview", rowheight=27, font=("Segoe UI", 9), background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#e7edf1", foreground="#435361")
        style.configure("TEntry", padding=4)
        style.configure("TCombobox", padding=4)

    def _panel(self, parent, **kwargs):
        return ttk.Frame(parent, style="Panel.TFrame", padding=12, **kwargs)

    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)
        # Header
        header = ttk.Frame(self.root, padding=(18, 10, 18, 10))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="ArmTwin", font=("Segoe UI", 19, "bold"), foreground=COLORS["accent"]).grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="机械臂数字孪生控制系统", style="Title.TLabel").grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.header_state = ttk.Label(header, text="● 离线", foreground=COLORS["muted"], font=("Segoe UI", 10, "bold"))
        self.header_state.grid(row=0, column=2, sticky="e", padx=(10, 14))
        ttk.Button(header, text="保存工程", command=self.save_program).grid(row=0, column=3, padx=3)
        ttk.Button(header, text="打开工程", command=self.open_program).grid(row=0, column=4, padx=3)

        workspace = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        workspace.grid(row=1, column=0, sticky="nsew")
        workspace.grid_columnconfigure(0, minsize=265, weight=0)
        workspace.grid_columnconfigure(1, weight=1)
        workspace.grid_columnconfigure(2, minsize=286, weight=0)
        workspace.grid_rowconfigure(0, weight=1)
        self._build_left_panel(workspace)
        self._build_viewport(workspace)
        self._build_right_panel(workspace)
        self._build_program_panel()
        self.status_bar = ttk.Frame(self.root, padding=(14, 5))
        self.status_bar.grid(row=3, column=0, sticky="ew")
        self.status_text = ttk.Label(self.status_bar, text="就绪 | 控制指令通过 TCP 发送至 ESP32", foreground=COLORS["muted"])
        self.status_text.pack(side="left")
        ttk.Label(self.status_bar, text="注意：数字孪生显示指令估算姿态，不是舵机编码器实测值", foreground=COLORS["amber"]).pack(side="right")

    def _build_left_panel(self, parent):
        frame = self._panel(parent)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        frame.grid_columnconfigure(0, weight=1)
        ttk.Label(frame, text="控制器连接", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        self.network_mode = tk.StringVar(value="Wi-Fi 热点")
        mode_row = ttk.Frame(frame, style="Panel.TFrame")
        mode_row.grid(row=1, column=0, sticky="ew", pady=(7, 4))
        ttk.Radiobutton(mode_row, text="Wi-Fi 热点", variable=self.network_mode, value="Wi-Fi 热点", command=self._network_mode_changed).pack(side="left")
        ttk.Radiobutton(mode_row, text="W5500 网口", variable=self.network_mode, value="W5500 网口", command=self._network_mode_changed).pack(side="left", padx=(7, 0))
        ttk.Label(frame, text="控制器 IP 地址", style="Muted.Panel.TLabel").grid(row=2, column=0, sticky="w", pady=(5, 1))
        self.host_var = tk.StringVar(value="192.168.4.1")
        self.host_entry = ttk.Entry(frame, textvariable=self.host_var)
        self.host_entry.grid(row=3, column=0, sticky="ew")
        ttk.Label(frame, text="TCP 端口", style="Muted.Panel.TLabel").grid(row=4, column=0, sticky="w", pady=(6, 1))
        self.port_var = tk.StringVar(value=str(self.config.get("port", 5000)))
        ttk.Entry(frame, textvariable=self.port_var, width=10).grid(row=5, column=0, sticky="w")
        connect_row = ttk.Frame(frame, style="Panel.TFrame")
        connect_row.grid(row=6, column=0, sticky="ew", pady=(9, 3))
        self.connect_button = ttk.Button(connect_row, text="连接机械臂", style="Accent.TButton", command=self.connect_robot)
        self.connect_button.pack(side="left", fill="x", expand=True)
        ttk.Button(connect_row, text="断开", command=self.link.disconnect).pack(side="left", padx=(6, 0))
        self.connect_info = ttk.Label(frame, text="Wi-Fi 热点连接参数可在网络设置中修改", style="Muted.Panel.TLabel", wraplength=235)
        self.connect_info.grid(row=7, column=0, sticky="w", pady=(3, 4))
        ttk.Button(frame, text="网络设置（Wi-Fi / W5500）", command=self.open_network_settings).grid(
            row=8, column=0, sticky="ew", pady=(0, 7))

        ttk.Separator(frame).grid(row=9, column=0, sticky="ew", pady=5)
        ttk.Label(frame, text="关节手动控制", style="Section.TLabel").grid(row=10, column=0, sticky="w", pady=(3, 7))
        self.axis_scales = []
        for idx, name in enumerate(JOINT_NAMES):
            row = ttk.Frame(frame, style="Panel.TFrame")
            row.grid(row=11 + idx, column=0, sticky="ew", pady=3)
            row.columnconfigure(0, weight=1)
            ttk.Label(row, text=JOINT_SHORT[idx], style="Panel.TLabel").grid(row=0, column=0, sticky="w")
            value_label = ttk.Label(row, text=f"{self.joint_vars[idx].get():.0f}°", style="Panel.TLabel", foreground=COLORS["blue"])
            value_label.grid(row=0, column=1, sticky="e")
            limits = self.config.get("limits", DEFAULT_CONFIG["limits"])[idx]
            scale = tk.Scale(row, from_=float(limits[0]), to=float(limits[1]), orient="horizontal", showvalue=False,
                             resolution=1, variable=self.joint_vars[idx], length=220, bd=0, highlightthickness=0,
                             background="white", troughcolor="#dce3e8", activebackground=COLORS["accent"],
                             command=lambda value, i=idx, label=value_label: self._axis_changed(i, value, label))
            scale.grid(row=1, column=0, columnspan=2, sticky="ew")
            self.axis_scales.append(scale)
        action_row = ttk.Frame(frame, style="Panel.TFrame")
        action_row.grid(row=16, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(action_row, text="回零位", command=self.move_home).pack(side="left", fill="x", expand=True)
        ttk.Button(action_row, text="读取状态", command=self.request_status).pack(side="left", fill="x", expand=True, padx=(6, 0))

    def _build_viewport(self, parent):
        frame = self._panel(parent)
        frame.grid(row=0, column=1, sticky="nsew", padx=4)
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        toolbar = ttk.Frame(frame, style="Panel.TFrame")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(toolbar, text="工作空间", style="Section.TLabel").pack(side="left")
        ttk.Label(toolbar, text="模型：4 轴关节 + 夹爪", style="Muted.Panel.TLabel").pack(side="left", padx=(14, 0))
        ttk.Button(toolbar, text="视角复位", command=self.reset_view).pack(side="right")
        self.twin = DigitalTwinCanvas(frame, self.config, highlightthickness=1, highlightbackground="#dce3e8")
        self.twin.grid(row=1, column=0, sticky="nsew")
        self.twin.grid_propagate(False)

    def _build_right_panel(self, parent):
        frame = self._panel(parent)
        frame.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        frame.grid_columnconfigure(0, weight=1)
        ttk.Label(frame, text="机械臂状态", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        self.robot_state_var = tk.StringVar(value="未连接")
        ttk.Label(frame, textvariable=self.robot_state_var, style="Panel.TLabel", foreground=COLORS["blue"], font=("Segoe UI", 11, "bold")).grid(row=1, column=0, sticky="w", pady=(8, 2))
        self.robot_detail_var = tk.StringVar(value="等待 ESP32 控制器连接")
        ttk.Label(frame, textvariable=self.robot_detail_var, style="Muted.Panel.TLabel", wraplength=245).grid(row=2, column=0, sticky="w")
        ttk.Separator(frame).grid(row=3, column=0, sticky="ew", pady=11)
        ttk.Label(frame, text="PLC Modbus TCP", style="Section.TLabel").grid(row=4, column=0, sticky="w")
        plc_fields = [("PLC IP", "plc_host", "192.168.1.10"), ("端口", "plc_port", "502"), ("站号 Unit ID", "plc_unit", "1")]
        self.plc_vars = {}
        for index, (label, key, value) in enumerate(plc_fields):
            label_row = 5 + index * 2
            ttk.Label(frame, text=label, style="Muted.Panel.TLabel").grid(row=label_row, column=0, sticky="w", pady=(5, 1))
            var = tk.StringVar(value=value)
            self.plc_vars[key] = var
            ttk.Entry(frame, textvariable=var).grid(row=label_row + 1, column=0, sticky="ew")
        ttk.Separator(frame).grid(row=11, column=0, sticky="ew", pady=11)
        ttk.Label(frame, text="等待信号说明", style="Section.TLabel").grid(row=12, column=0, sticky="w")
        ttk.Label(frame, text="程序中的 WAIT_PLC 指令会读取 PLC 的 Modbus TCP 数据。信号满足设定条件后，程序自动执行下一步。超时设为 0 表示一直等待。",
                  style="Muted.Panel.TLabel", wraplength=245, justify="left").grid(row=13, column=0, sticky="w", pady=(5, 8))
        ttk.Label(frame, text="支持：线圈 01 / 离散输入 02 / 保持寄存器 03 / 输入寄存器 04",
                  style="Muted.Panel.TLabel", wraplength=245).grid(row=14, column=0, sticky="w")
        ttk.Separator(frame).grid(row=15, column=0, sticky="ew", pady=11)
        ttk.Label(frame, text="程序运行", style="Section.TLabel").grid(row=16, column=0, sticky="w")
        self.program_status_var = tk.StringVar(value="程序空闲")
        ttk.Label(frame, textvariable=self.program_status_var, style="Panel.TLabel", wraplength=245).grid(row=17, column=0, sticky="w", pady=(5, 0))

    def _build_program_panel(self):
        panel = self._panel(self.root)
        panel.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 6))
        panel.grid_columnconfigure(0, weight=1)
        toolbar = ttk.Frame(panel, style="Panel.TFrame")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        ttk.Label(toolbar, text="机器人程序", style="Section.TLabel").pack(side="left")
        ttk.Button(toolbar, text="记录当前位置 MoveJ", command=self.add_move_step).pack(side="left", padx=(12, 4))
        ttk.Button(toolbar, text="夹爪打开", command=lambda: self.add_grip_step("open")).pack(side="left", padx=3)
        ttk.Button(toolbar, text="夹爪闭合", command=lambda: self.add_grip_step("close")).pack(side="left", padx=3)
        ttk.Button(toolbar, text="等待 PLC", command=self.add_wait_step).pack(side="left", padx=3)
        ttk.Button(toolbar, text="延时", command=self.add_delay_step).pack(side="left", padx=3)
        ttk.Button(toolbar, text="删除步骤", command=self.delete_step).pack(side="left", padx=3)
        ttk.Button(toolbar, text="清空", command=self.clear_program).pack(side="left", padx=3)
        self.run_button = ttk.Button(toolbar, text="▶ 运行程序", style="Accent.TButton", command=self.run_program)
        self.run_button.pack(side="right", padx=(4, 0))
        self.stop_button = ttk.Button(toolbar, text="■ 停止", style="Stop.TButton", command=self.stop_program, state="disabled")
        self.stop_button.pack(side="right", padx=4)
        columns = ("index", "name", "type", "parameters", "description")
        self.program_table = ttk.Treeview(panel, columns=columns, show="headings", height=5, selectmode="browse")
        headers = {"index": "序号", "name": "步骤名称", "type": "指令", "parameters": "参数", "description": "说明"}
        widths = {"index": 55, "name": 180, "type": 100, "parameters": 390, "description": 450}
        for col in columns:
            self.program_table.heading(col, text=headers[col])
            self.program_table.column(col, width=widths[col], anchor="w" if col not in ("index",) else "center")
        self.program_table.grid(row=1, column=0, sticky="ew")
        self.program_table.bind("<Double-1>", self.edit_step)

    def _network_mode_changed(self):
        network = normalize_network_config(self.config.get("network"))
        if self.network_mode.get() == "Wi-Fi 热点":
            self.host_var.set(network["wifi"]["ip"])
            self.connect_info.configure(
                text=f"SSID: {network['wifi']['ssid']}  |  IP: {network['wifi']['ip']}"
            )
        else:
            ethernet = network["ethernet"]
            self.host_var.set(ethernet["ip"] if not ethernet["dhcp"] else "")
            if ethernet["dhcp"]:
                current_ip = self._last_status_data.get("eth_ip", "")
                if current_ip and current_ip != "0.0.0.0":
                    self.host_var.set(current_ip)
                    self.connect_info.configure(text=f"W5500 DHCP 当前地址: {current_ip}")
                else:
                    self.connect_info.configure(text="W5500 使用 DHCP；先通过 Wi-Fi 连接读取设备分配的地址")
            else:
                self.connect_info.configure(text=f"W5500 静态 IP: {ethernet['ip']}（电脑需同网段）")

    def _persist_config(self):
        self.config["network"] = normalize_network_config(self.config.get("network"))
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = CONFIG_PATH.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(self.config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(CONFIG_PATH)

    def open_network_settings(self):
        current = normalize_network_config(self.config.get("network"))
        dialog = tk.Toplevel(self.root)
        dialog.title("网络设置 | ESP32-S3-N16R8")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("650x610")
        dialog.minsize(610, 570)
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)

        heading = ttk.Frame(dialog, padding=(16, 12, 16, 6))
        heading.grid(row=0, column=0, sticky="ew")
        ttk.Label(heading, text="网络参数", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(heading, text="可分别配置 ESP32 Wi-Fi 热点和 W5500 网口。保存到电脑后，需写入控制器才会改变设备端设置。",
                  wraplength=600).pack(anchor="w", pady=(4, 0))

        body = ttk.Frame(dialog, padding=(16, 4, 16, 10))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)
        fields: dict[str, tk.StringVar] = {}
        row_index = 0

        def section(title: str, note: str):
            nonlocal row_index
            ttk.Separator(body).grid(row=row_index, column=0, columnspan=2, sticky="ew", pady=(8, 6))
            row_index += 1
            ttk.Label(body, text=title, font=("Segoe UI", 10, "bold")).grid(
                row=row_index, column=0, columnspan=2, sticky="w")
            row_index += 1
            ttk.Label(body, text=note, foreground=COLORS["muted"], wraplength=590).grid(
                row=row_index, column=0, columnspan=2, sticky="w", pady=(2, 5))
            row_index += 1

        def add_entry(key: str, label: str, value: str, show: str | None = None):
            nonlocal row_index
            ttk.Label(body, text=label).grid(row=row_index, column=0, sticky="w", padx=(0, 12), pady=3)
            variable = tk.StringVar(value=value)
            fields[key] = variable
            ttk.Entry(body, textvariable=variable, show=show).grid(
                row=row_index, column=1, sticky="ew", pady=3)
            row_index += 1

        section("ESP32 Wi-Fi 热点", "手机或电脑连接此热点后，通过热点 IP 访问机械臂控制器。修改 SSID、密码或 IP 后，设备会重启。")
        add_entry("wifi.ssid", "热点名称 SSID", current["wifi"]["ssid"])
        add_entry("wifi.password", "热点密码（8–63 字节）", current["wifi"]["password"], show="*")
        add_entry("wifi.ip", "热点 IP 地址", current["wifi"]["ip"])
        add_entry("wifi.gateway", "网关", current["wifi"]["gateway"])
        add_entry("wifi.subnet", "子网掩码", current["wifi"]["subnet"])

        section("W5500 有线网络", "静态地址可自行设置；启用 DHCP 时，IP/网关/DNS 由路由器分配。")
        dhcp_var = tk.BooleanVar(value=current["ethernet"]["dhcp"])
        ttk.Checkbutton(body, text="W5500 自动获取地址（DHCP）", variable=dhcp_var).grid(
            row=row_index, column=0, columnspan=2, sticky="w", pady=3)
        row_index += 1
        add_entry("ethernet.ip", "W5500 IP 地址", current["ethernet"]["ip"])
        add_entry("ethernet.gateway", "W5500 网关", current["ethernet"]["gateway"])
        add_entry("ethernet.subnet", "W5500 子网掩码", current["ethernet"]["subnet"])
        add_entry("ethernet.dns", "W5500 DNS", current["ethernet"]["dns"])

        footer = ttk.Frame(dialog, padding=(16, 8, 16, 14))
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, text="注意：写入控制器将保存到 ESP32 非易失存储并自动重启。",
                  foreground=COLORS["amber"], wraplength=330).grid(row=0, column=0, sticky="w")

        def collect_and_save() -> dict:
            raw = {
                "wifi": {
                    "ssid": fields["wifi.ssid"].get(),
                    "password": fields["wifi.password"].get(),
                    "ip": fields["wifi.ip"].get(),
                    "gateway": fields["wifi.gateway"].get(),
                    "subnet": fields["wifi.subnet"].get(),
                },
                "ethernet": {
                    "dhcp": dhcp_var.get(),
                    "ip": fields["ethernet.ip"].get(),
                    "gateway": fields["ethernet.gateway"].get(),
                    "subnet": fields["ethernet.subnet"].get(),
                    "dns": fields["ethernet.dns"].get(),
                },
            }
            validated = validate_network_config(raw)
            self.config["network"] = validated
            self._persist_config()
            self._network_mode_changed()
            return validated

        def save_local():
            try:
                collect_and_save()
            except (OSError, ValueError) as exc:
                messagebox.showerror("网络参数错误", str(exc), parent=dialog)
                return
            self.status_text.configure(text="网络参数已保存到本机配置文件")
            dialog.destroy()

        def apply_device():
            try:
                validated = collect_and_save()
            except (OSError, ValueError) as exc:
                messagebox.showerror("网络参数错误", str(exc), parent=dialog)
                return
            if not self.link.connected:
                messagebox.showwarning("尚未连接控制器", "参数已保存到本机。请先通过设备当前网络连接控制器，再打开网络设置并选择“写入控制器”。", parent=dialog)
                dialog.destroy()
                return
            if self._program_running or self._robot_moving:
                messagebox.showwarning("机械臂仍在运行", "请先停止程序并确认机械臂完全停止，再修改网络参数。", parent=dialog)
                return
            confirmed = messagebox.askyesno(
                "确认修改控制器网络",
                "设置将写入 ESP32 并自动重启。\n\n重启后旧 Wi-Fi / W5500 地址可能失效，需要按新参数重新连接。\n\n请确保机械臂已停止且现场可以重新连接。继续吗？",
                parent=dialog,
            )
            if not confirmed:
                return
            payload = {"cmd": "SET_NETWORK_CONFIG", **validated}
            self.link.send(payload, expect_reply=False, timeout=4.0)
            self.status_text.configure(text="网络配置已发送；控制器保存后将自动重启，请使用新地址重新连接")
            dialog.destroy()

        ttk.Button(footer, text="取消", command=dialog.destroy).grid(row=0, column=1, padx=(5, 0))
        ttk.Button(footer, text="仅保存到电脑", command=save_local).grid(row=0, column=2, padx=(5, 0))
        ttk.Button(footer, text="写入控制器并重启", style="Accent.TButton", command=apply_device).grid(
            row=0, column=3, padx=(5, 0))

    def connect_robot(self):
        try:
            port = int(self.port_var.get())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("连接参数错误", "TCP 端口必须是 1 到 65535 之间的整数。")
            return
        host = self.host_var.get().strip()
        if not host:
            messagebox.showerror("连接参数错误", "请输入控制器 IP 地址。")
            return
        self.connect_button.configure(state="disabled", text="正在连接…")
        self.link.connect(host, port)

    def request_status(self):
        if not self.link.connected:
            self.status_text.configure(text="请先连接机械臂控制器")
            return
        self.link.send({"cmd": "GET_STATUS"}, expect_reply=False)

    def _poll_status(self):
        if self.link.connected and not self._program_running:
            self.link.send({"cmd": "GET_STATUS"}, expect_reply=False)
        self.root.after(1200, self._poll_status)

    def _axis_changed(self, index, value, label):
        label.configure(text=f"{float(value):.0f}°")
        self.twin.set_joints([v.get() for v in self.joint_vars])
        if self._program_running:
            return
        if self._slider_after is not None:
            self.root.after_cancel(self._slider_after)
        self._slider_after = self.root.after(280, self._send_manual_pose)

    def _send_manual_pose(self):
        self._slider_after = None
        if self.link.connected and not self._program_running:
            if not self._pose_valid:
                self.status_text.configure(text="机械臂姿态尚未同步；请先确认安全并执行“回零位”。")
                return
            self.link.send({"cmd": "MOVEJ", "joints": [round(v.get(), 1) for v in self.joint_vars], "speed": 75}, expect_reply=False)

    def _set_joint_values(self, values, send=False):
        safe_values = []
        for idx, value in enumerate(values):
            limits = self.config.get("limits", DEFAULT_CONFIG["limits"])[idx]
            safe_values.append(max(float(limits[0]), min(float(limits[1]), float(value))))
        for var, value in zip(self.joint_vars, safe_values):
            var.set(value)
        self.twin.set_joints(safe_values)
        if send and self.link.connected:
            self.link.send({"cmd": "MOVEJ", "joints": safe_values, "speed": 60}, expect_reply=False)

    def move_home(self):
        if self._program_running:
            messagebox.showwarning("程序运行中", "请先停止当前程序，再执行回零位。")
            return
        if not self.link.connected:
            self._set_joint_values(self.config["home"], send=False)
            self.status_text.configure(text="已将界面姿态设为预置值；连接控制器后再执行回零。")
            return
        if not messagebox.askyesno("回预置位", "机械臂将运动到预置姿态。请确认工作空间无障碍物，并确认舵机电源和机械结构安全。继续吗？"):
            return
        self.link.send({"cmd": "HOME", "speed": 30}, expect_reply=False)

    def reset_view(self):
        self.twin.yaw = math.radians(34)
        self.twin.elevation = math.radians(24)
        self.twin.scale = 1.0
        self.twin.redraw()

    def _step_description(self, step):
        kind = step.get("type")
        if kind == "MOVEJ":
            return " / ".join(f"{v:.0f}°" for v in step.get("joints", [])) + f"，速度 {step.get('speed', 60):g}°/s"
        if kind == "GRIP":
            return f"夹爪目标角度 {step.get('angle', 0):g}°"
        if kind == "DELAY":
            return f"延时 {step.get('seconds', 0):g} 秒"
        if kind == "WAIT_PLC":
            return (f"{step.get('host')}:{step.get('port')}，{step.get('data_type')}[{step.get('address')}] "
                    f"{step.get('operator')} {step.get('value')}，超时 {step.get('timeout')}s")
        return ""

    def _refresh_program_table(self):
        for item in self.program_table.get_children():
            self.program_table.delete(item)
        for idx, step in enumerate(self.program_steps, start=1):
            self.program_table.insert("", "end", iid=str(idx-1), values=(idx, step.get("name", ""), step.get("type", ""),
                                    self._step_description(step), step.get("note", "")))

    def add_move_step(self):
        joints = [round(var.get(), 1) for var in self.joint_vars]
        self.program_steps.append({"type": "MOVEJ", "name": f"位置点 {len(self.program_steps)+1}", "joints": joints, "speed": 60, "note": "关节插补到示教点"})
        self._refresh_program_table()

    def add_grip_step(self, mode):
        angle = float(self.config["grip_open"] if mode == "open" else self.config["grip_close"])
        name = "夹爪打开" if mode == "open" else "夹爪闭合"
        self.program_steps.append({"type": "GRIP", "name": name, "angle": angle, "speed": 90, "note": "PCA9685 CH4"})
        self._refresh_program_table()

    def add_wait_step(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("添加 PLC 等待指令")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        body = ttk.Frame(dialog, padding=14)
        body.pack(fill="both", expand=True)
        variables = {
            "host": tk.StringVar(value=self.plc_vars["plc_host"].get()),
            "port": tk.StringVar(value=self.plc_vars["plc_port"].get()),
            "unit_id": tk.StringVar(value=self.plc_vars["plc_unit"].get()),
            "data_type": tk.StringVar(value="coil"), "address": tk.StringVar(value="0"),
            "operator": tk.StringVar(value="=="), "value": tk.StringVar(value="1"),
            "timeout": tk.StringVar(value="0"),
        }
        fields = [
            ("PLC IP", "host", None), ("端口", "port", None), ("Unit ID", "unit_id", None),
            ("数据类型", "data_type", ["coil", "discrete_input", "holding_register", "input_register"]),
            ("地址（0 起始）", "address", None), ("比较条件", "operator", ["==", "!=", ">", "<", ">=", "<="]),
            ("目标值", "value", None), ("超时秒数（0=无限等待）", "timeout", None),
        ]
        for row, (label, key, choices) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=4)
            if choices:
                ttk.Combobox(body, textvariable=variables[key], values=choices, state="readonly", width=22).grid(row=row, column=1, sticky="ew", pady=4)
            else:
                ttk.Entry(body, textvariable=variables[key], width=25).grid(row=row, column=1, sticky="ew", pady=4)
        body.columnconfigure(1, weight=1)
        def save():
            try:
                port, unit, address = int(variables["port"].get()), int(variables["unit_id"].get()), int(variables["address"].get())
                value, timeout = int(variables["value"].get()), float(variables["timeout"].get())
                data_type = variables["data_type"].get()
                if not variables["host"].get().strip() or not 1 <= port <= 65535 or not 0 <= unit <= 255 or not 0 <= address <= 65535 or timeout < 0:
                    raise ValueError
                if data_type in ("coil", "discrete_input") and value not in (0, 1):
                    raise ValueError
                if data_type in ("holding_register", "input_register") and not 0 <= value <= 65535:
                    raise ValueError
            except ValueError:
                messagebox.showerror("参数错误", "请检查 IP、端口、地址、目标值和超时参数。", parent=dialog)
                return
            step = {"type": "WAIT_PLC", "name": f"等待 PLC {variables['data_type'].get()}[{address}]", "host": variables["host"].get().strip(),
                    "port": port, "unit_id": unit, "data_type": variables["data_type"].get(), "address": address,
                    "operator": variables["operator"].get(), "value": value, "timeout": timeout,
                    "note": "条件满足后继续执行"}
            self.program_steps.append(step)
            self._refresh_program_table()
            dialog.destroy()
        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=dialog.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="添加指令", style="Accent.TButton", command=save).pack(side="right")

    def add_delay_step(self):
        value = simpledialog.askfloat("添加延时", "延时秒数：", initialvalue=1.0, minvalue=0.0, parent=self.root)
        if value is None:
            return
        self.program_steps.append({"type": "DELAY", "name": f"延时 {value:g}s", "seconds": value, "note": "程序等待"})
        self._refresh_program_table()

    def delete_step(self):
        selected = self.program_table.selection()
        if not selected:
            return
        idx = int(selected[0])
        del self.program_steps[idx]
        self._refresh_program_table()

    def clear_program(self):
        if not self.program_steps or messagebox.askyesno("清空程序", "确定清空当前程序步骤吗？"):
            self.program_steps.clear()
            self._refresh_program_table()

    def edit_step(self, _event=None):
        selected = self.program_table.selection()
        if not selected:
            return
        idx = int(selected[0])
        step = self.program_steps[idx]
        if step.get("type") == "MOVEJ":
            angles = simpledialog.askstring("编辑 MoveJ", "输入五个关节角度，以逗号分隔：", initialvalue=",".join(str(v) for v in step["joints"]), parent=self.root)
            if angles is None:
                return
            try:
                vals = [float(v.strip()) for v in angles.split(",")]
                if len(vals) != 5 or any(not 0 <= v <= 180 for v in vals):
                    raise ValueError
                step["joints"] = vals
            except ValueError:
                messagebox.showerror("参数错误", "需要输入 5 个 0 到 180 度之间的数值。")
                return
        elif step.get("type") == "GRIP":
            angle = simpledialog.askfloat("编辑夹爪", "夹爪目标角度：", initialvalue=float(step.get("angle", 90)), minvalue=0, maxvalue=180, parent=self.root)
            if angle is None:
                return
            step["angle"] = angle
        elif step.get("type") == "DELAY":
            seconds = simpledialog.askfloat("编辑延时", "延时秒数：", initialvalue=float(step.get("seconds", 1)), minvalue=0, parent=self.root)
            if seconds is None:
                return
            step["seconds"] = seconds
        elif step.get("type") == "WAIT_PLC":
            messagebox.showinfo("编辑 PLC 等待", "双击 WAIT_PLC 暂不提供快速编辑。删除此步骤后重新添加，可修改 PLC 地址和条件。")
            return
        self._refresh_program_table()

    def run_program(self):
        if self._program_running:
            return
        if not self.program_steps:
            messagebox.showwarning("没有程序", "请先添加 MoveJ、夹爪、等待 PLC 或延时步骤。")
            return
        if not self.link.connected:
            messagebox.showwarning("控制器未连接", "请先连接 ESP32 机械臂控制器。")
            return
        if not self._pose_valid:
            messagebox.showwarning("尚未同步机械臂姿态", "控制器尚未执行回预置位。请先确认机械臂周围安全，再点击左侧“回零位”同步初始指令姿态。")
            return
        if self._robot_moving:
            messagebox.showwarning("机械臂正在运动", "请等待当前动作完成后再启动程序。")
            return
        self.program_stop.clear()
        self._program_running = True
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        for scale in self.axis_scales:
            scale.configure(state="disabled")
        self.program_status_var.set("程序启动中…")
        self.runner = ProgramRunner(self.program_steps, self.link, self.events, self.program_stop)
        self.runner.start()

    def stop_program(self):
        self.program_stop.set()
        if self.link.connected:
            self.link.send({"cmd": "STOP"}, expect_reply=False)
        self.program_status_var.set("正在停止程序…")

    def save_program(self):
        path = filedialog.asksaveasfilename(title="保存机器人程序", defaultextension=".json",
            filetypes=[("ArmTwin 工程", "*.json"), ("所有文件", "*.*")])
        if not path:
            return
        payload = {"format": "ArmTwinProgram", "version": 1, "steps": self.program_steps}
        try:
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            self.status_text.configure(text=f"工程已保存：{path}")
        except OSError as exc:
            messagebox.showerror("保存失败", str(exc))

    def open_program(self):
        path = filedialog.askopenfilename(title="打开机器人程序", filetypes=[("ArmTwin 工程", "*.json"), ("JSON", "*.json")])
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            steps = payload.get("steps", [])
            if not isinstance(steps, list):
                raise ValueError("工程文件中 steps 不是数组")
            allowed = {"MOVEJ", "GRIP", "WAIT_PLC", "DELAY"}
            if any(not isinstance(s, dict) or s.get("type") not in allowed for s in steps):
                raise ValueError("工程含有不支持的程序指令")
            self.program_steps = steps
            self._refresh_program_table()
            self.status_text.configure(text=f"已打开工程：{path}")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            messagebox.showerror("打开失败", str(exc))

    def _load_example_program(self):
        # Keep initial table empty; example cycle is provided as a separate JSON file.
        self._refresh_program_table()

    def _drain_events(self):
        try:
            while True:
                item = self.events.get_nowait()
                kind = item[0]
                if kind == "link":
                    self._link_ok = bool(item[1])
                    detail = item[2]
                    self.connect_button.configure(state="normal", text="连接机械臂")
                    self.header_state.configure(text="● 在线" if self._link_ok else "● 离线",
                                                foreground=COLORS["green"] if self._link_ok else COLORS["muted"])
                    self.robot_state_var.set("已连接" if self._link_ok else "未连接")
                    self.robot_detail_var.set(detail)
                    self.status_text.configure(text=detail)
                elif kind == "robot_reply":
                    data = item[1]
                    if data.get("type") == "status" or "eth_ip" in data:
                        self._last_status_data = data
                    if data.get("type") == "network_config_saved":
                        self.status_text.configure(text="ESP32 已保存网络参数，控制器即将重启")
                    if "moving" in data:
                        self._robot_moving = bool(data.get("moving", False))
                        self.robot_state_var.set("运行中" if self._robot_moving else "待机")
                    if data.get("type") == "status" or "joints" in data:
                        self._pose_valid = bool(data.get("pose_valid", self._pose_valid))
                        angles = data.get("joints")
                        if isinstance(angles, list) and len(angles) == 5:
                            self._set_joint_values(angles, send=False)
                        moving = bool(data.get("moving", False))
                        self._robot_moving = moving
                        self.robot_state_var.set("运行中" if moving else "待机")
                        pose_note = "指令姿态已同步" if self._pose_valid else "姿态未知：请先执行回预置位"
                        pca_note = "PCA9685 正常" if data.get("pca_ready", True) else "PCA9685 未检测到"
                        self.robot_detail_var.set(
                            f"控制器：{data.get('firmware', 'ArmTwin ESP32')}\n"
                            f"动作状态：{'执行中' if moving else '已停止'}\n{pose_note}\n{pca_note}\n"
                            f"Wi-Fi：{data.get('wifi_ip', '—')}\nW5500：{data.get('eth_ip', '—')}"
                        )
                    if not data.get("ok", True):
                        self.status_text.configure(text=f"控制器错误：{data.get('error', '未知错误')}")
                elif kind == "link_error":
                    self.status_text.configure(text=item[1])
                elif kind == "program_status":
                    self.program_status_var.set(item[1])
                    self.status_text.configure(text=item[1])
                elif kind == "program_done":
                    self._program_running = False
                    self.run_button.configure(state="normal")
                    self.stop_button.configure(state="disabled")
                    for scale in self.axis_scales:
                        scale.configure(state="normal")
                    self.program_status_var.set(item[1])
                    self.status_text.configure(text=item[1])
                    if item[1].startswith("程序异常") or item[1] == "程序执行完成":
                        self.header_state.configure(text="● 在线" if self.link.connected else "● 离线",
                            foreground=COLORS["green"] if self.link.connected else COLORS["muted"])
        except queue.Empty:
            pass
        self.root.after(80, self._drain_events)

    def _on_close(self):
        if self._program_running and not messagebox.askyesno("退出", "程序正在运行，确定停止并退出吗？"):
            return
        self.program_stop.set()
        if self.link.connected:
            self.link.send({"cmd": "STOP"}, expect_reply=False)
        self.link.disconnect()
        self.root.after(150, self.root.destroy)


def main():
    root = tk.Tk()
    ArmTwinApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
