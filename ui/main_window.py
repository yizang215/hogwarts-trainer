"""Hogwarts Trainer 单窗口 PyQt5 主界面。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import __version__
from core.backup import BackupManager
from core.env_check import EnvReport, check_game_running, find_oo2core_dll, inspect_environment
from core.fling_reference import (
    COMPLEMENT_NOTES,
    FLING_FILE_SIZE,
    FLING_HOTKEYS,
    FLING_LATEST_FILE,
    FLING_SOURCE_URL,
    FLING_UPDATED_AT,
)
from core.gvas_sqlite import SaveParseError, load_sav_file
from core.item_catalog import HOUSES, ITEM_CATALOG, ITEM_MAP, MATERIAL_IDS, PLANT_IDS, POTION_IDS
from core.save_editor import CharacterProfile, HogwartsSaveEditor, level_to_min_xp, xp_to_level
from .theme import HOGWARTS_QSS


class MainWindow(QMainWindow):
    def __init__(self, icon_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"霍格沃茨之遗 · 离线存档编辑器与辅助工具箱 v{__version__}")
        self.resize(1180, 780)
        if icon_path and icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setStyleSheet(HOGWARTS_QSS)

        self.backup_mgr = BackupManager()
        self.oo2core_path: Path | None = find_oo2core_dll()
        self.env_report: EnvReport = inspect_environment()
        self.editor: HogwartsSaveEditor | None = None
        self.current_profile: CharacterProfile = CharacterProfile()
        self.current_sav_path: Path | None = None
        self._current_sql_table: str = ""
        self._current_sql_cols: list[str] = []
        self._current_sql_pks: list[str] = []
        self._loading_table: bool = False

        self._build_ui()
        self._refresh_env_ui()
        self._refresh_backup_table()

        # 定时检测游戏运行态（运行中自动禁写防损坏）
        self._proc_timer = QTimer(self)
        self._proc_timer.timeout.connect(self._poll_game_running)
        self._proc_timer.start(4000)

        # 若检测到角色存档 HL-*.sav，只读提示不自动改写
        if self.env_report.save_files:
            self.sav_combo.setCurrentIndex(0)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(10)

        # 顶部 Header 卡片
        header = QFrame()
        header.setObjectName("HeaderCard")
        hl = QVBoxLayout(header)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(8)

        row_top = QHBoxLayout()
        title_box = QVBoxLayout()
        lbl_title = QLabel("霍格沃茨之遗 · 离线存档编辑器与辅助工具箱")
        lbl_title.setObjectName("TitleLabel")
        lbl_sub = QLabel(
            f"GVAS + 内嵌 SQLite 无损读写 · FLiNG 互补速查 · SHA256 强制隔离备份  |  v{__version__}"
        )
        lbl_sub.setObjectName("SubTitleLabel")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        row_top.addLayout(title_box, 1)

        self.badge_game = QLabel("游戏状态检测中...")
        self.badge_game.setObjectName("BadgeInfo")
        self.badge_oodle = QLabel("Oodle 检测中...")
        self.badge_oodle.setObjectName("BadgeInfo")
        self.badge_mode = QLabel("未加载存档")
        self.badge_mode.setObjectName("BadgeInfo")
        row_top.addWidget(self.badge_game)
        row_top.addWidget(self.badge_oodle)
        row_top.addWidget(self.badge_mode)
        hl.addLayout(row_top)

        row_bar = QHBoxLayout()
        row_bar.addWidget(QLabel("存档槽位："))
        self.sav_combo = QComboBox()
        self.sav_combo.setMinimumWidth(420)
        row_bar.addWidget(self.sav_combo, 1)

        btn_scan = QPushButton("扫描本机")
        btn_scan.clicked.connect(self._on_scan_saves)
        btn_load = QPushButton("加载选中")
        btn_load.clicked.connect(self._on_load_selected)
        btn_open = QPushButton("打开 .sav...")
        btn_open.clicked.connect(self._on_open_file)
        btn_dll = QPushButton("指定 oo2core.dll...")
        btn_dll.clicked.connect(self._on_pick_oodle)
        self.btn_save_main = QPushButton("保存修改（自动备份）")
        self.btn_save_main.setObjectName("PrimaryBtn")
        self.btn_save_main.clicked.connect(self._on_save_changes)
        self.btn_save_main.setEnabled(False)

        for b in (btn_scan, btn_load, btn_open, btn_dll, self.btn_save_main):
            row_bar.addWidget(b)
        hl.addLayout(row_bar)
        root.addWidget(header)

        # 中间主选项卡
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tab_profile(), "角色与经济")
        self.tabs.addTab(self._build_tab_inventory(), "背包与物品")
        self.tabs.addTab(self._build_tab_sql(), "高级 SQL 表")
        self.tabs.addTab(self._build_tab_fling(), "FLiNG 互补与环境体检")
        self.tabs.addTab(self._build_tab_backup(), "备份与安全还原")
        root.addWidget(self.tabs, 1)

        # 状态栏
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("就绪。请加载存档后编辑；写入前将自动生成 SHA256 隔离备份。")

    def _build_tab_profile(self) -> QWidget:
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(12)

        grid = QGridLayout()
        grid.setSpacing(12)

        # 左：角色身份
        grp_id = QGroupBox("角色身份与学院归属（同步 MiscDataDynamic 与 GVAS 元数据）")
        fl1 = QFormLayout(grp_id)
        fl1.setSpacing(10)
        self.ed_first = QLineEdit()
        self.ed_last = QLineEdit()
        self.cb_house = QComboBox()
        for key, label, _color in HOUSES:
            self.cb_house.addItem(label, key)
        self.lbl_meta_info = QLabel("未加载存档")
        self.lbl_meta_info.setWordWrap(True)
        self.lbl_meta_info.setStyleSheet("color:#9BB3A9;")
        fl1.addRow("名字 (PlayerFirstName)：", self.ed_first)
        fl1.addRow("姓氏 (PlayerLastName)：", self.ed_last)
        fl1.addRow("学院 (HouseID)：", self.cb_house)
        fl1.addRow("GVAS 尾部信息：", self.lbl_meta_info)
        grid.addWidget(grp_id, 0, 0)

        # 右：成长与经济
        grp_eco = QGroupBox("成长进度、天赋点与经济资源")
        fl2 = QFormLayout(grp_eco)
        fl2.setSpacing(10)

        lv_row = QHBoxLayout()
        self.sp_level = QSpinBox()
        self.sp_level.setRange(1, 40)
        btn_sync_xp = QPushButton("按等级换算 XP")
        btn_sync_xp.clicked.connect(self._on_sync_xp_from_level)
        lv_row.addWidget(self.sp_level, 1)
        lv_row.addWidget(btn_sync_xp)

        self.sp_xp = QSpinBox()
        self.sp_xp.setRange(0, 9_999_999)
        self.sp_talent = QSpinBox()
        self.sp_talent.setRange(0, 999)
        self.sp_knuts = QSpinBox()
        self.sp_knuts.setRange(0, 99_999_999)

        cap_row = QHBoxLayout()
        self.sp_cap = QSpinBox()
        self.sp_cap.setRange(20, 200)
        for preset in (40, 60, 99):
            bp = QPushButton(f"{preset} 格")
            bp.clicked.connect(lambda _=False, v=preset: self.sp_cap.setValue(v))
            cap_row.addWidget(bp)
        cap_row.insertWidget(0, self.sp_cap, 1)

        self.sp_focus = QDoubleSpinBox()
        self.sp_focus.setRange(1.0, 9999.0)
        self.sp_focus.setDecimals(1)

        fl2.addRow("等级 (Level 1–40)：", lv_row)
        fl2.addRow("经验值 (ExperiencePoints)：", self.sp_xp)
        fl2.addRow("天赋点 (Talent/PerkPoints)：", self.sp_talent)
        fl2.addRow("加隆金币 (Knuts)：", self.sp_knuts)
        fl2.addRow("装备槽容量 (BaseInventoryCap)：", cap_row)
        fl2.addRow("专注值 (Focus)：", self.sp_focus)
        grid.addWidget(grp_eco, 0, 1)

        outer.addLayout(grid)

        # 快捷预设条
        grp_preset = QGroupBox("一键快捷预设（写入前仍可微调）")
        pl = QHBoxLayout(grp_preset)
        b1 = QPushButton("富豪开局：99,999 加隆 + 40 槽")
        b1.clicked.connect(self._preset_rich)
        b2 = QPushButton("满级巫师：40 级 + 50 天赋点")
        b2.clicked.connect(self._preset_max_level)
        b3 = QPushButton("畅游探索：999,999 加隆 + 99 槽 + 专注 500")
        b3.clicked.connect(self._preset_explore)
        pl.addWidget(b1)
        pl.addWidget(b2)
        pl.addWidget(b3)
        outer.addWidget(grp_preset)

        # 提示
        tip = QLabel(
            "安全提示：每次保存都会先强制将原存档 SHA256 备份至 %LOCALAPPDATA%\\HogwartsTrainer\\backups\\，"
            "随后执行 RawDatabaseImage 字节长度精确重封装与 SQLite PRAGMA integrity_check 写后校验；"
            "游戏运行中禁止写入。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#9BB3A9; padding: 4px 2px;")
        outer.addWidget(tip)
        outer.addStretch(1)
        return w

    def _build_tab_inventory(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(14, 12, 14, 12)
        vl.setSpacing(10)

        bar = QHBoxLayout()
        for label, cat, cnt in (
            ("批量拉满魔药 (=25)", "potions", 25),
            ("批量拉满植物 (=99)", "plants", 99),
            ("批量拉满材料 (=99)", "materials", 99),
        ):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, c=cat, n=cnt: self._on_batch_fill(c, n))
            bar.addWidget(b)
        bar.addStretch(1)
        vl.addLayout(bar)

        self.tbl_items = QTableWidget(0, 5)
        self.tbl_items.setHorizontalHeaderLabels(["ItemID", "中文名称", "分类", "默认容器 HolderID", "当前数量（可编辑）"])
        self.tbl_items.setAlternatingRowColors(True)
        self.tbl_items.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_items.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_items.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_items.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_items.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        vl.addWidget(self.tbl_items, 1)

        # 自定义物品添加
        grp_add = QGroupBox("新增 / 覆盖指定物品（写入 InventoryDynamic · Player0）")
        al = QHBoxLayout(grp_add)
        self.ed_custom_id = QLineEdit()
        self.ed_custom_id.setPlaceholderText("输入官方 ItemID，如 Moonstone 或 FelixFelicis")
        self.cb_custom_holder = QComboBox()
        self.cb_custom_holder.addItems(["ResourceInventory", "ActorBackpack", "HealthPotionStorage"])
        self.sp_custom_cnt = QSpinBox()
        self.sp_custom_cnt.setRange(0, 999999)
        self.sp_custom_cnt.setValue(99)
        btn_add = QPushButton("应用到当前会话")
        btn_add.clicked.connect(self._on_add_custom_item)
        al.addWidget(QLabel("ItemID："))
        al.addWidget(self.ed_custom_id, 1)
        al.addWidget(QLabel("HolderID："))
        al.addWidget(self.cb_custom_holder)
        al.addWidget(QLabel("数量："))
        al.addWidget(self.sp_custom_cnt)
        al.addWidget(btn_add)
        vl.addWidget(grp_add)
        return w

    def _build_tab_sql(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(8)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("内嵌 SQLite 数据表："))
        self.lst_tables = QListWidget()
        self.lst_tables.currentItemChanged.connect(self._on_select_sql_table)
        ll.addWidget(self.lst_tables, 1)
        btn_export_db = QPushButton("导出当前 .sqlite...")
        btn_export_db.clicked.connect(self._on_export_sqlite)
        ll.addWidget(btn_export_db)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.lbl_sql_info = QLabel("请选择左侧数据表浏览（双击非主键单元格可安全修改）")
        self.lbl_sql_info.setStyleSheet("color:#9BB3A9;")
        rl.addWidget(self.lbl_sql_info)

        self.tbl_sql = QTableWidget(0, 0)
        self.tbl_sql.setAlternatingRowColors(True)
        self.tbl_sql.itemChanged.connect(self._on_sql_cell_changed)
        rl.addWidget(self.tbl_sql, 1)

        sql_bar = QHBoxLayout()
        self.ed_sql = QLineEdit()
        self.ed_sql.setPlaceholderText("执行 SQL（例：SELECT * FROM MiscDataDynamic WHERE DataOwner='Player'）")
        btn_exec = QPushButton("执行 SQL")
        btn_exec.clicked.connect(self._on_exec_sql)
        sql_bar.addWidget(self.ed_sql, 1)
        sql_bar.addWidget(btn_exec)
        rl.addLayout(sql_bar)
        split.addWidget(right)
        split.setSizes([250, 860])
        vl.addWidget(split, 1)
        return w

    def _build_tab_fling(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(14, 12, 14, 12)
        vl.setSpacing(10)

        grp_env = QGroupBox("本机环境体检（游戏版本 · FLiNG/WeMod 状态 · Oodle 运行库）")
        el = QVBoxLayout(grp_env)
        self.txt_env = QPlainTextEdit()
        self.txt_env.setReadOnly(True)
        self.txt_env.setMaximumHeight(160)
        el.addWidget(self.txt_env)
        vl.addWidget(grp_env)

        grp_fk = QGroupBox(
            f"FLiNG 官方热键中文速查（{FLING_LATEST_FILE} · {FLING_UPDATED_AT} · {FLING_FILE_SIZE}）"
        )
        fl = QVBoxLayout(grp_fk)
        tbl_f = QTableWidget(len(FLING_HOTKEYS), 5)
        tbl_f.setHorizontalHeaderLabels(["热键", "英文原名", "中文功能说明", "类别", "与本工具互补关系"])
        tbl_f.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tbl_f.setAlternatingRowColors(True)
        for r, row in enumerate(FLING_HOTKEYS):
            for c, val in enumerate(row):
                tbl_f.setItem(r, c, QTableWidgetItem(val))
        tbl_f.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        tbl_f.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        tbl_f.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        tbl_f.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        tbl_f.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        fl.addWidget(tbl_f, 1)

        note_lbl = QLabel(
            "互补分工：" + "  |  ".join(f"{k}：{v}" for k, v in COMPLEMENT_NOTES)
            + f"\nFLiNG 官方页：{FLING_SOURCE_URL}"
        )
        note_lbl.setWordWrap(True)
        note_lbl.setStyleSheet("color:#9BB3A9; font-size:12px;")
        fl.addWidget(note_lbl)
        vl.addWidget(grp_fk, 1)
        return w

    def _build_tab_backup(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(14, 12, 14, 12)
        vl.setSpacing(10)

        bar = QHBoxLayout()
        btn_mk = QPushButton("立即备份当前存档")
        btn_mk.clicked.connect(self._on_manual_backup)
        btn_chk = QPushButton("校验选中 SHA256")
        btn_chk.clicked.connect(self._on_verify_backup)
        btn_rst = QPushButton("一键还原选中备份")
        btn_rst.setObjectName("DangerBtn")
        btn_rst.clicked.connect(self._on_restore_backup)
        btn_dir = QPushButton("打开备份目录")
        btn_dir.clicked.connect(self._on_open_backup_dir)
        btn_ref = QPushButton("刷新列表")
        btn_ref.clicked.connect(self._refresh_backup_table)
        for b in (btn_mk, btn_chk, btn_rst, btn_dir, btn_ref):
            bar.addWidget(b)
        bar.addStretch(1)
        vl.addLayout(bar)

        self.tbl_backups = QTableWidget(0, 6)
        self.tbl_backups.setHorizontalHeaderLabels(["备份ID", "时间", "文件名", "大小(B)", "SHA256", "备注 / 原路径"])
        self.tbl_backups.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_backups.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_backups.setAlternatingRowColors(True)
        self.tbl_backups.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_backups.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_backups.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_backups.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_backups.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tbl_backups.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        vl.addWidget(self.tbl_backups, 1)
        return w

    def _poll_game_running(self) -> None:
        running, pids = check_game_running()
        self.env_report.game_running = running
        self.env_report.running_pids = pids
        if running:
            self.badge_game.setText(f"游戏运行中 · 禁写 ({len(pids)})")
            self.badge_game.setObjectName("BadgeWarn")
        else:
            self.badge_game.setText("游戏未运行 · 安全可写")
            self.badge_game.setObjectName("BadgeOk")
        self.badge_game.style().unpolish(self.badge_game)
        self.badge_game.style().polish(self.badge_game)
        self._update_save_button_state()

    def _update_save_button_state(self) -> None:
        can_save = bool(self.editor and self.editor.has_db and not self.env_report.game_running)
        self.btn_save_main.setEnabled(can_save)

    def _refresh_env_ui(self) -> None:
        self._poll_game_running()
        if self.oo2core_path and self.oo2core_path.is_file():
            self.badge_oodle.setText(f"Oodle: {self.oo2core_path.name}")
            self.badge_oodle.setObjectName("BadgeOk")
        else:
            self.badge_oodle.setText("Oodle: 未探测")
            self.badge_oodle.setObjectName("BadgeInfo")
        self.badge_oodle.style().unpolish(self.badge_oodle)
        self.badge_oodle.style().polish(self.badge_oodle)

        self.sav_combo.clear()
        for p in self.env_report.save_files:
            tag = "[角色槽]" if p.name.upper().startswith("HL-") else "[其他]"
            self.sav_combo.addItem(f"{tag} {p.name} — {p.parent.name} ({p.stat().st_size:,} B)", str(p))

        lines = [
            f"游戏安装目录：{self.env_report.game_root or '未检测到'}",
        ]
        gi = self.env_report.game_exe_info
        if gi:
            lines.append(
                f"主程序：{gi.get('path')} | 平台：{gi.get('platform','')} | "
                f"Epic Build：{gi.get('epic_build','未知')} | 大小：{int(gi.get('size',0)):,} B | 修改时间：{gi.get('mtime')}"
            )
        fi = self.env_report.fling_info
        if fi:
            lines.append(
                f"目录内修改器：{fi.get('path')} | 判定：{fi.get('kind')} | "
                f"描述：{fi.get('description') or '无'} | 版本：{fi.get('file_version') or '无'} | "
                f"公司：{fi.get('company') or '无'} | 大小：{int(fi.get('size',0)):,} B"
            )
        else:
            lines.append("目录内修改器：未检测到 FLiNG / Trainer 可执行文件")
        lines.append(
            f"Oodle 运行库：{self.oo2core_path if self.oo2core_path else '未探测到（仅支持 raw/zlib 或尾部元数据只读）'}"
        )
        lines.append(f"存档目录：{', '.join(str(d) for d in self.env_report.save_dirs) or '未检测到'}")
        lines.append(f"备份目录：{self.backup_mgr.root}")
        for note in self.env_report.notes:
            lines.append(f"说明：{note}")
        self.txt_env.setPlainText("\n".join(lines))

    def _on_scan_saves(self) -> None:
        self.env_report = inspect_environment()
        if not self.oo2core_path:
            self.oo2core_path = self.env_report.oo2core_path
        self._refresh_env_ui()
        self.status_bar.showMessage(f"扫描完成：发现 {len(self.env_report.save_files)} 个 .sav 文件。")

    def _on_pick_oodle(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self, "选择本机 oo2core_9_win64.dll 或 oo2core_8_win64.dll", "", "DLL (*.dll)"
        )
        if fp:
            self.oo2core_path = Path(fp)
            self._refresh_env_ui()
            if self.current_sav_path:
                self._load_save_path(self.current_sav_path)

    def _on_load_selected(self) -> None:
        data = self.sav_combo.currentData()
        if not data:
            QMessageBox.information(self, "提示", "请先扫描本机或点击“打开 .sav...”选择存档。")
            return
        self._load_save_path(Path(data))

    def _on_open_file(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "打开霍格沃茨之遗 .sav 存档", "", "Save Files (*.sav);;All (*.*)")
        if fp:
            self._load_save_path(Path(fp))

    def _load_save_path(self, path: Path) -> None:
        try:
            if self.editor:
                self.editor.close()
                self.editor = None
            parsed = load_sav_file(path, oodle_dll=self.oo2core_path)
            self.editor = HogwartsSaveEditor(parsed)
            self.current_sav_path = path
            self.current_profile = self.editor.read_profile()
            self._populate_profile_ui()
            self._populate_items_table()
            self._populate_sql_tables()

            mode = parsed.db_span.mode if parsed.db_span else "no_db"
            if self.editor.has_db:
                self.badge_mode.setText(f"已加载 · {mode.upper()}")
                self.badge_mode.setObjectName("BadgeOk")
                self.status_bar.showMessage(f"已无损解析：{path.name}（模式：{mode}，大小：{len(parsed.raw_bytes):,} B）")
            else:
                self.badge_mode.setText(f"仅元数据 · {mode.upper()}")
                self.badge_mode.setObjectName("BadgeInfo")
                err = parsed.db_span.error if parsed.db_span else "无 RawDatabaseImage"
                self.status_bar.showMessage(f"仅加载尾部 GVAS 元数据：{err}")
                QMessageBox.warning(
                    self,
                    "提示：未能挂载内嵌 SQLite",
                    f"已读取 GVAS 尾部元数据，但未能解包内嵌 SQLite：\n{err}",
                )
            self.badge_mode.style().unpolish(self.badge_mode)
            self.badge_mode.style().polish(self.badge_mode)
            self._update_save_button_state()
        except Exception as exc:
            QMessageBox.critical(self, "解析失败", f"加载存档失败：\n{exc}")
            self.status_bar.showMessage(f"解析失败：{exc}")

    def _populate_profile_ui(self) -> None:
        p = self.current_profile
        self.ed_first.setText(p.first_name)
        self.ed_last.setText(p.last_name)
        idx = self.cb_house.findData(p.house_id)
        if idx >= 0:
            self.cb_house.setCurrentIndex(idx)
        self.sp_level.setValue(max(1, min(40, p.level)))
        self.sp_xp.setValue(max(0, p.experience_points))
        self.sp_talent.setValue(max(0, p.talent_points))
        self.sp_knuts.setValue(max(0, p.knuts))
        self.sp_cap.setValue(max(20, min(200, p.gear_capacity)))
        self.sp_focus.setValue(max(1.0, min(9999.0, p.focus)))

        if self.editor:
            m = self.editor.parsed.metadata
            parts = []
            for k in ("CharacterName", "CharacterHouse", "CurrentMap", "CurrentAction", "FilenameSlot", "MajorVersion", "MinorVersion"):
                if k in m:
                    parts.append(f"{k}={m[k]}")
            self.lbl_meta_info.setText(" | ".join(parts) if parts else "（无尾部元数据字段）")

    def _populate_items_table(self) -> None:
        self.tbl_items.setRowCount(0)
        if not self.editor or not self.editor.has_db:
            return
        rows = [it for it in ITEM_CATALOG if it[0] != "Knuts"]
        self.tbl_items.setRowCount(len(rows))
        for r, (iid, name, cat, holder, _rec) in enumerate(rows):
            cnt = self.current_profile.extra_items.get(iid, 0)
            c0 = QTableWidgetItem(iid)
            c1 = QTableWidgetItem(name)
            c2 = QTableWidgetItem(cat)
            c3 = QTableWidgetItem(holder)
            c4 = QTableWidgetItem(str(cnt))
            for c in (c0, c1, c2, c3):
                c.setFlags(c.flags() & ~Qt.ItemIsEditable)
            self.tbl_items.setItem(r, 0, c0)
            self.tbl_items.setItem(r, 1, c1)
            self.tbl_items.setItem(r, 2, c2)
            self.tbl_items.setItem(r, 3, c3)
            self.tbl_items.setItem(r, 4, c4)

    def _collect_profile_from_ui(self) -> CharacterProfile:
        p = self.current_profile
        p.first_name = self.ed_first.text().strip()
        p.last_name = self.ed_last.text().strip()
        p.house_id = str(self.cb_house.currentData())
        p.level = int(self.sp_level.value())
        p.experience_points = int(self.sp_xp.value())
        p.talent_points = int(self.sp_talent.value())
        p.knuts = int(self.sp_knuts.value())
        p.gear_capacity = int(self.sp_cap.value())
        p.focus = float(self.sp_focus.value())
        for r in range(self.tbl_items.rowCount()):
            iid = self.tbl_items.item(r, 0).text()
            txt = self.tbl_items.item(r, 4).text().strip()
            try:
                p.extra_items[iid] = max(0, int(txt))
            except ValueError:
                pass
        return p

    def _on_sync_xp_from_level(self) -> None:
        self.sp_xp.setValue(level_to_min_xp(self.sp_level.value()))

    def _preset_rich(self) -> None:
        self.sp_knuts.setValue(99999)
        self.sp_cap.setValue(max(self.sp_cap.value(), 40))

    def _preset_max_level(self) -> None:
        self.sp_level.setValue(40)
        self.sp_xp.setValue(level_to_min_xp(40))
        self.sp_talent.setValue(max(self.sp_talent.value(), 50))

    def _preset_explore(self) -> None:
        self.sp_knuts.setValue(999999)
        self.sp_cap.setValue(99)
        self.sp_focus.setValue(500.0)

    def _on_batch_fill(self, category: str, count: int) -> None:
        target_ids = {"potions": POTION_IDS, "plants": PLANT_IDS, "materials": MATERIAL_IDS}.get(category, [])
        for r in range(self.tbl_items.rowCount()):
            iid = self.tbl_items.item(r, 0).text()
            if iid in target_ids:
                self.tbl_items.item(r, 4).setText(str(count))
        self.status_bar.showMessage(f"已批量设置 {len(target_ids)} 项物品数量为 {count}，点击“保存修改”后写入。")

    def _on_add_custom_item(self) -> None:
        if not self.editor or not self.editor.has_db:
            QMessageBox.information(self, "提示", "请先加载存档。")
            return
        iid = self.ed_custom_id.text().strip()
        if not iid:
            return
        holder = self.cb_custom_holder.currentText()
        cnt = int(self.sp_custom_cnt.value())
        self.editor.set_item_count(iid, cnt, holder_id=holder)
        self.current_profile.extra_items[iid] = cnt
        for r in range(self.tbl_items.rowCount()):
            if self.tbl_items.item(r, 0).text().lower() == iid.lower():
                self.tbl_items.item(r, 4).setText(str(cnt))
                break
        self.status_bar.showMessage(f"已在当前会话设置物品 {iid} ({holder}) = {cnt}。")

    def _populate_sql_tables(self) -> None:
        self.lst_tables.clear()
        self.tbl_sql.setRowCount(0)
        self.tbl_sql.setColumnCount(0)
        if not self.editor or not self.editor.has_db:
            return
        for name, cnt in self.editor.list_tables():
            it = QListWidgetItem(f"{name} ({cnt})")
            it.setData(Qt.UserRole, name)
            self.lst_tables.addItem(it)

    def _on_select_sql_table(self, current: QListWidgetItem | None, _prev: Any) -> None:
        if not current or not self.editor or not self.editor.has_db:
            return
        tname = current.data(Qt.UserRole)
        self._load_sql_table(tname)

    def _load_sql_table(self, tname: str) -> None:
        assert self.editor is not None
        self._loading_table = True
        try:
            cols, rows = self.editor.read_table(tname, limit=500)
            self._current_sql_table = tname
            self._current_sql_cols = cols
            self._current_sql_pks = self.editor.get_table_pk_columns(tname)
            self.tbl_sql.setColumnCount(len(cols))
            self.tbl_sql.setHorizontalHeaderLabels(cols)
            self.tbl_sql.setRowCount(len(rows))
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    s = "NULL" if val is None else str(val)
                    it = QTableWidgetItem(s)
                    if cols[c] in self._current_sql_pks or not self._current_sql_pks:
                        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.tbl_sql.setItem(r, c, it)
            pk_txt = ", ".join(self._current_sql_pks) if self._current_sql_pks else "无主键(只读)"
            self.lbl_sql_info.setText(f"表：{tname} | 显示 {len(rows)} 行（上限 500） | 主键：{pk_txt}")
        finally:
            self._loading_table = False

    def _on_sql_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._loading_table or not self.editor or not self._current_sql_table or not self._current_sql_pks:
            return
        r = item.row()
        c = item.column()
        col_name = self._current_sql_cols[c]
        pk_filter: dict[str, Any] = {}
        for pk in self._current_sql_pks:
            pk_idx = self._current_sql_cols.index(pk)
            txt = self.tbl_sql.item(r, pk_idx).text()
            pk_filter[pk] = None if txt == "NULL" else txt
        new_val: Any = None if item.text() == "NULL" else item.text()
        try:
            n = self.editor.update_table_cell(self._current_sql_table, pk_filter, col_name, new_val)
            self.status_bar.showMessage(f"SQL 会话已更新 {self._current_sql_table}.{col_name}（影响 {n} 行），点击“保存修改”落盘。")
        except Exception as exc:
            QMessageBox.warning(self, "更新失败", str(exc))

    def _on_exec_sql(self) -> None:
        if not self.editor or not self.editor.has_db:
            return
        sql = self.ed_sql.text().strip()
        if not sql:
            return
        try:
            cols, rows, affected = self.editor.execute_sql_safe(sql)
            if cols:
                self._loading_table = True
                try:
                    self._current_sql_table = ""
                    self._current_sql_pks = []
                    self.tbl_sql.setColumnCount(len(cols))
                    self.tbl_sql.setHorizontalHeaderLabels(cols)
                    self.tbl_sql.setRowCount(len(rows))
                    for r, row in enumerate(rows):
                        for c, val in enumerate(row):
                            it = QTableWidgetItem("NULL" if val is None else str(val))
                            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                            self.tbl_sql.setItem(r, c, it)
                    self.lbl_sql_info.setText(f"自定义查询结果：{len(rows)} 行（只读）")
                finally:
                    self._loading_table = False
            else:
                self.status_bar.showMessage(f"SQL 已执行（影响 {affected} 行），点击“保存修改”落盘。")
        except Exception as exc:
            QMessageBox.warning(self, "SQL 执行错误", str(exc))

    def _on_export_sqlite(self) -> None:
        if not self.editor or not self.editor.has_db:
            return
        fp, _ = QFileDialog.getSaveFileName(self, "导出内嵌 SQLite 数据库", "PhoenixSave.sqlite", "SQLite (*.sqlite *.db)")
        if fp:
            Path(fp).write_bytes(self.editor.export_sqlite_bytes())
            self.status_bar.showMessage(f"已导出 SQLite 至：{fp}")

    def _on_save_changes(self) -> None:
        if not self.editor or not self.editor.has_db or not self.current_sav_path:
            return
        try:
            prof = self._collect_profile_from_ui()
            meta = self.editor.apply_profile(prof)
            res = self.editor.save_to_file(
                target_path=self.current_sav_path,
                updated_meta=meta,
                backup_mgr=self.backup_mgr,
                note="保存前强制 SHA256 备份",
                check_running=True,
            )
            self._refresh_backup_table()
            b = res.get("backup") or {}
            msg = (
                f"保存成功并已通过双重校验！\n\n"
                f"文件：{res['path']}\n"
                f"大小：{res['size_bytes']:,} B | 模式：{res['mode']}\n"
                f"PRAGMA integrity_check：{res['integrity']}\n"
                f"写前备份 SHA256：{b.get('sha256', '无')}"
            )
            QMessageBox.information(self, "保存成功", msg)
            self.status_bar.showMessage(f"保存成功：{self.current_sav_path.name}（integrity_check=ok）")
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", f"未修改原文件，错误详情：\n{exc}")
            self.status_bar.showMessage(f"保存失败：{exc}")

    def _refresh_backup_table(self) -> None:
        items = self.backup_mgr.load_manifest()
        self.tbl_backups.setRowCount(len(items))
        for r, it in enumerate(items):
            vals = [
                it.get("id", ""),
                it.get("timestamp", ""),
                it.get("file_name", ""),
                f"{int(it.get('size_bytes', 0)):,}",
                it.get("sha256", ""),
                f"{it.get('note', '')} | {it.get('source_path', '')}",
            ]
            for c, v in enumerate(vals):
                self.tbl_backups.setItem(r, c, QTableWidgetItem(v))

    def _selected_backup_id(self) -> str | None:
        row = self.tbl_backups.currentRow()
        if row < 0:
            return None
        it = self.tbl_backups.item(row, 0)
        return it.text() if it else None

    def _on_manual_backup(self) -> None:
        if not self.current_sav_path or not self.current_sav_path.is_file():
            QMessageBox.information(self, "提示", "请先加载一个存在的 .sav 存档。")
            return
        entry = self.backup_mgr.create_backup(self.current_sav_path, note="手动安全备份")
        self._refresh_backup_table()
        QMessageBox.information(self, "备份完成", f"已备份至：\n{entry['backup_file']}\nSHA256：{entry['sha256']}")

    def _on_verify_backup(self) -> None:
        bid = self._selected_backup_id()
        if not bid:
            return
        ok, msg = self.backup_mgr.verify_backup(bid)
        if ok:
            QMessageBox.information(self, "SHA256 校验通过", msg)
        else:
            QMessageBox.warning(self, "SHA256 校验失败", msg)

    def _on_restore_backup(self) -> None:
        bid = self._selected_backup_id()
        if not bid:
            return
        running, _ = check_game_running()
        if running:
            QMessageBox.warning(self, "禁止还原", "检测到 HogwartsLegacy.exe 正在运行，请先退出游戏再执行还原！")
            return
        if QMessageBox.question(self, "确认还原", f"确定使用备份 {bid} 覆盖原存档吗？") != QMessageBox.Yes:
            return
        ok, msg = self.backup_mgr.restore_backup(bid)
        if ok:
            QMessageBox.information(self, "还原成功", msg)
            if self.current_sav_path and self.current_sav_path.is_file():
                self._load_save_path(self.current_sav_path)
        else:
            QMessageBox.critical(self, "还原失败", msg)

    def _on_open_backup_dir(self) -> None:
        self.backup_mgr.root.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(self.backup_mgr.root))
        else:
            subprocess.Popen(["xdg-open", str(self.backup_mgr.root)])

    def closeEvent(self, event: Any) -> None:
        if self.editor:
            self.editor.close()
        super().closeEvent(event)
