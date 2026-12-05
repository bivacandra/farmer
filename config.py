"""
Config manager for Tantra Farmer Macro.
Loads and saves configuration parameters from config.json.
"""

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

APP_VERSION = "v1.9.0"

DEFAULT_CONFIG: Dict[str, Any] = {
    "ui": {
        "compact_mode": False
    },
    "window": {
        "title_patterns": [
            "Kathana - The Reign of Shadow",
            "Kathana",
            "Tantra"
        ],
        "client_width": 1024,
        "client_height": 768
    },
    "security": {
        "password_hash": "1f406ec232c5a4de95539988e5f9c1a1f6c632544f08ff97f7eb26400102a1de"
    },
    "delays": {
        "speed_level": 5,
        "hover_delay_sec": 0.35,
        "drag_duration_sec": 0.25,
        "click_delay_sec": 0.1,
        "popup_wait_timeout_sec": 2.0,
        "post_action_delay_sec": 0.25,
        "hunt_loop_interval_sec": 1.5,
        "sell_wait_timeout_sec": 2.0,
        "sell_post_delay_sec": 0.35
    },
    "inventory": {
        "x1": 704,
        "y1": 412,
        "x2": 944,
        "y2": 732,
        "cols": 6,
        "rows": 4,
        "total_slots": 24
    },
    "storage": {
        "x1": 55,
        "y1": 233,
        "x2": 467,
        "y2": 691,
        "cols": 10,
        "rows": 12,
        "total_slots": 120
    },
    "merchant": {
        "x1": 360,
        "y1": 250,
        "x2": 650,
        "y2": 650,
        "drop_target_x": 505,
        "drop_target_y": 450
    },
    "storage_deposit": {
        "blacklist_enabled": True,
        "disabled_items": [],
        "item_order": []
    },
    "storage_withdraw": {
        "blacklist_enabled": True,
        "disabled_items": [],
        "item_order": []
    },
    "merchant_blacklist": {
        "blacklist_enabled": True,
        "disabled_items": [],
        "item_order": []
    },
    "storage_popup": {
        "click_x": 85,
        "click_y": 55,
        "auto_dismiss": False
    },
    "rules": {
        "empty_slot_threshold": 18.0,
        "sell_whitelist_match_threshold": 0.78,
        "storage_blacklist_match_threshold": 0.50,
        "storage_withdraw_blacklist_match_threshold": 0.50,
        "auto_confirm_sell": True,
        "use_ocr_name_fallback": True
    },
    "hotkeys": {
        "start": "f11",
        "pause": "f6",
        "stop": "f12",
        "storage_to_inv": "f9",
        "inv_to_merchant": "f10",
        "inv_to_storage": "f8",
        "auto_loop": "f7"
    },
    "auto_nav": {
        "enabled": True,
        "walk_to_merchant_sec": 7.5,
        "walk_to_storage_sec": 7.5,
        "forward_key": "w",
        "backward_key": "s",
        "npc_click_y_offset": 50,
        "auto_align_camera": True,
        "max_align_retries": 18,
        "dialog_wait_sec": 1.2,
        "post_walk_settle_sec": 0.5,
        "low_spec_mode": False,
        "align_settle_delay": 0.20,
        "post_zoom_settle_sec": 1.0,
        "align_max_search_steps": 30,
        "align_match_threshold": 0.40
    },
    "auto_skill": {
        "enabled": False,
        "sync_with_auto_hunt": True,
        "mode": "smart_combo",
        "combo_check_interval_sec": 0.05,
        "quickslot_bar": {"x": 300, "y": 700, "w": 410, "h": 86, "cols": 10, "rows": 2, "orientation": "horizontal"},
        "combo_list": [],
        "target_monster": {
            "enabled": True,
            "area": {"x": 400, "y": 20, "w": 250, "h": 50},
            "min_red_pixels": 25
        },
        "hunt_keys": {
            "e": {"enabled": False, "interval": 1.5, "desc": "Target Monster (E)"},
            "r": {"enabled": False, "interval": 0.8, "desc": "Serang Monster (R)"},
            "f": {"enabled": False, "interval": 1.0, "desc": "Pick Loot Drop (F)"}
        },
        "buffs": {
            "enabled": True,
            "floating_area": {"x": 10, "y": 10, "w": 200, "h": 50},
            "check_interval_sec": 0.5,
            "list": []
        },
        "keys": {
            "1": {"enabled": False, "interval": 10.0},
            "2": {"enabled": False, "interval": 10.0},
            "3": {"enabled": False, "interval": 10.0},
            "4": {"enabled": False, "interval": 10.0},
            "5": {"enabled": False, "interval": 10.0},
            "6": {"enabled": False, "interval": 10.0},
            "7": {"enabled": False, "interval": 10.0},
            "8": {"enabled": False, "interval": 10.0},
            "9": {"enabled": False, "interval": 10.0},
            "0": {"enabled": False, "interval": 10.0},
            "e": {"enabled": False, "interval": 10.0},
            "r": {"enabled": False, "interval": 10.0},
            "f": {"enabled": False, "interval": 10.0},
            "f1": {"enabled": False, "interval": 10.0},
            "f2": {"enabled": False, "interval": 10.0},
            "f3": {"enabled": False, "interval": 10.0},
            "f4": {"enabled": False, "interval": 10.0},
            "f5": {"enabled": False, "interval": 10.0},
            "f6": {"enabled": False, "interval": 10.0},
            "f7": {"enabled": False, "interval": 10.0},
            "f8": {"enabled": False, "interval": 10.0},
            "f9": {"enabled": False, "interval": 10.0},
            "f10": {"enabled": False, "interval": 10.0}
        }
    },
    "auto_pot": {
        "enabled": False,
        "sync_with_auto_hunt": True,
        "check_interval_sec": 0.20,
        "hp": {
            "enabled": True,
            "threshold_pct": 50,
            "key": "f9",
            "cooldown_sec": 1.0,
            "box": {"x": 4, "y": 54, "w": 214, "h": 14}
        },
        "tp": {
            "enabled": True,
            "threshold_pct": 50,
            "key": "f10",
            "cooldown_sec": 1.0,
            "box": {"x": 4, "y": 69, "w": 214, "h": 14}
        },
        "protect": {
            "enabled": False,
            "threshold_pct": 30,
            "key": "1",
            "cooldown_sec": 10.0
        }
    },
    "exp_guard": {
        "enabled": False,
        "max_exp_pct": 90.0,
        "action": "stop_and_close",
        "check_interval_sec": 2.0,
        "use_ocr_fallback": True
    },
    "auto_vending": {
        "seta_enabled": False,
        "match_threshold": 0.65,
        "auto_open_inventory": False,
        "inventory_key": "i",
        "vendor_btn_x": 0,
        "vendor_btn_y": 0,
        "item_order": [],
        "items": {}
    },
    "durability_guard": {
        "enabled": False,
        "check_interval_sec": 60.0,
        "threshold": 5,
        "repair_key": "8",
        "inventory_key": "i",
        "weapon_x": 0,
        "weapon_y": 0,
        "tooltip_box": {"x": 0, "y": 0, "w": 0, "h": 0}
    },
    "arrow_expand": {
        "enabled": False,
        "check_interval_sec": 60.0,
        "match_threshold": 0.50,
        "inventory_key": "i",
        "close_after_expand": True,
        "item_order": ["Arrow Pack x10.png", "Arrow Pack x3.png"],
        "items": {
            "Arrow Pack x10.png": {"enabled": True, "pack_size": 10},
            "Arrow Pack x3.png": {"enabled": True, "pack_size": 3}
        }
    },
    "auto_trade": {
        "mode": "receive_only",
        "anti_sit_enabled": True,
        "buff_key": "1",
        "buff_interval_sec": 20.0,
        "continuous_loop": True,
        "match_threshold": 0.70,
        "item_match_threshold": 0.65,
        "items_per_trade": 1,
        "auto_confirm_qty_enter": False,
        "ok_btn_x": 0,
        "ok_btn_y": 0,
        "trade_btn_x": 0,
        "trade_btn_y": 0,
        "item_order": [],
        "items": {}
    }
}


class Config:
    def __init__(self, config_path: str = "config.json"):
        if getattr(sys, "frozen", False):
            # Running as compiled PyInstaller executable
            exe_dir = Path(sys.executable).resolve().parent
            if (exe_dir / config_path).exists():
                self.base_dir = exe_dir
            elif hasattr(sys, "_MEIPASS") and (Path(sys._MEIPASS) / config_path).exists():
                self.base_dir = Path(sys._MEIPASS)
            else:
                self.base_dir = exe_dir
        else:
            self.base_dir = Path(__file__).resolve().parent

        self.config_path = self.base_dir / config_path
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    # Merge with defaults for any missing keys
                    merged = copy.deepcopy(DEFAULT_CONFIG)
                    for k, v in loaded.items():
                        if isinstance(v, dict) and k in merged and isinstance(merged[k], dict):
                            merged[k].update(v)
                        else:
                            merged[k] = v
                    return merged
            except Exception as e:
                print(f"[Config] Error loading {self.config_path}: {e}. Using defaults.")
        return copy.deepcopy(DEFAULT_CONFIG)

    def save(self) -> bool:
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
            return True
        except Exception as e:
            print(f"[Config] Error saving config: {e}")
            return False

    def get(self, section: str, key: Any = None, default: Any = None) -> Any:
        if key is None:
            return self.data.get(section, {})
        if not isinstance(key, str):
            # Called like config.get("delays", {})
            return self.data.get(section, key)
        sec = self.data.get(section, {})
        if isinstance(sec, dict):
            return sec.get(key, default)
        return default

    def set(self, section: str, key: str, value: Any) -> None:
        if section not in self.data:
            self.data[section] = {}
        self.data[section][key] = value

    @property
    def assets_dir(self) -> Path:
        return self.base_dir / "assets"

    @property
    def merchant_blacklist_dir(self) -> Path:
        p = self.assets_dir / "merchant_blacklist"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def whitelist_dir(self) -> Path:
        return self.merchant_blacklist_dir

    @property
    def storage_blacklist_dir(self) -> Path:
        p = self.assets_dir / "storage_blacklist"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def storage_withdraw_blacklist_dir(self) -> Path:
        p = self.assets_dir / "storage_withdraw_blacklist"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def storage_qty100_dir(self) -> Path:
        p = self.assets_dir / "storage_qty100"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def skills_dir(self) -> Path:
        p = self.assets_dir / "skills"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def blacklist_dir(self) -> Path:
        p = self.assets_dir / "blacklist"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def storage_popups_dir(self) -> Path:
        p = self.assets_dir / "storage_popups"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def templates_dir(self) -> Path:
        p = self.assets_dir / "templates"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def vending_items_dir(self) -> Path:
        p = self.assets_dir / "vending_items"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def arrow_packs_dir(self) -> Path:
        p = self.assets_dir / "arrow_packs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def trade_items_dir(self) -> Path:
        p = self.assets_dir / "trade_items"
        p.mkdir(parents=True, exist_ok=True)
        return p
